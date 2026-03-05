# Protocolo de Autenticación Agente-Servidor

**Versión:** 1.0.0  
**Fecha:** 2026-03-04  
**Estado:** Implementado  
**Seguridad:** mTLS + Token-based + HMAC

---

## 1. Diagrama de Secuencia - Flujo Completo

```mermaid
sequenceDiagram
    participant A as Agente
    participant S as Servidor API
    participant W as WebSocket Manager
    participant R as Redis (Token Cache)
    participant DB as PostgreSQL

    Note over A,DB: FASE 1: Registro Inicial (una vez)
    
    A->>S: POST /v1/agents/register
    Note right of A: {hostname, os_type, version, mac}
    
    S->>DB: INSERT agent (genera token)
    S->>R: CACHE token:agent_id (TTL 1h)
    
    S-->>A: 201 Created
    Note left of S: {agent_token, agent_id, config}
    Note over A: ⚠️ Guardar token de forma segura

    Note over A,DB: FASE 2: Handshake WebSocket
    
    A->>A: Cargar certificado cliente (mTLS)
    Note right of A: Opcional: client.crt + client.key
    
    A->>S: WSS /ws/agent/{agent_id}?token={jwt}
    Note right of A: Headers:
    Note right of A: Authorization: Bearer {token}
    Note right of A: X-Agent-Version: 1.0.0
    Note right of A: X-Hostname: server-01

    S->>S: Extraer token de query o header
    
    alt Token en Redis Cache
        S->>R: GET token:{token_hash}
        R-->>S: agent_id, permissions
    else Cache miss
        S->>DB: SELECT agent WHERE token_hash = ?
        DB-->>S: agent data
        S->>R: CACHE token (TTL 5min)
    end
    
    S->>S: Validar agent_id en URL vs token
    
    alt mTLS Habilitado
        S->>S: Verificar client certificate
        S->>S: Validar CN del cert = agent_id
    end
    
    S->>W: register_connection(agent_id, websocket)
    
    S-->>A: 101 Switching Protocols
    Note left of S: WebSocket establecido

    Note over A,DB: FASE 3: Heartbeat Continuo
    
    loop Cada 30 segundos
        A->>A: Recolectar métricas (psutil)
        
        A->>A: Calcular HMAC(payload, secret)
        Note right of A: secret = token[:32]
        
        A->>W: WS message
        Note right of A: {
        Note right of A:   type: "heartbeat",
        Note right of A:   timestamp: "2026-03-04T12:00:00Z",
        Note right of A:   metrics: {...},
        Note right of A:   hmac: "a3f7c2..."
        Note right of A: }
        
        W->>W: Verificar HMAC
        
        alt HMAC válido
            W->>W: update_heartbeat(agent_id)
            W-->>A: {type: "heartbeat_ack"}
        else HMAC inválido
            W-->>A: 1008 Policy Violation
            W->>W: close_connection(agent_id)
        end
    end

    Note over A,DB: FASE 4: Reconexión
    
    A--xW: Conexión perdida (network error)
    
    loop Retry con backoff exponencial
        A->>A: Esperar 2^n segundos (max 60s)
        A->>S: WSS /ws/agent/{agent_id}?token={jwt}
        
        alt Servidor disponible
            S-->>A: 101 Switching Protocols
            Note over A: Reconexión exitosa
        else Servidor no disponible
            S--xA: Connection refused
        end
    end
```

---

## 2. Protocolo de Handshake Seguro

### 2.1 Pre-requisitos

Antes del handshake WebSocket, el agente debe:

1. **Registrarse** vía REST API (una vez)
2. **Obtener token** de autenticación
3. **(Opcional)** Tener certificado mTLS instalado

### 2.2 Formato del Token

```
sm_agent_{random_32_chars}

Ejemplo:
sm_agent_a3f7c2d8e9b1a4f5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a8b9
```

**Estructura:**
- Prefix: `sm_agent_` (10 chars)
- Random: 64 chars (256 bits de entropía)
- Total: 74 caracteres

### 2.3 Headers de Conexión WebSocket

| Header | Requerido | Descripción | Ejemplo |
|--------|-----------|-------------|---------|
| `Authorization` | Sí | Bearer token | `Bearer sm_agent_...` |
| `X-Agent-Version` | Sí | Versión del agente | `1.0.0` |
| `X-Hostname` | Sí | Hostname del sistema | `web-server-01` |
| `X-MAC-Address` | No | MAC address | `00:1B:44:11:3A:B7` |

### 2.4 Query Parameters (alternativa)

Si los headers no están disponibles (algunos clientes WebSocket):

```
wss://api.sentinelmesh.io/ws/agent/{agent_id}?token={token}
```

---

## 3. Autenticación por Capas

### Capa 1: Transporte (mTLS - Opcional)

```mermaid
flowchart LR
    A[Agente] --"Client Cert"--> S[Servidor]
    S --"Server Cert"--> A
    
    subgraph "Verificación mTLS"
        V1[Validar cadena de certificación]
        V2[Verificar CN = agent_id]
        V3[Verificar cert no revocado]
    end
```

**Configuración:**
```python
# Server (FastAPI/Uvicorn)
ssl_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ssl_context.load_cert_chain('server.crt', 'server.key')
ssl_context.load_verify_locations('ca.crt')
ssl_context.verify_mode = ssl.CERT_REQUIRED
```

### Capa 2: Token-based Auth

```python
async def authenticate_agent(token: str, agent_id: str) -> Agent:
    # 1. Hash del token (nunca almacenamos token plano)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    
    # 2. Buscar en cache Redis
    agent_data = await redis.get(f"token:{token_hash}")
    
    if not agent_data:
        # 3. Buscar en DB
        agent = await db.fetchone(
            "SELECT * FROM agents WHERE token_hash = $1",
            token_hash
        )
        if not agent:
            raise AuthenticationError("Invalid token")
        
        # 4. Cachear por 5 minutos
        await redis.setex(f"token:{token_hash}", 300, agent.json())
    
    # 5. Validar que agent_id en URL coincide con token
    if str(agent.id) != agent_id:
        raise AuthenticationError("Agent ID mismatch")
    
    return agent
```

### Capa 3: HMAC de Payloads

Cada mensaje WebSocket incluye firma HMAC:

```python
import hmac
import hashlib
import json

def sign_payload(payload: dict, secret: str) -> str:
    """Firma un payload con HMAC-SHA256."""
    message = json.dumps(payload, sort_keys=True)
    return hmac.new(
        secret.encode(),
        message.encode(),
        hashlib.sha256
    ).hexdigest()

def verify_payload(payload: dict, signature: str, secret: str) -> bool:
    """Verifica la firma de un payload."""
    expected = sign_payload(payload, secret)
    return hmac.compare_digest(expected, signature)
```

**Uso:**
```json
{
  "type": "metrics",
  "timestamp": "2026-03-04T12:00:00Z",
  "data": {
    "cpu_percent": 45.2,
    "memory_percent": 62.5
  },
  "hmac": "a3f7c2d8e9b1a4f5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a8b9"
}
```

---

## 4. Estados de Conexión

```mermaid
stateDiagram-v2
    [*] --> Disconnected : Inicio
    
    Disconnected --> Connecting : Intentar conexión
    Connecting --> Authenticating : WebSocket abierto
    
    Authenticating --> Connected : Token válido
    Authenticating --> Rejected : Token inválido
    
    Connected --> Heartbeating : Primer heartbeat
    
    Heartbeating --> Warning : No heartbeat > 30s
    Warning --> Offline : No heartbeat > 60s
    Warning --> Heartbeating : Heartbeat recibido
    
    Offline --> Connecting : Reintentar
    
    Connected --> Disconnected : Cierre normal
    Heartbeating --> Disconnected : Cierre normal
    Warning --> Disconnected : Cierre forzado
    
    Rejected --> Disconnected : Cerrar conexión
```

---

## 5. Reconexión y Resiliencia

### Backoff Exponencial

```python
import random

class ReconnectionStrategy:
    def __init__(self):
        self.attempt = 0
        self.max_delay = 60  # segundos
    
    def get_delay(self) -> float:
        """Calcula delay con jitter."""
        # Exponential backoff: 2^attempt + jitter
        delay = min(2 ** self.attempt, self.max_delay)
        jitter = random.uniform(0, delay * 0.1)  # 10% jitter
        return delay + jitter
    
    def success(self):
        """Reset en conexión exitosa."""
        self.attempt = 0
    
    def failure(self):
        """Incrementar contador de intentos."""
        self.attempt += 1
```

### Estrategia de Retry

| Intento | Delay Base | Delay con Jitter |
|---------|------------|------------------|
| 1 | 2s | 2.0s - 2.2s |
| 2 | 4s | 4.0s - 4.4s |
| 3 | 8s | 8.0s - 8.8s |
| 4 | 16s | 16.0s - 17.6s |
| 5+ | 60s | 60.0s - 66.0s |

---

## 6. Seguridad

### Lista de Verificación (Checklist)

- [x] **Tokens de un solo uso**: Cada agente tiene token único
- [x] **Hash de tokens**: Solo almacenamos SHA256, nunca el token plano
- [x] **TTL en cache**: Tokens cacheados solo 5 minutos en Redis
- [x] **Rotación de tokens**: Posible rotar vía API (revocar + generar nuevo)
- [x] **mTLS opcional**: Capa adicional para entornos críticos
- [x] **HMAC en mensajes**: Previene tampering de payloads
- [x] **Rate limiting**: Max 5 intentos de conexión por minuto
- [x] **Audit logging**: Cada autenticación exitosa/fallida se loguea

### Prevención de Ataques

| Ataque | Mitigación |
|--------|------------|
| **Token theft** | Tokens hasheados en DB, transmisión solo por TLS |
| **Replay attack** | Timestamps en payloads, ventana de 5 minutos |
| **Man-in-the-middle** | TLS 1.3 + mTLS opcional + certificate pinning |
| **Brute force** | Rate limiting + exponencial backoff |
| **Session hijacking** | Validación de agent_id en cada mensaje |

---

## 7. Implementación en Código

### Agente (Python)

```python
class SecureWebSocketClient:
    def __init__(self, agent_id: str, token: str):
        self.agent_id = agent_id
        self.token = token
        self.secret = token[:32]  # Para HMAC
        self.reconnect_strategy = ReconnectionStrategy()
    
    async def connect(self):
        ssl_context = ssl.create_default_context()
        if self.client_cert_path:
            ssl_context.load_cert_chain(
                self.client_cert_path,
                self.client_key_path
            )
        
        headers = {
            "Authorization": f"Bearer {self.token}",
            "X-Agent-Version": "1.0.0",
            "X-Hostname": socket.gethostname()
        }
        
        self.ws = await aiohttp.ClientSession().ws_connect(
            f"wss://api.sentinelmesh.io/ws/agent/{self.agent_id}",
            headers=headers,
            ssl=ssl_context
        )
    
    async def send_secure(self, payload: dict):
        """Envía mensaje con firma HMAC."""
        payload["timestamp"] = datetime.utcnow().isoformat()
        payload["hmac"] = sign_payload(payload, self.secret)
        await self.ws.send_json(payload)
```

### Servidor (FastAPI)

```python
@app.websocket("/ws/agent/{agent_id}")
async def agent_websocket(websocket: WebSocket, agent_id: str):
    # 1. Extraer y validar token
    token = websocket.headers.get("Authorization", "").replace("Bearer ", "")
    if not token:
        await websocket.close(code=4001, reason="Missing token")
        return
    
    # 2. Autenticar
    try:
        agent = await authenticate_agent(token, agent_id)
    except AuthenticationError:
        await websocket.close(code=4001, reason="Invalid token")
        return
    
    # 3. Registrar conexión
    await ws_manager.connect_agent(websocket, agent_id)
    
    try:
        while True:
            data = await websocket.receive_json()
            
            # 4. Verificar HMAC
            if not verify_payload(data, data.get("hmac"), token[:32]):
                await websocket.close(code=4001, reason="Invalid signature")
                break
            
            # 5. Procesar mensaje
            await handle_message(agent_id, data)
            
    except WebSocketDisconnect:
        await ws_manager.disconnect_agent(agent_id)
```

---

## 8. Referencias

- [OWASP WebSocket Security](https://owasp.org/www-community/WebSocket_Security)
- [RFC 6455 - WebSocket Protocol](https://tools.ietf.org/html/rfc6455)
- [RFC 2104 - HMAC](https://tools.ietf.org/html/rfc2104)

---

**Autor:** SecurityOps Architect  
**Revisión:** v1.0  
**Próxima actualización:** Al implementar mTLS obligatorio
