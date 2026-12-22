from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.models.user import User
from app.services.auth_service import AuthError, get_user_from_access_token

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
  credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> User:
  if credentials is None or credentials.scheme.lower() != "bearer":
    raise HTTPException(
      status_code=status.HTTP_401_UNAUTHORIZED,
      detail="Not authenticated",
      headers={"WWW-Authenticate": "Bearer"},
    )

  try:
    return await get_user_from_access_token(credentials.credentials)
  except AuthError as exc:
    raise HTTPException(
      status_code=exc.status_code,
      detail=exc.detail,
      headers={"WWW-Authenticate": "Bearer"},
    ) from exc
