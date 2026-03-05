# SentinelMesh

Plataforma de Monitoreo de Seguridad Multi-Agente

## 🏗️ Arquitectura

Ver [Arquitectura C4](./README.md#-arquitectura-c4---nivel-de-contenedores)

## 🚀 Quick Start

```bash
# 1. Setup inicial
make setup
# Editar .env con valores seguros

# 2. Iniciar servicios
make up

# 3. Ver estado
make ps
```

## 📁 Estructura

```
sentinelmesh/
├── docker-compose.yml    # Orquestación completa
├── Makefile             # Comandos útiles
├── backend/             # FastAPI + Python
├── frontend/            # React + TypeScript
├── agent/               # Agente Python
└── docs/                # Documentación
```

## 🛠️ Comandos Make

| Comando | Descripción |
|---------|-------------|
| `make setup` | Configuración inicial |
| `make up` | Iniciar servicios |
| `make down` | Detener servicios |
| `make logs` | Ver logs |
| `make build` | Reconstruir imágenes |
| `make clean` | Limpiar todo (⚠️) |

## 📚 Documentación

- [Backend](./backend/README.md)
- [Frontend](./frontend/README.md)
- [Agente](./agent/README.md)

## 🔐 Seguridad

Ver [docs/security.md](./docs/security.md)
