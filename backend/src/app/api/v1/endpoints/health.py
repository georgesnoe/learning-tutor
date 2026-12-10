from fastapi import APIRouter, Request, Response, status

router = APIRouter(tags=["health"])


@router.get("/health", summary="Vérifier la disponibilité de l'API")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/database", summary="Vérifier la connexion MongoDB")
async def database_health(request: Request, response: Response) -> dict[str, str]:
    database = getattr(request.app.state, "database", None)
    if database is None:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unavailable", "detail": "MongoDB is not configured"}

    try:
        await database.command("ping")
    except Exception:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unavailable", "detail": "MongoDB ping failed"}

    return {"status": "ok"}
