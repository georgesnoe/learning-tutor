from collections.abc import AsyncGenerator
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.db.client import connect_to_mongodb
from app.db.indexes import ensure_indexes

STATIC_DIR = Path(__file__).parent / "static"


async def lifespan(application: FastAPI) -> AsyncGenerator[None]:
    application.state.mongo_client = None
    application.state.database = None

    connection = await connect_to_mongodb()
    if connection is not None:
        client, database = connection
        application.state.mongo_client = client
        application.state.database = database
        await ensure_indexes(database)

    try:
        yield
    finally:
        if application.state.mongo_client is not None:
            await application.state.mongo_client.close()


settings = get_settings()
app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Learning Tutor API.",
    lifespan=lifespan,
)

app.include_router(api_router, prefix="/api/v1")


@app.get("/health", tags=["health"], include_in_schema=False)
async def root_health() -> dict[str, str]:
    return {"status": "ok"}


if (STATIC_DIR / "assets").is_dir():
    app.mount(
        "/assets",
        StaticFiles(directory=STATIC_DIR / "assets"),
        name="assets",
    )


@app.get("/{path:path}", include_in_schema=False)
async def serve_frontend(path: str) -> FileResponse:
    if path.startswith(("api/", "docs", "openapi.json", "redoc")):
        raise HTTPException(status_code=404)

    requested_file = (STATIC_DIR / path).resolve()
    static_root = STATIC_DIR.resolve()

    if requested_file.is_relative_to(static_root) and requested_file.is_file():
        return FileResponse(requested_file)

    index_file = STATIC_DIR / "index.html"
    if index_file.is_file():
        return FileResponse(index_file)

    raise HTTPException(status_code=404, detail="Frontend build not found")
