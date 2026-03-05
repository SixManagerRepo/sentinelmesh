# -*- coding: utf-8 -*-
"""
Endpoints WebSocket para agentes y dashboards.
"""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query, Depends
from typing import Optional

from app.websocket.manager import ws_manager, AgentStatus
from app.api.dependencies import get_current_user
from app.core.logging import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/ws")


@router.websocket("/agent/{agent_id}")
async def agent_websocket(
    websocket: WebSocket,
    agent_id: str,
    token: Optional[str] = Query(None)
):
    """
    WebSocket para conexiones de agentes.
    
    El agente debe enviar heartbeats cada 30s para mantener la conexión.
    
    Protocolo de mensajes:
    - Cliente -> Servidor:
      {"type": "heartbeat", "timestamp": "...", "metadata": {...}}
      {"type": "metrics", "cpu": 45.2, "memory": 60.5, ...}
    
    - Servidor -> Cliente:
      {"type": "heartbeat_request", "timestamp": "..."}
      {"type": "config_update", "config": {...}}
    """
    # TODO: Validar token del agente
    # if not validate_agent_token(agent_id, token):
    #     await websocket.close(code=4001)
    #     return
    
    conn = await ws_manager.connect_agent(websocket, agent_id)
    
    try:
        while True:
            # Recibir mensaje
            data = await websocket.receive_json()
            msg_type = data.get("type")
            
            if msg_type == "heartbeat":
                await ws_manager.handle_heartbeat(
                    agent_id,
                    metadata=data.get("metadata")
                )
                
                # Confirmar heartbeat
                await websocket.send_json({
                    "type": "heartbeat_ack",
                    "timestamp": data.get("timestamp")
                })
            
            elif msg_type == "metrics":
                # Procesar métricas
                logger.debug(f"Métricas de {agent_id}: {data}")
                # TODO: Guardar en TimescaleDB
                
                # Broadcast a dashboards
                await ws_manager.broadcast_to_dashboards({
                    "type": "agent_metrics",
                    "agent_id": agent_id,
                    "metrics": data.get("data", {}),
                    "timestamp": data.get("timestamp")
                })
            
            elif msg_type == "alert":
                # Procesar alerta del agente
                logger.warning(f"Alerta de {agent_id}: {data}")
                # TODO: Crear alerta en DB y notificar
            
            else:
                logger.warning(f"Mensaje desconocido de {agent_id}: {msg_type}")
                
    except WebSocketDisconnect:
        logger.info(f"Agente {agent_id} desconectado")
    except Exception as e:
        logger.error(f"Error en WebSocket de agente {agent_id}: {e}")
    finally:
        await ws_manager.disconnect_agent(agent_id)


@router.websocket("/dashboard")
async def dashboard_websocket(
    websocket: WebSocket,
    token: Optional[str] = Query(None)
):
    """
    WebSocket para dashboards de monitoreo.
    
    Recibe eventos en tiempo real:
    - agent_connected
    - agent_disconnected
    - agent_status_changed
    - agent_metrics
    - new_alert
    """
    # TODO: Validar token JWT
    # if not validate_jwt_token(token):
    #     await websocket.close(code=4001)
    #     return
    
    await ws_manager.connect_dashboard(websocket)
    
    try:
        while True:
            # Dashboard puede enviar comandos
            data = await websocket.receive_json()
            msg_type = data.get("type")
            
            if msg_type == "request_metrics":
                agent_id = data.get("agent_id")
                # Solicitar métricas al agente
                await ws_manager.send_to_agent(agent_id, {
                    "type": "request_metrics"
                })
            
            elif msg_type == "ping":
                await websocket.send_json({"type": "pong"})
                
    except WebSocketDisconnect:
        logger.info("Dashboard desconectado")
    except Exception as e:
        logger.error(f"Error en WebSocket de dashboard: {e}")
    finally:
        await ws_manager.disconnect_dashboard(websocket)
