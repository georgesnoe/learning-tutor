# Learning Tutor

A monorepo foundation for **React + TypeScript** served by **FastAPI**, backed by **MongoDB**, and designed for deployment to Render through a single URL.

## Architecture

- `backend/`: FastAPI application, Python dependencies managed with uv, and the asynchronous PyMongo driver.
- `frontend/`: React, TypeScript, and Vite application.
- `Dockerfile`: multi-stage build that compiles the frontend and packages it as FastAPI static assets.
- `render.yaml`: Render Blueprint for a single Web Service.
- `.github/workflows/ci.yml`: linting, formatting, tests, TypeScript checks, and Docker image build.

In production, FastAPI exposes the API and serves the compiled frontend from the **same origin**. This setup does not require a separate frontend server or CORS configuration.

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

Vite writes the build output to `backend/src/app/static`. Start FastAPI from the `backend` directory to serve both the API and frontend on the same port.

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

| Variable           | Description                                             |
| ------------------ | ------------------------------------------------------- |
| `APP_ENV`          | Application environment (`development` or `production`) |
| `APP_NAME`         | Name displayed in the API documentation                 |
| `MONGODB_URI`      | MongoDB connection URI                                  |
| `MONGODB_DATABASE` | MongoDB database name                                   |
