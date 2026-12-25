from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.models.user import User
from app.schemas.auth import (
  AuthSessionResponse,
  LoginRequest,
  MessageResponse,
  RegisterRequest,
  TokenResponse,
  UserResponse,
)
from app.services.auth_service import (
  AuthError,
  TokenPair,
  authenticate_user,
  register_user,
  revoke_all_user_tokens,
  revoke_refresh_token,
  rotate_refresh_token,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_refresh_cookie(response: Response, token: str, expires_at: datetime) -> None:
  settings = get_settings()
  max_age = max(0, int((expires_at - datetime.now(expires_at.tzinfo)).total_seconds()))
  response.set_cookie(
    key=settings.refresh_cookie_name,
    value=token,
    max_age=max_age,
    httponly=True,
    secure=settings.refresh_cookie_secure,
    samesite=settings.refresh_cookie_samesite,
    path=settings.refresh_cookie_path,
    domain=settings.refresh_cookie_domain,
  )


def _clear_refresh_cookie(response: Response) -> None:
  settings = get_settings()
  response.delete_cookie(
    key=settings.refresh_cookie_name,
    path=settings.refresh_cookie_path,
    domain=settings.refresh_cookie_domain,
  )


def _to_session_response(user: User, tokens: TokenPair) -> AuthSessionResponse:
  return AuthSessionResponse(
    user=UserResponse.model_validate(user),
    tokens=TokenResponse(
      access_token=tokens.access_token,
      expires_in=tokens.expires_in,
    ),
  )


def _request_meta(request: Request) -> tuple[str | None, str | None]:
  user_agent = request.headers.get("user-agent")
  ip_address = request.client.host if request.client else None
  return user_agent, ip_address


@router.post(
  "/register",
  response_model=AuthSessionResponse,
  status_code=status.HTTP_201_CREATED,
)
async def register(
  payload: RegisterRequest,
  request: Request,
  response: Response,
) -> AuthSessionResponse:
  user_agent, ip_address = _request_meta(request)
  try:
    user, tokens = await register_user(
      email=payload.email,
      password=payload.password,
      full_name=payload.full_name,
      user_agent=user_agent,
      ip_address=ip_address,
    )
  except AuthError as exc:
    raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

  _set_refresh_cookie(response, tokens.refresh_token, tokens.refresh_expires_at)
  return _to_session_response(user, tokens)


@router.post("/login", response_model=AuthSessionResponse)
async def login(
  payload: LoginRequest,
  request: Request,
  response: Response,
) -> AuthSessionResponse:
  user_agent, ip_address = _request_meta(request)
  try:
    user, tokens = await authenticate_user(
      email=payload.email,
      password=payload.password,
      user_agent=user_agent,
      ip_address=ip_address,
    )
  except AuthError as exc:
    raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

  _set_refresh_cookie(response, tokens.refresh_token, tokens.refresh_expires_at)
  return _to_session_response(user, tokens)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(request: Request, response: Response) -> TokenResponse:
  settings = get_settings()
  raw_refresh_token = request.cookies.get(settings.refresh_cookie_name)
  user_agent, ip_address = _request_meta(request)

  try:
    _, tokens = await rotate_refresh_token(
      raw_refresh_token,
      user_agent=user_agent,
      ip_address=ip_address,
    )
  except AuthError as exc:
    _clear_refresh_cookie(response)
    raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

  _set_refresh_cookie(response, tokens.refresh_token, tokens.refresh_expires_at)
  return TokenResponse(
    access_token=tokens.access_token,
    expires_in=tokens.expires_in,
  )


@router.post("/logout", response_model=MessageResponse)
async def logout(request: Request, response: Response) -> MessageResponse:
  settings = get_settings()
  raw_refresh_token = request.cookies.get(settings.refresh_cookie_name)
  await revoke_refresh_token(raw_refresh_token)
  _clear_refresh_cookie(response)
  return MessageResponse(detail="Logged out")


@router.post("/logout-all", response_model=MessageResponse)
async def logout_all(
  current_user: Annotated[User, Depends(get_current_user)],
  response: Response,
) -> MessageResponse:
  if current_user.id is not None:
    await revoke_all_user_tokens(current_user.id)
  _clear_refresh_cookie(response)
  return MessageResponse(detail="All sessions revoked")


@router.get("/me", response_model=UserResponse)
async def me(current_user: Annotated[User, Depends(get_current_user)]) -> UserResponse:
  return UserResponse.model_validate(current_user)
