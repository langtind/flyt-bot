# Reiseregning Monorepo Makefile
# Manages both backend (Python/FastAPI) and frontend (React/Vite)

.PHONY: help install dev backend frontend tests clean lint format status

# Colors for output
RED := \033[0;31m
GREEN := \033[0;32m
YELLOW := \033[1;33m
NC := \033[0m # No Color

help:
	@echo "$(GREEN)Reiseregning Monorepo Commands$(NC)"
	@echo ""
	@echo "$(YELLOW)Setup & Installation:$(NC)"
	@echo "  make install        Install all dependencies (backend + frontend)"
	@echo "  make install-backend Install backend dependencies"
	@echo "  make install-frontend Install frontend dependencies"
	@echo ""
	@echo "$(YELLOW)Development:$(NC)"
	@echo "  make dev            Start both backend and frontend in parallel"
	@echo "  make backend        Start backend server only"
	@echo "  make frontend       Start frontend dev server only"
	@echo ""
	@echo "$(YELLOW)Testing:$(NC)"
	@echo "  make tests          Run all tests (backend)"
	@echo "  make test-backend   Run backend tests"
	@echo "  make test-watch     Run backend tests in watch mode"
	@echo ""
	@echo "$(YELLOW)Code Quality:$(NC)"
	@echo "  make lint           Lint all code (backend + frontend)"
	@echo "  make lint-backend   Lint backend Python code"
	@echo "  make lint-frontend  Lint frontend TypeScript code"
	@echo "  make format         Format all code"
	@echo "  make format-backend Format backend Python code"
	@echo ""
	@echo "$(YELLOW)Maintenance:$(NC)"
	@echo "  make clean          Clean all build artifacts and caches"
	@echo "  make clean-backend  Clean backend artifacts"
	@echo "  make clean-frontend Clean frontend artifacts"
	@echo "  make status         Show git status and project info"
	@echo ""
	@echo "$(YELLOW)Database:$(NC)"
	@echo "  make db-reset       Reset conversation database"
	@echo "  make db-backup      Backup conversation database"
	@echo ""

# Installation targets
install: install-backend install-frontend
	@echo "$(GREEN)✅ All dependencies installed$(NC)"

install-backend:
	@echo "$(YELLOW)📦 Installing backend dependencies...$(NC)"
	cd backend && uv sync
	@echo "$(GREEN)✅ Backend dependencies installed$(NC)"

install-frontend:
	@echo "$(YELLOW)📦 Installing frontend dependencies...$(NC)"
	cd frontend && bun install
	@echo "$(GREEN)✅ Frontend dependencies installed$(NC)"

# Development servers
dev:
	@echo "$(GREEN)🚀 Starting backend and frontend...$(NC)"
	@echo "$(YELLOW)Backend: http://localhost:8000$(NC)"
	@echo "$(YELLOW)Frontend: http://localhost:3000$(NC)"
	@echo ""
	@$(MAKE) -j2 backend frontend

backend:
	@echo "$(GREEN)🚀 Starting backend server...$(NC)"
	cd backend && uv run uvicorn api.main:app --reload --port 8000

frontend:
	@echo "$(GREEN)🚀 Starting frontend dev server...$(NC)"
	cd frontend && bun run dev

# Testing
tests: test-backend

test-backend:
	@echo "$(YELLOW)🧪 Running backend tests...$(NC)"
	cd backend && uv run pytest -v

test-watch:
	@echo "$(YELLOW)🧪 Running backend tests in watch mode...$(NC)"
	cd backend && uv run pytest-watch -v

# Linting
lint: lint-backend lint-frontend

lint-backend:
	@echo "$(YELLOW)🔍 Linting backend...$(NC)"
	cd backend && uv run ruff check .

lint-frontend:
	@echo "$(YELLOW)🔍 Linting frontend...$(NC)"
	cd frontend && bun run lint

# Formatting
format: format-backend

format-backend:
	@echo "$(YELLOW)✨ Formatting backend code...$(NC)"
	cd backend && uv run ruff format .
	@echo "$(GREEN)✅ Backend code formatted$(NC)"

# Cleanup
clean: clean-backend clean-frontend
	@echo "$(YELLOW)🧹 Cleaning runtime data...$(NC)"
	rm -rf files/*/
	@echo "$(GREEN)✅ All cleaned$(NC)"

clean-backend:
	@echo "$(YELLOW)🧹 Cleaning backend...$(NC)"
	cd backend && rm -rf .pytest_cache __pycache__ .ruff_cache
	find backend -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find backend -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	@echo "$(GREEN)✅ Backend cleaned$(NC)"

clean-frontend:
	@echo "$(YELLOW)🧹 Cleaning frontend...$(NC)"
	cd frontend && rm -rf dist .vite node_modules/.cache
	@echo "$(GREEN)✅ Frontend cleaned$(NC)"

# Database management
db-reset:
	@echo "$(RED)⚠️  Resetting conversation database...$(NC)"
	rm -f checkpoints.db checkpoints.db-wal checkpoints.db-shm
	@echo "$(GREEN)✅ Database reset$(NC)"

db-backup:
	@echo "$(YELLOW)💾 Backing up database...$(NC)"
	@mkdir -p backups
	@cp checkpoints.db backups/checkpoints-$$(date +%Y%m%d-%H%M%S).db 2>/dev/null || echo "$(YELLOW)No database to backup$(NC)"
	@echo "$(GREEN)✅ Database backed up to backups/$(NC)"

# Project status
status:
	@echo "$(GREEN)📊 Project Status$(NC)"
	@echo ""
	@echo "$(YELLOW)Git Status:$(NC)"
	@git status -s || echo "Not a git repo"
	@echo ""
	@echo "$(YELLOW)Backend:$(NC)"
	@cd backend && uv run python --version 2>/dev/null || echo "Python not installed"
	@echo ""
	@echo "$(YELLOW)Frontend:$(NC)"
	@cd frontend && bun --version 2>/dev/null || echo "Bun not installed"
	@echo ""
	@echo "$(YELLOW)Runtime Data:$(NC)"
	@du -sh files/ 2>/dev/null || echo "No runtime data"
	@du -sh checkpoints.db* 2>/dev/null || echo "No database"
	@echo ""

# Build for production
build-frontend:
	@echo "$(YELLOW)🏗️  Building frontend for production...$(NC)"
	cd frontend && bun run build
	@echo "$(GREEN)✅ Frontend built$(NC)"

# CLI tool shortcut
cli:
	@echo "$(YELLOW)🖥️  Running CLI client...$(NC)"
	cd tools/cli && python run.py $(ARGS)
