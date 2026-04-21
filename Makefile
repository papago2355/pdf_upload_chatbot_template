MODEL ?= gemma4:26b

.PHONY: help up down build logs ps pull-model shell backend-logs frontend-logs clean

help:
	@echo "Targets:"
	@echo "  make up             Build + start all services (detached)"
	@echo "  make down           Stop all services"
	@echo "  make build          Build images without starting"
	@echo "  make logs           Tail all service logs"
	@echo "  make ps             Show service status"
	@echo "  make pull-model     Pull \$$MODEL (default: $(MODEL)) into Ollama"
	@echo "  make shell          Open a shell in the backend container"
	@echo "  make backend-logs   Tail backend logs"
	@echo "  make frontend-logs  Tail frontend logs"
	@echo "  make clean          Stop and remove volumes (DESTROYS DATA)"

up:
	docker compose up -d --build

down:
	docker compose down

build:
	docker compose build

logs:
	docker compose logs -f --tail=200

ps:
	docker compose ps

pull-model:
	docker compose exec ai-chatbot-ollama ollama pull $(MODEL)

shell:
	docker compose exec backend bash

backend-logs:
	docker compose logs -f --tail=200 backend

frontend-logs:
	docker compose logs -f --tail=200 frontend

clean:
	docker compose down -v
