from fastapi import APIRouter

from app.api.v1.endpoints import auth, health, notebooks, retrieval, sources

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(notebooks.router)
api_router.include_router(sources.router)
api_router.include_router(retrieval.router)
