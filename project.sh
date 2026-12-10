#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
TASK="${1:---help}"

if [[ $# -gt 1 ]]; then
  echo "Error: only one task argument is supported." >&2
  exit 2
fi

run_backend() {
  (cd "$ROOT/backend" && "$@")
}

run_frontend() {
  (cd "$ROOT/frontend" && "$@")
}

show_help() {
  cat <<'EOF'
Usage: ./project.sh <task>

Tasks:
  --install        Install backend and frontend dependencies
  --dev            Show the commands to start both development servers
  --backend-dev    Start the FastAPI development server
  --frontend-dev   Start the Vite development server
  --test           Run backend and frontend tests
  --lint           Run backend and frontend linters
  --format         Format backend and frontend code
  --format-check   Check formatting without changing files
  --check          Run lint, format checks, type checks, and tests
  --build          Build the frontend for production
  --help           Show this help
EOF
}

case "$TASK" in
  --help|-h)
    show_help
    ;;
  --install)
    run_backend uv sync
    run_frontend npm ci
    ;;
  --dev)
    echo "Start the backend and frontend in two separate terminals:"
    echo "  ./project.sh --backend-dev"
    echo "  ./project.sh --frontend-dev"
    ;;
  --backend-dev)
    run_backend uv run --env-file ../.env uvicorn app.main:app --reload --app-dir src
    ;;
  --frontend-dev)
    run_frontend npm run dev
    ;;
  --test)
    run_backend uv run pytest
    run_frontend npm test -- --run
    ;;
  --lint)
    run_backend uv run ruff check .
    run_frontend npm run lint
    ;;
  --format)
    run_backend uv run ruff format .
    run_frontend npm run format
    ;;
  --format-check)
    run_backend uv run ruff format --check .
    run_frontend npm run format:check
    ;;
  --check)
    run_backend uv run ruff check .
    run_backend uv run ruff format --check .
    run_backend uv run pytest
    run_frontend npm run lint
    run_frontend npm run format:check
    run_frontend npm run typecheck
    run_frontend npm test -- --run
    ;;
  --build)
    run_frontend npm run build
    ;;
  *)
    echo "Error: unknown task '$TASK'." >&2
    echo "Run ./project.sh --help to see available tasks." >&2
    exit 2
    ;;
esac
