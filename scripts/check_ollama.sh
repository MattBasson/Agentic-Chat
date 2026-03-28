#!/usr/bin/env bash
# check_ollama.sh — Verify Ollama is running and the configured model is available.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"

# Load .env if present
if [ -f "$REPO_ROOT/.env" ]; then
    # Export only the relevant vars, ignore comments and blank lines
    export $(grep -E '^(OLLAMA_BASE_URL|OLLAMA_MODEL)=' "$REPO_ROOT/.env" | xargs) 2>/dev/null || true
fi

BASE_URL="${OLLAMA_BASE_URL:-http://localhost:11434/v1}"
MODEL="${OLLAMA_MODEL:-qwen3:latest}"

# Strip /v1 suffix to get the Ollama root for the /api/tags endpoint
OLLAMA_ROOT="${BASE_URL%/v1}"

echo "==> Checking Ollama"
echo "    Base URL : $BASE_URL"
echo "    Model    : $MODEL"
echo ""

# ── Check reachability ───────────────────────────────────────────────────────
if ! curl -sf "$OLLAMA_ROOT/api/tags" -o /dev/null 2>&1; then
    echo "ERROR: Cannot reach Ollama at $OLLAMA_ROOT"
    echo ""
    echo "Make sure Ollama is running:"
    echo "  ollama serve"
    exit 1
fi
echo "  [OK] Ollama is reachable."

# ── Check model ──────────────────────────────────────────────────────────────
model_name="${MODEL%%:*}"  # strip tag for matching
if curl -sf "$OLLAMA_ROOT/api/tags" | grep -q "\"$model_name"; then
    echo "  [OK] Model '$MODEL' is available."
else
    echo ""
    echo "WARNING: Model '$MODEL' not found locally."
    echo "Pull it with:"
    echo "  ollama pull $MODEL"
    exit 1
fi

echo ""
echo "==> All checks passed. Ready to run."
