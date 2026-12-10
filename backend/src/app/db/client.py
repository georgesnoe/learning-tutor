from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import get_settings


async def connect_to_mongodb() -> tuple[AsyncMongoClient, AsyncDatabase] | None:
    settings = get_settings()
    if not settings.mongodb_uri:
        return None

    client = AsyncMongoClient(
        settings.mongodb_uri,
        serverSelectionTimeoutMS=5_000,
    )
    await client.admin.command("ping")
    database = client[settings.mongodb_database]
    return client, database
