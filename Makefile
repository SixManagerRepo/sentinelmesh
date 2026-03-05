# Makefile - SentinelMesh

.PHONY: help up down build logs ps clean setup

help: ## Mostrar ayuda
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

setup: ## Configuración inicial
	cp .env.example .env
	@echo "✅ Configuración inicial completada. Edita .env con tus valores."

up: ## Levantar todos los servicios
	docker-compose up -d
	@echo "🚀 Servicios iniciados. Esperando health checks..."
	@sleep 5
	@docker-compose ps

down: ## Detener todos los servicios
	docker-compose down

build: ## Reconstruir imágenes
	docker-compose build

logs: ## Ver logs de todos los servicios
	docker-compose logs -f

logs-backend: ## Ver logs del backend
	docker-compose logs -f backend

logs-frontend: ## Ver logs del frontend
	docker-compose logs -f frontend

ps: ## Estado de los servicios
	docker-compose ps

clean: ## Limpiar contenedores y volúmenes (⚠️ borra datos)
	docker-compose down -v
	@docker system prune -f

shell-backend: ## Shell en el contenedor backend
	docker-compose exec backend bash

shell-db: ## Shell en PostgreSQL
	docker-compose exec db psql -U sentinelmesh -d sentinelmesh

test-backend: ## Ejecutar tests del backend
	docker-compose exec backend pytest

install-agent: ## Instalar agente localmente
	cd agent && pip install -e .

format-backend: ## Formatear código backend
	cd backend && black app/ && isort app/

lint-backend: ## Lint código backend
	cd backend && flake8 app/ && mypy app/
