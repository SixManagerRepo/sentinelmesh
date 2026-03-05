# SentinelMesh

Plataforma de Monitoreo de Seguridad Multi-Agente

## 🏗️ Arquitectura C4 - Nivel de Contenedores

```mermaid
C4Container
    title Diagrama de Contenedores - SentinelMesh
    
    Person(admin, "Administrador", "Usuario con rol Admin")
    Person(analyst, "Analista SOC", "Usuario con rol Analyst")
    
    System_Boundary(sentinelmesh, "SentinelMesh Platform") {
        Container(frontend, "Frontend", "React + TypeScript", "Dashboard web para visualización de métricas y alertas")
        Container(backend, "Backend API", "FastAPI + Python", "API RESTful y WebSocket para gestión de agentes y datos")
        Container(worker, "Worker", "Celery + Python", "Procesamiento asíncrono de alertas y reportes")
        
        ContainerDb(postgres, "PostgreSQL", "PostgreSQL 15 + TimescaleDB", "Datos estructurados y series temporales")
        ContainerDb(redis, "Redis", "Redis 7", "Cache, sesiones y cola de mensajes")
        
        Container(agent, "Agente", "Python + psutil", "Recolector de métricas en endpoints")
    }
    
    System_Ext(email, "Email Service", "SMTP/SendGrid")
    System_Ext(slack, "Slack", "Webhooks de notificación")
    
    Rel(admin, frontend, "Gestiona agentes y alertas", "HTTPS")
    Rel(analyst, frontend, "Visualiza métricas y reconoce alertas", "HTTPS")
    
    Rel(frontend, backend, "API calls y WebSocket", "JSON/HTTPS")
    Rel(backend, postgres, "Lee/Escribe datos", "SQL/TCP")
    Rel(backend, redis, "Cache y pub/sub", "RESP/TCP")
    Rel(worker, postgres, "Lee/Escribe datos", "SQL/TCP")
    Rel(worker, redis, "Consume tareas", "RESP/TCP")
    
    Rel(agent, backend, "Envía métricas y heartbeat", "JSON/HTTPS")
    
    Rel(backend, email, "Envía alertas", "SMTP")
    Rel(backend, slack, "Envía notificaciones", "HTTPS/Webhook")
```

## 📁 Estructura del Proyecto

```
sentinelmesh/
├── docker-compose.yml              # Orquestación completa
├── README.md                       # Este archivo
├── Makefile                        # Comandos útiles
│
├── backend/                        # API FastAPI
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── pyproject.toml
│   └── app/
│       ├── __init__.py
│       ├── main.py                 # Punto de entrada
│       ├── core/
│       │   ├── config.py           # Configuración
│       │   ├── security.py         # JWT, MFA, RBAC
│       │   ├── logging.py          # Logging estructurado
│       │   └── database.py         # Conexión DB
│       ├── api/
│       │   ├── dependencies.py     # Auth dependencies
│       │   └── routes/
│       │       ├── auth.py         # Login, MFA
│       │       ├── agents.py       # Gestión agentes
│       │       ├── metrics.py      # Métricas
│       │       └── alerts.py       # Alertas
│       ├── models/                 # SQLAlchemy models
│       ├── services/               # Lógica de negocio
│       ├── websocket/              # WebSocket handlers
│       └── tasks/                  # Celery tasks
│
├── frontend/                       # React + TypeScript
│   ├── Dockerfile
│   ├── package.json
│   ├── vite.config.ts
│   ├── tsconfig.json
│   └── src/
│       ├── components/             # UI components
│       ├── pages/                  # Vistas
│       ├── hooks/                  # React hooks
│       ├── services/               # API clients
│       ├── stores/                 # Estado global
│       └── types/                  # TypeScript types
│
├── agent/                          # Agente Python
│   ├── src/
│   │   └── sentinelmesh_agent/
│   │       ├── __init__.py
│   │       ├── agent.py            # Main agent loop
│   │       ├── collector.py        # Métricas
│   │       └── sender.py           # HTTP sender
│   ├── scripts/
│   │   ├── install.sh              # Linux installer
│   │   └── install.ps1             # Windows installer
│   └── requirements.txt
│
├── docs/                           # Documentación
│   ├── architecture.md
│   ├── api.md
│   └── deployment.md
│
├── infra/                          # Infraestructura
│   ├── docker/
│   ├── k8s/
│   └── terraform/
│
└── scripts/                        # Scripts utilitarios
    ├── setup.sh
    └── backup.sh
```

## 🚀 Quick Start

### Prerrequisitos

- Docker Engine 24.0+
- Docker Compose 2.20+
- 4GB RAM disponible

### 1. Clonar y Configurar

```bash
# Clonar repositorio
git clone https://github.com/sentinelmesh/sentinelmesh.git
cd sentinelmesh

# Configurar variables de entorno
cp .env.example .env
# Editar .env con valores seguros (ver sección Configuración)
```

### 2. Iniciar Infraestructura

```bash
# Levantar todo el stack
docker-compose up -d

# Verificar servicios
docker-compose ps

# Ver logs
docker-compose logs -f backend
```

### 3. Acceder a Servicios

| Servicio | URL | Descripción |
|----------|-----|-------------|
| Dashboard | http://localhost:3000 | Interfaz web React |
| API Docs | http://localhost:8000/docs | Swagger UI automático |
| API | http://localhost:8000/v1 | Endpoints REST |
| RabbitMQ | http://localhost:15672 | Admin panel (guest/guest) |

### 4. Comandos Útiles

```bash
# Detener todo
docker-compose down

# Reconstruir imágenes
docker-compose up -d --build

# Reset completo (⚠️ borra datos)
docker-compose down -v

# Logs específicos
docker-compose logs -f agent

# Shell en contenedor
docker-compose exec backend bash
```

## ⚙️ Configuración

### Variables de Entorno (.env)

```bash
# === General ===
COMPOSE_PROJECT_NAME=sentinelmesh
ENVIRONMENT=development

# === Database ===
POSTGRES_USER=sentinelmesh
POSTGRES_PASSWORD=change-me-strong-password
POSTGRES_DB=sentinelmesh
DATABASE_URL=postgresql://sentinelmesh:change-me-strong-password@db:5432/sentinelmesh

# === Redis ===
REDIS_URL=redis://redis:6379/0

# === Backend ===
SECRET_KEY=$(openssl rand -hex 32)  # Generar aleatorio
JWT_ALGORITHM=HS256
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=30
CORS_ORIGINS=http://localhost:3000,http://localhost:5173

# === Frontend ===
VITE_API_URL=http://localhost:8000
VITE_WS_URL=ws://localhost:8000
```

### Generar Secret Key

```bash
# Generar clave segura
openssl rand -hex 32

# O usar Python
python -c "import secrets; print(secrets.token_hex(32))"
```

## 🧪 Desarrollo Local

### Backend (sin Docker)

```bash
cd backend
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Configurar
export DATABASE_URL=postgresql://user:pass@localhost:5432/sentinelmesh
export SECRET_KEY=dev-secret-key

# Ejecutar
uvicorn app.main:app --reload --port 8000
```

### Frontend (sin Docker)

```bash
cd frontend
npm install
npm run dev
```

### Agente (sin Docker)

```bash
cd agent
pip install -r requirements.txt
python -m src.sentinelmesh_agent
```

## 📚 Documentación

- [Arquitectura Detallada](docs/architecture.md)
- [API Reference](docs/api.md)
- [Guía de Deployment](docs/deployment.md)
- [Contribución](CONTRIBUTING.md)

## 🔒 Seguridad

Ver [docs/security.md](docs/security.md) para:
- Threat Model (STRIDE)
- Hardening guidelines
- Compliance (ISO 27001, SOC 2)

## 🤝 Contribución

1. Fork el repositorio
2. Crear rama: `git checkout -b feature/nueva-funcionalidad`
3. Commit: `git commit -m 'feat: descripción'`
4. Push: `git push origin feature/nueva-funcionalidad`
5. Abrir Pull Request

## 📄 Licencia

Proprietary - SentinelMesh Security Team

---

**Soporte:** support@sentinelmesh.io  
**Documentación:** https://docs.sentinelmesh.io
