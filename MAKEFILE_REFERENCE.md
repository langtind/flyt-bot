# Makefile Quick Reference

Quick reference for all Makefile commands in the Reiseregning monorepo.

## 🚀 Quick Start

```bash
# Install everything and start development
make install && make dev
```

## 📦 Installation

| Command | Description |
|---------|-------------|
| `make install` | Install all dependencies (backend + frontend) |
| `make install-backend` | Install only backend dependencies (Python/uv) |
| `make install-frontend` | Install only frontend dependencies (Bun) |

## 💻 Development

| Command | Description |
|---------|-------------|
| `make dev` | **Start both backend and frontend in parallel** |
| `make backend` | Start backend server only (port 8000) |
| `make frontend` | Start frontend dev server only (port 3000) |

**Example workflow:**
```bash
# Terminal 1: Start everything
make dev

# Terminal 2: Run tests in watch mode
make test-watch
```

## 🧪 Testing

| Command | Description |
|---------|-------------|
| `make tests` | Run all backend tests |
| `make test-backend` | Same as `make tests` |
| `make test-watch` | Run tests in watch mode (auto-rerun on changes) |

## 🔍 Code Quality

| Command | Description |
|---------|-------------|
| `make lint` | Lint all code (backend + frontend) |
| `make lint-backend` | Lint backend Python code (ruff) |
| `make lint-frontend` | Lint frontend TypeScript code (ESLint) |
| `make format` | Format all code |
| `make format-backend` | Format backend Python code (ruff) |

## 🧹 Maintenance

| Command | Description |
|---------|-------------|
| `make clean` | Clean all build artifacts and runtime data |
| `make clean-backend` | Clean backend artifacts only |
| `make clean-frontend` | Clean frontend artifacts only |
| `make status` | Show git status, versions, and runtime data size |

**What gets cleaned:**
- `clean-backend`: `__pycache__`, `.pytest_cache`, `.ruff_cache`, `*.egg-info`
- `clean-frontend`: `dist`, `.vite`, `node_modules/.cache`
- `clean`: All of the above + `files/*/` runtime data

## 💾 Database

| Command | Description |
|---------|-------------|
| `make db-reset` | **⚠️ Reset conversation database** (deletes all data) |
| `make db-backup` | Backup database to `backups/` directory |

**Database files:**
- `checkpoints.db` - Main database
- `checkpoints.db-wal` - Write-ahead log
- `checkpoints.db-shm` - Shared memory

## 🏗️ Build & Deploy

| Command | Description |
|---------|-------------|
| `make build-frontend` | Build frontend for production (`frontend/dist/`) |

## 🛠️ Other Commands

| Command | Description | Example |
|---------|-------------|---------|
| `make cli` | Run CLI tool with arguments | `make cli ARGS="--file receipt.pdf"` |
| `make help` | Show all available commands with descriptions | - |

## 📁 Directory-Specific Makefiles

### Backend Makefile (`backend/Makefile`)

```bash
cd backend

make install      # Install Python dependencies
make backend      # Start backend server
make tests        # Run tests
make cli-sample   # Run CLI with sample.txt
make cli-fixtures # Run CLI with test fixtures
```

### Root vs Backend Makefiles

| Task | Root | Backend |
|------|------|---------|
| Start backend | `make backend` | `cd backend && make backend` |
| Run tests | `make tests` | `cd backend && make tests` |
| Install backend | `make install-backend` | `cd backend && make install` |
| Start both | `make dev` | ❌ Not available |

**Recommendation:** Use root Makefile for monorepo operations, backend Makefile only when working exclusively on backend.

## 🎨 Color Output

The Makefile uses colored output for better readability:
- 🟢 **Green**: Success messages and headers
- 🟡 **Yellow**: Section headers and info messages
- 🔴 **Red**: Warning messages (e.g., database reset)

## ⚙️ Customization

### Environment Variables

You can customize some behavior with environment variables:

```bash
# Backend Makefile variables
NAVN=John make cli-sample
STED=Bergen make cli-sample
SAMPLE_FILE=my-receipt.txt make cli-sample
```

### Parallel Execution

`make dev` uses `make -j2` to run backend and frontend in parallel. Both processes will output to the same terminal.

**To see logs clearly:**
- Option 1: Run in separate terminals (`make backend` and `make frontend`)
- Option 2: Use a terminal multiplexer (tmux/screen)
- Option 3: Check logs in IDE/editor

## 📝 Tips & Tricks

### 1. Quick Install & Start
```bash
make install && make dev
```

### 2. Check Project Health
```bash
make status
```

### 3. Clean Everything Before Fresh Start
```bash
make clean && make install && make dev
```

### 4. Backup Database Before Experiments
```bash
make db-backup && make dev
```

### 5. Format Before Commit
```bash
make format && git add . && git commit
```

### 6. Run Tests After Changes
```bash
make test-backend
# or watch mode for continuous testing
make test-watch
```

## 🐛 Troubleshooting

### "make: command not found"
Make sure you have `make` installed:
```bash
# macOS
brew install make

# Linux (usually pre-installed)
sudo apt install make
```

### "Port 8000 already in use"
Kill existing process or use different port:
```bash
lsof -ti:8000 | xargs kill -9
# or change port in backend Makefile
```

### "bun: command not found"
Install Bun:
```bash
curl -fsSL https://bun.sh/install | bash
```

### "uv: command not found"
Install uv:
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

## 📚 See Also

- [Root README](README.md) - Main project documentation
- [Backend README](backend/README.md) - Backend-specific docs
- [Frontend README](frontend/README.md) - Frontend-specific docs
- [Backend CLAUDE.md](backend/CLAUDE.md) - Comprehensive project guide
