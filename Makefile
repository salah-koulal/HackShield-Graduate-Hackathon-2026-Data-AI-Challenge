BACKEND_DIR := backend
FRONTEND_DIR := frontend
BACKEND_HOST ?= 127.0.0.1
BACKEND_PORT ?= 8000
BACKEND_RELOAD ?= --reload

.DEFAULT_GOAL := help

.PHONY: help install install-backend install-frontend install-rag install-vision backend frontend test-synthetic clean

help:
	@echo "VeriClaim - available targets:"
	@echo "  make install           Install backend (uv) and frontend dependencies"
	@echo "  make backend           Run the FastAPI backend on $(BACKEND_HOST):$(BACKEND_PORT)"
	@echo "  make frontend          Run the Next.js frontend on http://localhost:3000"
	@echo "  make install-rag       Optional: install RAG extras with uv (sentence-transformers)"
	@echo "  make install-vision    Optional: install torch/transformers with uv for image analysis"
	@echo "  make test-synthetic    Run the four synthetic cases (backend must be running)"
	@echo "  make clean             Remove build/test caches (keeps DB and uploads)"

install: install-backend install-frontend

install-backend:
	@command -v uv >/dev/null 2>&1 || { echo "uv is required: https://docs.astral.sh/uv/"; exit 1; }
	@echo ">> Installing backend dependencies with uv"
	cd $(BACKEND_DIR) && uv sync
	@cd $(BACKEND_DIR) && test -f .env || printf 'DATABASE_URL=sqlite:///./insurance.db\nFRONTEND_URL=http://localhost:3000\nUPLOAD_DIR=uploads\nMAX_FILE_SIZE_MB=20\n' > .env

install-frontend:
	@echo ">> Installing frontend dependencies"
	cd $(FRONTEND_DIR) && npm install
	@cd $(FRONTEND_DIR) && test -f .env.local || cp .env.example .env.local

install-rag:
	@command -v uv >/dev/null 2>&1 || { echo "uv is required: https://docs.astral.sh/uv/"; exit 1; }
	@echo ">> Installing optional RAG dependencies with uv"
	cd $(BACKEND_DIR) && uv sync --extra rag

install-vision:
	@command -v uv >/dev/null 2>&1 || { echo "uv is required: https://docs.astral.sh/uv/"; exit 1; }
	@echo ">> Installing optional vision dependencies with uv (torch is large)"
	cd $(BACKEND_DIR) && uv sync --extra vision

backend:
	@echo ">> Starting backend on http://$(BACKEND_HOST):$(BACKEND_PORT)"
	cd $(BACKEND_DIR) && PYTHONPATH=..:. .venv/bin/uvicorn main:app --host $(BACKEND_HOST) --port $(BACKEND_PORT) $(BACKEND_RELOAD)

frontend:
	@echo ">> Starting frontend on http://localhost:3000"
	cd $(FRONTEND_DIR) && npm run dev

test-synthetic:
	@echo ">> Running supplied synthetic cases against http://$(BACKEND_HOST):$(BACKEND_PORT)"
	cd $(BACKEND_DIR) && .venv/bin/python scripts/run_synthetic_cases.py --base-url http://$(BACKEND_HOST):$(BACKEND_PORT)

clean:
	rm -rf $(FRONTEND_DIR)/.next $(FRONTEND_DIR)/tsconfig.tsbuildinfo
	find $(BACKEND_DIR) -name '__pycache__' -type d -prune -exec rm -rf {} +
	find $(BACKEND_DIR) -name '.pytest_cache' -type d -prune -exec rm -rf {} +
