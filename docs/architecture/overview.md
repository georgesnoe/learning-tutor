# Architecture Overview

This repository is a monorepo containing a FastAPI backend and a React/TypeScript frontend.

## Production architecture

The Dockerfile uses a multi-stage build:

1. Node.js installs the frontend dependencies and builds the Vite application.
2. Python installs the API dependencies with uv.
3. The compiled frontend assets are copied into `backend/src/app/static`.
4. A single Uvicorn process serves the API, API documentation, and static frontend.

MongoDB is an external managed service (MongoDB Atlas is recommended). It is not deployed as a production container on Render.

## API routes

- `/health`: Render health check.
- `/api/v1/health`: API availability check.
- `/api/v1/health/database`: MongoDB connectivity check.
- `/docs`: OpenAPI documentation.

## Development workflow

Vite serves the frontend with hot module replacement (HMR) and proxies API requests to FastAPI. A local MongoDB instance can be started with Docker Compose.
