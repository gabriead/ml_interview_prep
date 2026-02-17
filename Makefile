SHELL := /bin/bash

UV ?= uv
NPM ?= npm
OLLAMA ?= ollama

FRONTEND_DIR ?= frontend
BACKEND_APP ?= backend.app.main:app
BACKEND_HOST ?= 127.0.0.1
BACKEND_PORT ?= 8000
OLLAMA_CHAT_MODEL ?= deepseek-r1:70b
OLLAMA_EMBED_MODEL ?= nomic-embed-text
DUMP_DIR ?= dumps

.DEFAULT_GOAL := help

.PHONY: help install install-backend install-frontend dev dev-backend dev-frontend ingest pull-models dump-context reset-session build build-backend build-frontend clean clean-backend clean-frontend reset-data

help:
	@echo "Available targets:"
	@echo "  make install           Install backend and frontend dependencies"
	@echo "  make dev               Run backend and frontend together"
	@echo "  make dev-backend       Run FastAPI backend only"
	@echo "  make dev-frontend      Run React frontend only"
	@echo "  make ingest            Parse markdown curriculum and index ChromaDB"
	@echo "  make pull-models       Pull Ollama chat and embedding models"
	@echo "  make dump-context      Export full persisted conversation as markdown"
	@echo "  make reset-session     Clear persisted chat history and set mode=practice"
	@echo "  make build             Run backend compile check + frontend production build"
	@echo "  make clean             Remove build artifacts and caches"
	@echo "  make reset-data        Remove SQLite and Chroma persisted data"

install: install-backend install-frontend

install-backend:
	$(UV) sync

install-frontend:
	$(NPM) --prefix $(FRONTEND_DIR) install

dev-backend:
	$(UV) run uvicorn $(BACKEND_APP) --host $(BACKEND_HOST) --port $(BACKEND_PORT) --reload

dev-frontend:
	$(NPM) --prefix $(FRONTEND_DIR) run dev

dev:
	@echo "Starting backend on http://$(BACKEND_HOST):$(BACKEND_PORT) and frontend on http://127.0.0.1:5173"
	@set -m; \
	$(MAKE) --no-print-directory dev-backend & \
	backend_pid=$$!; \
	$(MAKE) --no-print-directory dev-frontend & \
	frontend_pid=$$!; \
	trap "kill $$backend_pid $$frontend_pid 2>/dev/null || true" INT TERM EXIT; \
	wait

ingest:
	$(UV) run python backend/scripts/ingest_curriculum.py

pull-models:
	$(OLLAMA) pull $(OLLAMA_CHAT_MODEL)
	$(OLLAMA) pull $(OLLAMA_EMBED_MODEL)

dump-context:
	@mkdir -p $(DUMP_DIR)
	@$(UV) run python backend/scripts/dump_conversation.py --output-dir $(DUMP_DIR)

reset-session:
	@$(UV) run python backend/scripts/reset_session.py

build: build-backend build-frontend

build-backend:
	$(UV) run python -m compileall backend

build-frontend:
	$(NPM) --prefix $(FRONTEND_DIR) run build

clean: clean-backend clean-frontend

clean-backend:
	find backend -name "__pycache__" -type d -prune -exec rm -rf {} +

clean-frontend:
	rm -rf $(FRONTEND_DIR)/dist

reset-data:
	rm -f backend/ml_tutor.db
	rm -rf backend/chroma_db
