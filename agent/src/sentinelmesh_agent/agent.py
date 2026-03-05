# -*- coding: utf-8 -*-
"""
Agente SentinelMesh - Cliente WebSocket con recolección de métricas.

Conecta al servidor vía WebSocket, envía heartbeats cada 30s y
recolecta métricas del sistema (CPU, RAM, disco).
"""

import asyncio
import json
import socket
import sys
import time
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Optional, Dict, Any

import aiohttp
import psutil


@dataclass
class AgentConfig:
    """Configuración del agente."""
    server_url: str = "ws://localhost:8000/ws/agent"
    agent_id: str = ""
    token: str = ""
    hostname: str = ""
    heartbeat_interval: int = 30  # segundos
    metrics_interval: int = 30    # segundos
    
    def __post_init__(self):
        if not self.hostname:
            self.hostname = socket.gethostname()


@dataclass
class SystemMetrics:
    """Métricas del sistema."""
    timestamp: str
    cpu_percent: float
    memory_percent: float
    memory_used_mb: int
    memory_total_mb: int
    disk_percent: float
    disk_used_gb: float
    disk_total_gb: float
    load_avg_1m: float
    network_rx_mb: int
    network_tx_mb: int
    processes_count: int
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class SentinelAgent:
    """
    Agente SentinelMesh.
    
    Gestiona conexión WebSocket, heartbeats y recolección de métricas.
    """
    
    def __init__(self, config: AgentConfig):
        self.config = config
        self.ws: Optional[aiohttp.ClientWebSocketResponse] = None
        self.session: Optional[aiohttp.ClientSession] = None
        self.running = False
        self._heartbeat_task: Optional[asyncio.Task] = None
        self._metrics_task: Optional[asyncio.Task] = None
    
    async def start(self):
        """Inicia el agente y conecta al servidor."""
        print(f"🚀 Iniciando agente {self.config.agent_id}")
        print(f"   Hostname: {self.config.hostname}")
        print(f"   Server: {self.config.server_url}")
        
        self.running = True
        
        # Crear sesión HTTP
        self.session = aiohttp.ClientSession()
        
        # Conectar WebSocket
        await self._connect()
        
        # Iniciar tareas
        self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())
        self._metrics_task = asyncio.create_task(self._metrics_loop())
        
        # Mantener vivo
        try:
            while self.running:
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            pass
        finally:
            await self.stop()
    
    async def stop(self):
        """Detiene el agente y limpia recursos."""
        print("\n👋 Deteniendo agente...")
        self.running = False
        
        # Cancelar tareas
        if self._heartbeat_task:
            self._heartbeat_task.cancel()
        if self._metrics_task:
            self._metrics_task.cancel()
        
        # Cerrar WebSocket
        if self.ws:
            await self.ws.close()
        
        # Cerrar sesión
        if self.session:
            await self.session.close()
        
        print("✅ Agente detenido")
    
    async def _connect(self):
        """Establece conexión WebSocket con el servidor."""
        url = f"{self.config.server_url}/{self.config.agent_id}"
        if self.config.token:
            url += f"?token={self.config.token}"
        
        try:
            self.ws = await self.session.ws_connect(url)
            print("✅ Conectado al servidor")
            
            # Iniciar task para recibir mensajes
            asyncio.create_task(self._receive_loop())
            
        except Exception as e:
            print(f"❌ Error conectando: {e}")
            raise
    
    async def _receive_loop(self):
        """Loop para recibir mensajes del servidor."""
        try:
            async for msg in self.ws:
                if msg.type == aiohttp.WSMsgType.TEXT:
                    await self._handle_message(json.loads(msg.data))
                elif msg.type == aiohttp.WSMsgType.ERROR:
                    print(f"WebSocket error: {self.ws.exception()}")
                    break
                elif msg.type == aiohttp.WSMsgType.CLOSED:
                    print("WebSocket cerrado")
                    break
        except asyncio.CancelledError:
            pass
        except Exception as e:
            print(f"Error en receive loop: {e}")
    
    async def _handle_message(self, data: Dict[str, Any]):
        """Procesa mensajes recibidos del servidor."""
        msg_type = data.get("type")
        
        if msg_type == "heartbeat_request":
            # Servidor solicitó heartbeat
            await self._send_heartbeat()
            
        elif msg_type == "heartbeat_ack":
            # Servidor confirmó heartbeat
            print(f"💓 Heartbeat ACK: {data.get('timestamp')}")
            
        elif msg_type == "config_update":
            # Actualización de configuración
            print(f"⚙️ Config update: {data.get('config')}")
            
        elif msg_type == "request_metrics":
            # Servidor solicitó métricas
            await self._send_metrics()
            
        else:
            print(f"📨 Mensaje desconocido: {msg_type}")
    
    async def _heartbeat_loop(self):
        """Envía heartbeats periódicos cada 30s."""
        while self.running:
            try:
                await self._send_heartbeat()
                await asyncio.sleep(self.config.heartbeat_interval)
            except asyncio.CancelledError:
                break
            except Exception as e:
                print(f"Error en heartbeat: {e}")
                await asyncio.sleep(5)  # Retry más rápido en error
    
    async def _send_heartbeat(self):
        """Envía heartbeat al servidor."""
        if not self.ws or self.ws.closed:
            return
        
        message = {
            "type": "heartbeat",
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "metadata": {
                "hostname": self.config.hostname,
                "version": "1.0.0"
            }
        }
        
        await self.ws.send_json(message)
        print(f"💓 Heartbeat enviado")
    
    async def _metrics_loop(self):
        """Recolecta y envía métricas periódicamente."""
        while self.running:
            try:
                await self._send_metrics()
                await asyncio.sleep(self.config.metrics_interval)
            except asyncio.CancelledError:
                break
            except Exception as e:
                print(f"Error enviando métricas: {e}")
                await asyncio.sleep(5)
    
    async def _send_metrics(self):
        """Recolecta y envía métricas del sistema."""
        if not self.ws or self.ws.closed:
            return
        
        metrics = self._collect_metrics()
        
        message = {
            "type": "metrics",
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "data": metrics.to_dict()
        }
        
        await self.ws.send_json(message)
        print(f"📊 Métricas enviadas: CPU {metrics.cpu_percent:.1f}%, RAM {metrics.memory_percent:.1f}%")
    
    def _collect_metrics(self) -> SystemMetrics:
        """Recolecta métricas del sistema usando psutil."""
        # CPU
        cpu_percent = psutil.cpu_percent(interval=1)
        load_avg = psutil.getloadavg()[0] if hasattr(psutil, 'getloadavg') else 0
        
        # Memoria
        mem = psutil.virtual_memory()
        memory_percent = mem.percent
        memory_used_mb = mem.used // (1024 * 1024)
        memory_total_mb = mem.total // (1024 * 1024)
        
        # Disco
        disk = psutil.disk_usage('/')
        disk_percent = disk.percent
        disk_used_gb = disk.used / (1024 ** 3)
        disk_total_gb = disk.total / (1024 ** 3)
        
        # Network
        net_io = psutil.net_io_counters()
        network_rx_mb = net_io.bytes_recv // (1024 * 1024)
        network_tx_mb = net_io.bytes_sent // (1024 * 1024)
        
        # Procesos
        processes_count = len(psutil.pids())
        
        return SystemMetrics(
            timestamp=datetime.utcnow().isoformat() + "Z",
            cpu_percent=cpu_percent,
            memory_percent=memory_percent,
            memory_used_mb=memory_used_mb,
            memory_total_mb=memory_total_mb,
            disk_percent=disk_percent,
            disk_used_gb=round(disk_used_gb, 2),
            disk_total_gb=round(disk_total_gb, 2),
            load_avg_1m=round(load_avg, 2),
            network_rx_mb=network_rx_mb,
            network_tx_mb=network_tx_mb,
            processes_count=processes_count
        )


async def main():
    """Punto de entrada del agente."""
    import argparse
    
    parser = argparse.ArgumentParser(description='SentinelMesh Agent')
    parser.add_argument('--server', default='ws://localhost:8000/ws/agent',
                        help='WebSocket server URL')
    parser.add_argument('--agent-id', default='',
                        help='Agent ID (generado automáticamente si no se provee)')
    parser.add_argument('--token', default='',
                        help='Agent token')
    
    args = parser.parse_args()
    
    # Generar agent_id si no se provee
    agent_id = args.agent_id or f"agent-{socket.gethostname()}-{int(time.time())}"
    
    config = AgentConfig(
        server_url=args.server,
        agent_id=agent_id,
        token=args.token
    )
    
    agent = SentinelAgent(config)
    
    # Manejar señales
    try:
        await agent.start()
    except KeyboardInterrupt:
        await agent.stop()


if __name__ == "__main__":
    asyncio.run(main())
