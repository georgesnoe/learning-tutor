# Learning Tutor

A monorepo foundation for **React + TypeScript** served by **FastAPI**, backed by **MongoDB**, and designed for deployment to Render through a single URL.

## Architecture

- `backend/`: FastAPI application, Python dependencies managed with uv, and the asynchronous PyMongo driver.
- `frontend/`: React, TypeScript, and Vite application.
- `docs/`: architecture, deployment, release, and frontend integration documentation.
- `Dockerfile`: multi-stage build that compiles the frontend and packages it as FastAPI static assets.
- `render.yaml`: Render Blueprint for a single Web Service.
- `.github/workflows/ci.yml`: linting, formatting, tests, TypeScript checks, and Docker image build.

In production, FastAPI exposes the API and serves the compiled frontend from the **same origin**. This setup does not require a separate frontend server or CORS configuration.

## Authentication

The backend currently provides email/password registration and login, short-lived JWT access tokens, rotating refresh tokens in an HttpOnly cookie, current-user lookup, and session logout.

**Frontend developers:** start with the [Authentication Integration Guide](docs/authentication.md). It documents the exact API routes and payloads, cookie behavior, TypeScript types, session restoration and refresh flow, error handling, role-aware UI boundaries, and current backend limitations.

Authentication endpoints are under `/api/v1/auth`; the interactive OpenAPI specification is available at `/docs` while the backend is running. The frontend should keep access tokens in memory and must never read or persist the HttpOnly refresh cookie.

## Requirements

- Python 3.13
- uv
- Node.js 22 or later and npm
- Docker Desktop (optional, for local MongoDB)

## Local development

1. Copy `.env.example` to `.env` in the repository root.
2. Install dependencies:

```bash
cd backend && uv sync
cd ../frontend && npm ci
```

3. Start MongoDB locally (optional when using a remote database URI):

```bash
docker compose up -d mongodb
```

4. Start the API in one terminal:

```bash
cd backend
uv run --env-file ../.env uvicorn app.main:app --reload --app-dir src
```

5. Start Vite in another terminal:

```bash
cd frontend
npm run dev
```

Vite proxies `/api` and `/health` requests to FastAPI. The development frontend is available at http://localhost:5173, and the API documentation is available at http://localhost:8000/docs.

## Git hooks

Install Pre-commit once, then enable the repository hooks:

```bash
uv tool install pre-commit
pre-commit install --config .pre-commit-config.yaml
```

The hooks check YAML/TOML files, whitespace, Ruff, and Prettier before each commit.

## Project commands

The repository includes equivalent command-line helpers for Windows Command Prompt, PowerShell, and Bash:

- `project.cmd`
- `project.ps1`
- `project.sh`

Run them from the repository root. Each helper accepts one task argument:

| Task             | Description                                              |
| ---------------- | -------------------------------------------------------- |
| `--install`      | Install backend and frontend dependencies                |
| `--dev`          | Print the commands for starting both development servers |
| `--backend-dev`  | Start the FastAPI development server                     |
| `--frontend-dev` | Start the Vite development server                        |
| `--test`         | Run backend and frontend tests                           |
| `--lint`         | Run backend and frontend linters                         |
| `--format`       | Format backend and frontend code                         |
| `--format-check` | Check formatting without changing files                  |
| `--check`        | Run lint, formatting checks, type checks, and tests      |
| `--build`        | Build the frontend for production                        |
| `--help`         | Show available tasks                                     |

Examples:

```powershell
.\project.ps1 --install
.\project.ps1 --check
.\project.ps1 --backend-dev
```

```cmd
project.cmd --install
project.cmd --check
project.cmd --frontend-dev
```

```bash
./project.sh --install
./project.sh --check
./project.sh --build
```

Start the backend and frontend development servers in separate terminals using `--backend-dev` and `--frontend-dev`.

## Local production build

Run `--build` with the command helper for your shell. Vite writes the build output to `backend/src/app/static`.

Start FastAPI from the `backend` directory to serve both the API and frontend on the same port.

To build and run the complete Docker image:

```bash
docker build -t learning-tutor .
docker run --rm -p 8000:8000 -e MONGODB_URI="mongodb://host.docker.internal:27017" learning-tutor
```

## Render deployment

1. Push the repository to GitHub.
2. In Render, create a **Blueprint** from the repository and apply `render.yaml`.
3. Set `MONGODB_URI` to your MongoDB Atlas connection string in the Render environment variables.
4. Render builds the multi-stage Dockerfile and starts a single Web Service.
5. The health check uses `/health`.

Automatic deployment is configured to wait for CI checks (`autoDeployTrigger: checksPass`). Configure GitHub branch protection and required status checks to enforce this requirement.

## Environment variables

| Variable                      | Description                                                                 |
| ----------------------------- | --------------------------------------------------------------------------- |
| `APP_ENV`                     | Application environment (`development` or `production`)                     |
| `APP_NAME`                    | Name displayed in the API documentation                                     |
| `MONGODB_URI`                 | MongoDB connection URI                                                      |
| `MONGODB_DATABASE`            | MongoDB database name                                                       |
| `JWT_SECRET_KEY`              | Secret used to sign access tokens; use a strong, unique value in production |
| `JWT_ALGORITHM`               | JWT signing algorithm (default: `HS256`)                                    |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access-token lifetime (default: 15)                                         |
| `REFRESH_TOKEN_EXPIRE_DAYS`   | Refresh-token lifetime (default: 14)                                        |
| `REFRESH_COOKIE_NAME`         | Refresh cookie name (default: `refresh_token`)                              |
| `REFRESH_COOKIE_PATH`         | Refresh cookie path (default: `/api/v1/auth`)                               |
| `REFRESH_COOKIE_SECURE`       | Set to `true` when serving over HTTPS                                       |
| `REFRESH_COOKIE_SAMESITE`     | Cookie policy: `lax`, `strict`, or `none`                                   |
| `REFRESH_COOKIE_DOMAIN`       | Optional cookie domain; leave unset for host-only cookie                    |

See [docs/authentication.md](docs/authentication.md) for the full frontend authentication contract and security notes.
