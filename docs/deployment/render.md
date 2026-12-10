# Deploying to Render

The repository defines a single Docker-based Web Service in `render.yaml`.

## Configuration

- Runtime: Docker.
- Dockerfile: `./Dockerfile`.
- Health check path: `/health`.
- Frontend build: Node.js stage in the Dockerfile.
- Backend: Python stage, with dependencies installed by uv.
- MongoDB: external service; its connection URI is stored in Render environment variables.

## Deployment steps

1. Push the repository to GitHub.
2. Create a Render Blueprint from this repository.
3. Add the secret environment variable `MONGODB_URI`.
4. Review the build logs and confirm that the health check passes.
5. Test `/docs`, `/api/v1/health`, and a frontend route.

## Deployments

The Blueprint uses `autoDeployTrigger: checksPass`. Configure required CI checks on the production branch in GitHub. Deployments and rollbacks to previous versions can then be managed through Render.
