.PHONY: install install-api install-web dev-api dev-web test lint check-ollama help

# ── Setup ────────────────────────────────────────────────────────────────────

install: install-api install-web  ## Install all dependencies

install-api:  ## Install Python backend dependencies
	pip install -e ".[dev]"

install-web:  ## Install Node frontend dependencies
	cd apps/web && npm install

# ── Development servers ──────────────────────────────────────────────────────

dev-api:  ## Run the FastAPI backend with hot reload (requires .env)
	@test -f .env || (echo "ERROR: .env not found. Copy .env.example and configure it." && exit 1)
	uvicorn apps.api.main:app --reload --port $$(grep API_PORT .env | cut -d= -f2 | tr -d ' ' || echo 8000)

dev-web:  ## Run the Next.js frontend dev server
	cd apps/web && npm run dev

# ── Testing ──────────────────────────────────────────────────────────────────

test:  ## Run all Python tests
	python3 -m pytest tests/ -v

test-watch:  ## Run tests in watch mode (requires pytest-watch)
	python3 -m ptw tests/ -- -v

# ── Linting ──────────────────────────────────────────────────────────────────

lint:  ## Run ruff linter
	ruff check .

lint-fix:  ## Run ruff with auto-fix
	ruff check --fix .

# ── Utilities ────────────────────────────────────────────────────────────────

check-ollama:  ## Verify Ollama is running and the configured model is available
	@bash scripts/check_ollama.sh

# ── Help ─────────────────────────────────────────────────────────────────────

help:  ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*##' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*##"}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'
