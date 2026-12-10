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

## Checks

Run all checks from the repository root:

```bash
make check
```

Or run them separately:

```bash
cd backend && uv run ruff check . && uv run ruff format --check . && uv run pytest
cd frontend && npm run lint && npm run format:check && npm run typecheck && npm test -- --run
```

## Local production build

```bash
cd frontend
npm run build
```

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

| Variable | Description |
| --- | --- |
| `APP_ENV` | Application environment (`development` or `production`) |
| `APP_NAME` | Name displayed in the API documentation |
| `MONGODB_URI` | MongoDB connection URI |
| `MONGODB_DATABASE` | MongoDB database name |

Never commit secrets or the `.env` file.

## Next steps

- Define the business domains and API modules.
- Add Pydantic models and feature-specific repositories.
- Define MongoDB indexes and an index migration strategy.
- Add integration tests that use a dedicated test database.
- Define authentication, authorization, logging, and observability.
- Add a MongoDB Atlas backup strategy.
