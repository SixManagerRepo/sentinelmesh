# -*- coding: utf-8 -*-
"""
WebSocket manager para conexiones de agentes.

Gestiona conexiones WebSocket entrantes de agentes y clientes dashboard,
con heartbeat cada 30s para mantener conexiones vivas y detectar desconexiones.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set
from enum import Enum

from fastapi import WebSocket, WebSocketDisconnect
from app.core.logging import get_logger

logger = get_logger(__name__)


class AgentStatus(str, Enum):
    """Estados posibles de un agente."""
    ONLINE = "online"
    OFFLINE = "offline"
    WARNING = "warning"
    PENDING = "pending"


class ConnectionType(str, Enum):
    """Tipos de conexiones WebSocket."""
    AGENT = "agent"
    DASHBOARD = "dashboard"


class AgentConnection:
    """
    Representa una conexión WebSocket de un agente.
    
    Attributes:
        websocket: Conexión WebSocket del agente
        agent_id: ID único del agente
        connected_at: Timestamp de conexión
        last_heartbeat: Último heartbeat recibido
        metadata: Información adicional del agente
    """
    
    def __init__(
        self,
        websocket: WebSocket,
        agent_id: str,
        connection_type: ConnectionType = ConnectionType.AGENT
    ):
        self.websocket = websocket
        self.agent_id = agent_id
        self.connection_type = connection_type
        self.connected_at = datetime.utcnow()
        self.last_heartbeat = datetime.utcnow()
        self.metadata: Dict = {}
        self.is_alive = True
    
    def update_heartbeat(self, metadata: Optional[Dict] = None):
        """Actualiza el timestamp del último heartbeat."""
        self.last_heartbeat = datetime.utcnow()
        self.is_alive = True
        if metadata:
            self.metadata.update(metadata)
    
    def is_stale(self, timeout_seconds: int = 60) -> bool:
        """
        Verifica si la conexión está inactiva.
        
        Args:
            timeout_seconds: Tiempo máximo sin heartbeat
            
        Returns:
            True si la conexión está inactiva
        """
        elapsed = (datetime.utcnow() - self.last_heartbeat).total_seconds()
        return elapsed > timeout_seconds
    
    def get_status(self) -> AgentStatus:
        """Calcula el estado actual del agente."""
        if not self.is_alive:
            return AgentStatus.OFFLINE
        
        elapsed = (datetime.utcnow() - self.last_heartbeat).total_seconds()
        
        if elapsed < 30:
            return AgentStatus.ONLINE
        elif elapsed < 60:
            return AgentStatus.WARNING
        else:
            return AgentStatus.OFFLINE


class WebSocketManager:
    """
    Gestor central de conexiones WebSocket.
    
    Implementa patrón Singleton para mantener estado global de conexiones.
    Gestiona heartbeats automáticos y broadcasting de eventos.
    """
    
    _instance: Optional['WebSocketManager'] = None
    
    def __new__(cls) -> 'WebSocketManager':
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        # Conexiones activas
        self.agent_connections: Dict[str, AgentConnection] = {}
        self.dashboard_connections: Set[WebSocket] = set()
        
        # Configuración
        self.heartbeat_interval = 30  # segundos
        self.heartbeat_timeout = 60   # segundos
        self.cleanup_interval = 30    # segundos
        
        # Estado del manager
        self._initialized = True
        self._cleanup_task: Optional[asyncio.Task] = None
        
        logger.info("WebSocket Manager inicializado")
    
    async def start(self):
        """Inicia el manager y tareas de mantenimiento."""
        self._cleanup_task = asyncio.create_task(self._cleanup_loop())
        logger.info("WebSocket Manager iniciado")
    
    async def stop(self):
        """Detiene el manager y cierra todas las conexiones."""
        if self._cleanup_task:
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass
        
        # Cerrar todas las conexiones
        close_tasks = []
        for conn in self.agent_connections.values():
            close_tasks.append(conn.websocket.close())
        for ws in self.dashboard_connections:
            close_tasks.append(ws.close())
        
        if close_tasks:
            await asyncio.gather(*close_tasks, return_exceptions=True)
        
        self.agent_connections.clear()
        self.dashboard_connections.clear()
        logger.info("WebSocket Manager detenido")
    
    async def connect_agent(
        self,
        websocket: WebSocket,
        agent_id: str,
        metadata: Optional[Dict] = None
    ) -> AgentConnection:
        """
        Registra una nueva conexión de agente.
        
        Args:
            websocket: Conexión WebSocket
            agent_id: ID del agente
            metadata: Metadata inicial
            
        Returns:
            Objeto AgentConnection
        """
        await websocket.accept()
        
        # Cerrar conexión anterior si existe
        if agent_id in self.agent_connections:
            old_conn = self.agent_connections[agent_id]
            await old_conn.websocket.close()
            logger.warning(f"Reemplazando conexión existente para agente {agent_id}")
        
        conn = AgentConnection(
            websocket=websocket,
            agent_id=agent_id,
            connection_type=ConnectionType.AGENT
        )
        if metadata:
            conn.metadata = metadata
        
        self.agent_connections[agent_id] = conn
        
        logger.info(f"Agente {agent_id} conectado. Total: {len(self.agent_connections)}")
        
        # Notificar dashboards
        await self.broadcast_to_dashboards({
            "type": "agent_connected",
            "agent_id": agent_id,
            "timestamp": datetime.utcnow().isoformat()
        })
        
        return conn
    
    async def disconnect_agent(self, agent_id: str):
        """Desconecta un agente y limpia recursos."""
        if agent_id not in self.agent_connections:
            return
        
        conn = self.agent_connections.pop(agent_id)
        conn.is_alive = False
        
        try:
            await conn.websocket.close()
        except Exception as e:
            logger.debug(f"Error cerrando WebSocket de {agent_id}: {e}")
        
        logger.info(f"Agente {agent_id} desconectado")
        
        # Notificar dashboards
        await self.broadcast_to_dashboards({
            "type": "agent_disconnected",
            "agent_id": agent_id,
            "timestamp": datetime.utcnow().isoformat()
        })
    
    async def connect_dashboard(self, websocket: WebSocket):
        """Registra una nueva conexión de dashboard."""
        await websocket.accept()
        self.dashboard_connections.add(websocket)
        logger.info(f"Dashboard conectado. Total: {len(self.dashboard_connections)}")
        
        # Enviar estado actual de todos los agentes
        agents_status = self.get_all_agents_status()
        await websocket.send_json({
            "type": "initial_state",
            "agents": agents_status
        })
    
    async def disconnect_dashboard(self, websocket: WebSocket):
        """Desconecta un dashboard."""
        self.dashboard_connections.discard(websocket)
        logger.info(f"Dashboard desconectado. Total: {len(self.dashboard_connections)}")
    
    async def handle_heartbeat(
        self,
        agent_id: str,
        metadata: Optional[Dict] = None
    ):
        """Procesa heartbeat de un agente."""
        if agent_id not in self.agent_connections:
            logger.warning(f"Heartbeat de agente desconocido: {agent_id}")
            return
        
        conn = self.agent_connections[agent_id]
        old_status = conn.get_status()
        conn.update_heartbeat(metadata)
        new_status = conn.get_status()
        
        # Si cambió el estado, notificar dashboards
        if old_status != new_status:
            await self.broadcast_to_dashboards({
                "type": "agent_status_changed",
                "agent_id": agent_id,
                "status": new_status.value,
                "timestamp": datetime.utcnow().isoformat()
            })
        
        logger.debug(f"Heartbeat de {agent_id} recibido")
    
    async def send_heartbeat_request(self, agent_id: str):
        """Envía solicitud de heartbeat a un agente."""
        if agent_id not in self.agent_connections:
            return
        
        try:
            await self.agent_connections[agent_id].websocket.send_json({
                "type": "heartbeat_request",
                "timestamp": datetime.utcnow().isoformat()
            })
        except Exception as e:
            logger.error(f"Error enviando heartbeat request a {agent_id}: {e}")
    
    async def broadcast_to_dashboards(self, message: Dict):
        """Envía mensaje a todos los dashboards conectados."""
        if not self.dashboard_connections:
            return
        
        disconnected = set()
        
        for websocket in self.dashboard_connections:
            try:
                await websocket.send_json(message)
            except Exception:
                disconnected.add(websocket)
        
        # Limpiar conexiones muertas
        for ws in disconnected:
            self.dashboard_connections.discard(ws)
    
    async def send_to_agent(self, agent_id: str, message: Dict) -> bool:
        """
        Envía mensaje a un agente específico.
        
        Returns:
            True si se envió correctamente
        """
        if agent_id not in self.agent_connections:
            return False
        
        try:
            await self.agent_connections[agent_id].websocket.send_json(message)
            return True
        except Exception as e:
            logger.error(f"Error enviando mensaje a {agent_id}: {e}")
            return False
    
    def get_all_agents_status(self) -> List[Dict]:
        """Retorna estado de todos los agentes conectados."""
        return [
            {
                "agent_id": conn.agent_id,
                "status": conn.get_status().value,
                "connected_at": conn.connected_at.isoformat(),
                "last_heartbeat": conn.last_heartbeat.isoformat(),
                "metadata": conn.metadata
            }
            for conn in self.agent_connections.values()
        ]
    
    def get_agent_status(self, agent_id: str) -> Optional[Dict]:
        """Retorna estado de un agente específico."""
        if agent_id not in self.agent_connections:
            return None
        
        conn = self.agent_connections[agent_id]
        return {
            "agent_id": conn.agent_id,
            "status": conn.get_status().value,
            "connected_at": conn.connected_at.isoformat(),
            "last_heartbeat": conn.last_heartbeat.isoformat(),
            "metadata": conn.metadata
        }
    
    async def _cleanup_loop(self):
        """Loop de mantenimiento: verifica conexiones inactivas."""
        while True:
            try:
                await asyncio.sleep(self.cleanup_interval)
                await self._check_stale_connections()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error en cleanup loop: {e}")
    
    async def _check_stale_connections(self):
        """Verifica y limpia conexiones inactivas."""
        stale_agents: List[str] = []
        
        for agent_id, conn in self.agent_connections.items():
            if conn.is_stale(self.heartbeat_timeout):
                stale_agents.append(agent_id)
                logger.warning(f"Agente {agent_id} marcado como inactivo")
                
                # Notificar dashboards del cambio de estado
                await self.broadcast_to_dashboards({
                    "type": "agent_status_changed",
                    "agent_id": agent_id,
                    "status": AgentStatus.OFFLINE.value,
                    "timestamp": datetime.utcnow().isoformat()
                })
        
        # Cerrar conexiones inactivas
        for agent_id in stale_agents:
            await self.disconnect_agent(agent_id)


# Instancia global del manager
ws_manager = WebSocketManager()
