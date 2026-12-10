from pymongo.asynchronous.database import AsyncDatabase


async def ensure_indexes(database: AsyncDatabase) -> None:
    """Create application indexes here as features are introduced."""
    # Example:
    # await database["users"].create_index("email", unique=True)
    return None
