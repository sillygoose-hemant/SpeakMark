#!/usr/bin/env bash
# Set up and run SpeakMark on this machine (macOS or Linux).
#
#   ./run-speakmark.sh               demo mode if no OpenRouter key in .env, live mode otherwise
#   ./run-speakmark.sh --mock        force demo mode (scripted conversations, no AI calls)
#   ./run-speakmark.sh --live        force live mode (needs OPENROUTER_API_KEY in .env)
#   ./run-speakmark.sh --no-ml       skip PyTorch/ECAPA (smaller install; voice ID is rough)
#   ./run-speakmark.sh --setup-only  install everything, don't start the servers
#   ./run-speakmark.sh --test        install, then run the backend and frontend unit tests
#
# Then open http://localhost:5173/?dev=1 (the dev panel has the demo scripts).
# Ports can be changed with BACKEND_PORT=8000 FRONTEND_PORT=5173.
# The Python environment lives on this machine's own disk (SPEAKMARK_VENV, default
# ~/.cache/speakmark/venv), so a shared or synced project folder is never fought over.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"
MODE="auto"
ML=1
ACTION="run"

for arg in "$@"; do
  case "$arg" in
    --mock) MODE="mock" ;;
    --live) MODE="live" ;;
    --no-ml) ML=0 ;;
    --setup-only) ACTION="setup" ;;
    --test) ACTION="test" ;;
    -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
    *) echo "Unknown option: $arg (see --help)"; exit 1 ;;
  esac
done

say() { printf '\033[1;35m▶ %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m! %s\033[0m\n' "$*"; }
die() { printf '\033[1;31m✗ %s\033[0m\n' "$*"; exit 1; }
have() { command -v "$1" >/dev/null 2>&1; }

OS="$(uname -s)"

# ---------------------------------------------------------------- tools
say "Checking tools"

if ! have uv; then
  say "Installing uv (Python package manager)"
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
  have uv || die "uv installed but not on PATH. Open a new terminal and run this script again."
fi

node_major() { node -v 2>/dev/null | sed -E 's/^v([0-9]+).*/\1/'; }
if ! have node || [ "$(node_major)" -lt 20 ]; then
  if [ "$OS" = "Darwin" ] && have brew; then
    say "Installing Node 22 with Homebrew"
    brew install node@22
    export PATH="$(brew --prefix node@22)/bin:$PATH"
  else
    die "Node 20+ is required (22 recommended). Install it from https://nodejs.org and run this again."
  fi
fi

if ! have pnpm; then
  say "Installing pnpm 9"
  if have corepack; then
    corepack enable >/dev/null 2>&1 && corepack prepare pnpm@9 --activate >/dev/null 2>&1 || true
  fi
  have pnpm || npm install -g pnpm@9 || die "Could not install pnpm. Try: npm install -g pnpm@9"
fi

if [ "$OS" = "Linux" ] && ! ldconfig -p 2>/dev/null | grep -q libsndfile; then
  warn "libsndfile not found. If the backend fails to start, install it: sudo apt-get install libsndfile1"
fi

echo "  uv $(uv --version | cut -d' ' -f2) · node $(node -v) · pnpm $(pnpm -v)"

# ---------------------------------------------------------------- .env
cd "$ROOT"
if [ ! -f .env ]; then
  say "Creating .env from .env.example"
  cp .env.example .env
fi

# Absolute path: the script changes directory before reading .env.
env_value() {
  { grep -E "^$1=" "$ROOT/.env" || true; } | tail -1 | cut -d= -f2- \
    | sed -E 's/[[:space:]]*#.*$//; s/^[[:space:]]+|[[:space:]]+$//g'
}

# ---------------------------------------------------------------- backend
say "Setting up the backend (Python 3.12)"
cd "$ROOT/backend"
export UV_PROJECT_ENVIRONMENT="${SPEAKMARK_VENV:-$HOME/.cache/speakmark/venv}"
export UV_LINK_MODE=copy
mkdir -p "$(dirname "$UV_PROJECT_ENVIRONMENT")"
if [ -d "$UV_PROJECT_ENVIRONMENT" ] && ! "$UV_PROJECT_ENVIRONMENT/bin/python" -c "import sys" >/dev/null 2>&1; then
  warn "Python environment at $UV_PROJECT_ENVIRONMENT is broken; recreating it"
  rm -rf "$UV_PROJECT_ENVIRONMENT"
fi
echo "  environment: $UV_PROJECT_ENVIRONMENT"
SYNC=(uv sync -p 3.12)
if [ "$ML" = 1 ]; then
  echo "  including PyTorch + ECAPA voice ID (about 1 GB the first time; use --no-ml to skip)"
  SYNC+=(--extra ml)
fi
"${SYNC[@]}" || { warn "Install failed; retrying once"; "${SYNC[@]}"; } \
  || die "Python packages could not be installed (see the error above)."

if [ -z "$(env_value SPEAKMARK_DATA_KEY)" ]; then
  say "Generating an encryption key (SPEAKMARK_DATA_KEY) in .env — keep it safe"
  KEY="$(uv run --no-sync python -c 'from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())')"
  if grep -qE '^SPEAKMARK_DATA_KEY=' "$ROOT/.env"; then
    tmp="$(mktemp)"
    sed -E "s|^SPEAKMARK_DATA_KEY=.*|SPEAKMARK_DATA_KEY=$KEY|" "$ROOT/.env" > "$tmp" && mv "$tmp" "$ROOT/.env"
  else
    echo "SPEAKMARK_DATA_KEY=$KEY" >> "$ROOT/.env"
  fi
fi

# ---------------------------------------------------------------- frontend
say "Setting up the frontend"
cd "$ROOT/frontend"
# node_modules from another machine may hold the wrong native binaries; pnpm repairs it.
pnpm install --frozen-lockfile || pnpm install
node scripts-copy-vad.mjs >/dev/null

# ---------------------------------------------------------------- test
if [ "$ACTION" = "test" ]; then
  say "Backend tests"
  (cd "$ROOT/backend" && uv run --no-sync pytest -q)
  say "Frontend tests"
  (cd "$ROOT/frontend" && pnpm test)
  say "All unit tests passed. Browser tests: cd frontend && pnpm exec playwright install chromium webkit && pnpm e2e"
  exit 0
fi

if [ "$ACTION" = "setup" ]; then
  say "Setup complete. Start with: ./run-speakmark.sh"
  exit 0
fi

# ---------------------------------------------------------------- run
KEY_SET="$(env_value OPENROUTER_API_KEY)"
case "$MODE" in
  mock) MOCK=1 ;;
  live) [ -n "$KEY_SET" ] || die "--live needs OPENROUTER_API_KEY in $ROOT/.env"; MOCK=0 ;;
  *) if [ -n "$KEY_SET" ]; then MOCK=0; else MOCK=1; fi ;;
esac

for port in "$BACKEND_PORT" "$FRONTEND_PORT"; do
  if (echo >"/dev/tcp/127.0.0.1/$port") >/dev/null 2>&1; then
    die "Port $port is already in use. Stop the other program or set BACKEND_PORT / FRONTEND_PORT."
  fi
done

PIDS=()
cleanup() {
  echo
  say "Stopping SpeakMark"
  for pid in "${PIDS[@]:-}"; do kill "$pid" 2>/dev/null || true; done
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

if [ "$MOCK" = 1 ]; then
  say "Starting in DEMO mode (no AI calls). Add OPENROUTER_API_KEY to .env for live mode."
else
  say "Starting in LIVE mode (OpenRouter). Accounts are off for local use."
fi

cd "$ROOT/backend"
SPEAKMARK_MOCK="$MOCK" SPEAKMARK_REQUIRE_AUTH=0 SPEAKMARK_COOKIE_SECURE=0 \
  uv run --no-sync uvicorn app.main:app --host 127.0.0.1 --port "$BACKEND_PORT" &
PIDS+=($!)

cd "$ROOT/frontend"
SPEAKMARK_BACKEND="http://127.0.0.1:$BACKEND_PORT" \
  pnpm exec vite --host 127.0.0.1 --port "$FRONTEND_PORT" --strictPort &
PIDS+=($!)

URL="http://localhost:$FRONTEND_PORT/?dev=1"
for _ in $(seq 1 60); do
  if curl -fs "http://127.0.0.1:$BACKEND_PORT/api/health" >/dev/null 2>&1 \
    && curl -fs "http://127.0.0.1:$FRONTEND_PORT" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

say "SpeakMark is running: $URL   (Ctrl+C to stop)"
if [ "$OS" = "Darwin" ]; then open "$URL" >/dev/null 2>&1 || true
elif have xdg-open; then xdg-open "$URL" >/dev/null 2>&1 || true; fi

wait
