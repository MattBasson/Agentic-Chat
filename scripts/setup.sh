#!/usr/bin/env bash
# setup.sh — First-time project setup
# Run this once after cloning the repo.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"
cd "$REPO_ROOT"

echo "==> Agentic Chat — setup"
echo ""

# ── Python ───────────────────────────────────────────────────────────────────
echo "[1/4] Checking Python version..."
python_version=$(python3 --version 2>&1 | awk '{print $2}')
required="3.11"
if python3 -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)"; then
    echo "      OK: Python $python_version"
else
    echo "      ERROR: Python 3.11+ required (found $python_version)"
    exit 1
fi

echo ""
echo "[2/4] Installing Python dependencies..."
pip install -e ".[dev]" --quiet
echo "      Done."

# ── Node ─────────────────────────────────────────────────────────────────────
echo ""
echo "[3/4] Installing Node dependencies..."
if ! command -v node &>/dev/null; then
    echo "      ERROR: Node.js not found. Install Node.js 18+ and try again."
    exit 1
fi
cd apps/web && npm install --silent
cd "$REPO_ROOT"
echo "      Done."

# ── .env ─────────────────────────────────────────────────────────────────────
echo ""
echo "[4/4] Setting up .env..."
if [ -f .env ]; then
    echo "      .env already exists — skipping."
else
    cp .env.example .env
    echo "      Created .env from .env.example."
    echo "      Edit .env to configure OLLAMA_BASE_URL and OLLAMA_MODEL."
fi

echo ""
echo "==> Setup complete!"
echo ""
echo "Next steps:"
echo "  1. Edit .env if needed (OLLAMA_BASE_URL, OLLAMA_MODEL)"
echo "  2. make check-ollama        # verify Ollama is running"
echo "  3. make dev-api             # start the API server"
echo "  4. make dev-web             # start the frontend (new terminal)"
echo "  5. Open http://localhost:3000"
