# Backend SentinelMesh

## Desarrollo

```bash
# Instalar dependencias
pip install -r requirements.txt

# Configurar variables de entorno
export DATABASE_URL=postgresql://...
export SECRET_KEY=...

# Ejecutar
uvicorn app.main:app --reload
```

## Estructura

```
app/
├── core/          # Configuración, seguridad, logging
├── api/           # Routers y endpoints
├── models/        # SQLAlchemy models
├── services/      # Lógica de negocio
├── websocket/     # WebSocket handlers
└── tasks/         # Celery tasks
```

## Tests

```bash
pytest
```
