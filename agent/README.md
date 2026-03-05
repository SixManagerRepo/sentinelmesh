# Agente SentinelMesh

## Instalación Rápida

### Linux/macOS

```bash
curl -sSL https://install.sentinelmesh.io | bash
```

### Windows (PowerShell Admin)

```powershell
iwr -useb https://install.sentinelmesh.io/windows.ps1 | iex
```

## Configuración

```bash
# El agente se configura automáticamente al registrarse
# Para configuración manual, editar:
/etc/sentinelmesh/agent.json
```

## Comandos

```bash
# Iniciar agente
sentinelmesh-agent start

# Ver estado
sentinelmesh-agent status

# Ver logs
sentinelmesh-agent logs
```

## Desarrollo

```bash
pip install -r requirements.txt
python -m src.sentinelmesh_agent
```
