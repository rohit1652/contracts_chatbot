# Makefile for Docker operations

.PHONY: help build up down restart logs status clean ps exec migrate prod-up prod-down shell

# Default target
help:
	@echo "Contracts Chatbot Docker Commands"
	@echo "================================="
	@echo ""
	@echo "Usage: make [target]"
	@echo ""
	@echo "Targets:"
	@echo "  build      - Build the Docker image"
	@echo "  up         - Start all services (dev)"
	@echo "  down       - Stop all services"
	@echo "  restart    - Restart all services"
	@echo "  logs       - Show logs from services"
	@echo "  status     - Show status of containers"
	@echo "  clean      - Remove all containers, volumes, and images"
	@echo "  ps         - List running containers"
	@echo "  exec       - Execute command in app container"
	@echo "  migrate    - Run database migrations"
	@echo "  shell      - Open shell in app container"
	@echo "  prod-up    - Start production services"
	@echo "  prod-down  - Stop production services"
	@echo ""
	@echo "Examples:"
	@echo "  make build"
	@echo "  make up"
	@echo "  make logs SERVICE=app"
	@echo "  make shell"

build:
	@echo "Building Docker image..."
	docker build -t contracts-chatbot:latest .
	@echo "Build complete!"

up:
	@echo "Starting services (dev mode)..."
	docker-compose up -d
	@echo "Services started! Access at http://localhost:8501"

down:
	@echo "Stopping services..."
	docker-compose down
	@echo "Services stopped."

restart:
	@echo "Restarting services..."
	docker-compose restart
	@echo "Services restarted."

logs:
	docker-compose logs -f $(SERVICE)

status:
	@echo "Container status:"
	docker-compose ps

clean:
	@echo "This will remove all containers, volumes, and images!"
	@read -p "Are you sure? [y/N] " confirm; \
	if [ "$$confirm" = "y" ]; then \
		docker-compose down -v; \
		docker rmi contracts-chatbot:latest 2>/dev/null || true; \
		echo "Cleanup complete."; \
	else \
		echo "Cleanup cancelled."; \
	fi

ps:
	@echo "Running containers:"
	docker ps --filter "name=contracts_chatbot"

exec:
	@ifndef SERVICE
		@echo "Error: Please specify SERVICE=app or SERVICE=postgres"
		@exit 1
	@endif
	docker-compose exec $(SERVICE) bash

migrate:
	@echo "Running database migrations..."
	docker-compose exec app python -m src.db.migrations migrate

shell:
	docker-compose exec app bash

prod-up:
	@echo "Starting production services..."
	docker-compose -f docker-compose.prod.yml up -d
	@echo "Production services started! Access at http://localhost:8501"

prod-down:
	@echo "Stopping production services..."
	docker-compose -f docker-compose.prod.yml down
	@echo "Production services stopped."
