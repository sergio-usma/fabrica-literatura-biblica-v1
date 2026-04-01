#!/usr/bin/env bash
# ══════════════════════════════════════════════════════════
# INNOVALABS — Fábrica de Literatura Bíblica v4.0
# App startup script (run from project root)
# ══════════════════════════════════════════════════════════
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "  INNOVALABS — Fábrica de Literatura Bíblica v4.0"
echo "  NVIDIA Jetson AGX Orin 64GB / aarch64"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

cd "$PROJECT_ROOT"

# ── Check Python ──────────────────────────────────────────
PYTHON=${PYTHON:-python3}
if ! command -v "$PYTHON" &>/dev/null; then
  echo "ERROR: python3 not found" && exit 1
fi
echo "Python: $($PYTHON --version)"

# ── Virtual env ───────────────────────────────────────────
VENV="$PROJECT_ROOT/.venv"
if [ ! -d "$VENV" ]; then
  echo "Creating virtual environment at $VENV..."
  $PYTHON -m venv "$VENV"
fi
source "$VENV/bin/activate"

# ── Install dependencies ──────────────────────────────────
pip install -q --upgrade pip
pip install -q -r app/requirements.txt

# ── Ensure data/log dirs ──────────────────────────────────
mkdir -p data logs data/chunks

# ── Check Ollama ──────────────────────────────────────────
if curl -sf http://localhost:11434/api/tags > /dev/null; then
  echo "✓ Ollama running"
else
  echo "⚠ Ollama not reachable at localhost:11434 — pipeline will fail"
fi

# ── Parse command ─────────────────────────────────────────
CMD=${1:-serve}
shift || true

case "$CMD" in
  serve)
    echo "Starting dashboard server on port ${PORT:-9999}..."
    exec python -m app.main serve --port "${PORT:-9999}" "$@"
    ;;
  run)
    echo "Running one pipeline cycle..."
    exec python -m app.main run "$@"
    ;;
  status)
    python -m app.main status
    ;;
  bible)
    python -m app.main bible
    ;;
  *)
    echo "Usage: $0 [serve|run|status|bible]"
    exit 1
    ;;
esac
