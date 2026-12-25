import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from beanie import PydanticObjectId

from app.core.config import get_settings
from app.core.security import (
  create_access_token,
  decode_access_token,
  generate_refresh_token,
  hash_password,
  hash_refresh_token,
  verify_password,
)
from app.models.refresh_token import RefreshToken
from app.models.user import User


class AuthError(Exception):
  def __init__(self, detail: str, status_code: int = 401) -> None:
    super().__init__(detail)
    self.detail = detail
    self.status_code = status_code


@dataclass(slots=True)
class TokenPair:
  access_token: str
  expires_in: int
  refresh_token: str
  refresh_expires_at: datetime


def normalize_email(email: str) -> str:
  return email.strip().lower()


async def _issue_token_pair(
  user: User,
  *,
  family_id: str | None = None,
  user_agent: str | None = None,
  ip_address: str | None = None,
) -> TokenPair:
  settings = get_settings()
  now = datetime.now(UTC)
  refresh_expires_at = now + timedelta(days=settings.refresh_token_expire_days)

  access_token, expires_in = create_access_token(
    str(user.id),
    extra_claims={"role": user.role},
  )
  raw_refresh_token = generate_refresh_token()
  token_hash = hash_refresh_token(raw_refresh_token)

  if user.id is not None:
    record = RefreshToken(
      user_id=user.id,
      family_id=family_id or uuid.uuid4().hex,
      token_hash=token_hash,
      expires_at=refresh_expires_at,
      created_at=now,
      user_agent=user_agent,
      ip_address=ip_address,
    )
    await record.insert()

  return TokenPair(
    access_token=access_token,
    expires_in=expires_in,
    refresh_token=raw_refresh_token,
    refresh_expires_at=refresh_expires_at,
  )


async def register_user(
  *,
  email: str,
  password: str,
  full_name: str | None = None,
  user_agent: str | None = None,
  ip_address: str | None = None,
) -> tuple[User, TokenPair]:
  normalized_email = normalize_email(email)
  existing = await User.find_one({"email": normalized_email})
  if existing is not None:
    raise AuthError("An account with this email already exists", status_code=409)

  now = datetime.now(UTC)
  user = User(
    email=normalized_email,
    password_hash=hash_password(password),
    full_name=full_name.strip() if full_name else None,
    role="student",
    is_active=True,
    created_at=now,
    updated_at=now,
  )
  await user.insert()

  tokens = await _issue_token_pair(
    user,
    user_agent=user_agent,
    ip_address=ip_address,
  )
  return user, tokens


async def authenticate_user(
  *,
  email: str,
  password: str,
  user_agent: str | None = None,
  ip_address: str | None = None,
) -> tuple[User, TokenPair]:
  normalized_email = normalize_email(email)
  user = await User.find_one({"email": normalized_email})
  if user is None or not verify_password(password, user.password_hash):
    raise AuthError("Invalid email or password", status_code=401)

  if not user.is_active:
    raise AuthError("User account is inactive", status_code=403)

  tokens = await _issue_token_pair(
    user,
    user_agent=user_agent,
    ip_address=ip_address,
  )
  return user, tokens


async def rotate_refresh_token(
  raw_refresh_token: str | None,
  *,
  user_agent: str | None = None,
  ip_address: str | None = None,
) -> tuple[User, TokenPair]:
  if not raw_refresh_token:
    raise AuthError("Refresh token is missing", status_code=401)

  token_hash = hash_refresh_token(raw_refresh_token)
  record = await RefreshToken.find_one({"token_hash": token_hash})
  if record is None:
    raise AuthError("Invalid refresh token", status_code=401)

  now = datetime.now(UTC)
  expires_at = record.expires_at
  if expires_at.tzinfo is None:
    expires_at = expires_at.replace(tzinfo=UTC)

  if record.revoked_at is not None:
    # Reuse of an already-rotated or revoked refresh token: revoke the whole family.
    await RefreshToken.find({"family_id": record.family_id}).update({"$set": {"revoked_at": now}})  # pyright: ignore[reportGeneralTypeIssues]
    raise AuthError("Refresh token reuse detected; session family revoked", status_code=401)

  if expires_at <= now:
    record.revoked_at = now
    await record.save()
    raise AuthError("Refresh token has expired", status_code=401)

  user = await User.get(record.user_id)
  if user is None or not user.is_active:
    raise AuthError("User account is unavailable", status_code=401)

  next_tokens = await _issue_token_pair(
    user,
    family_id=record.family_id,
    user_agent=user_agent,
    ip_address=ip_address,
  )
  record.revoked_at = now
  record.replaced_by_hash = hash_refresh_token(next_tokens.refresh_token)
  await record.save()

  return user, next_tokens


async def revoke_refresh_token(raw_refresh_token: str | None) -> None:
  if not raw_refresh_token:
    return

  token_hash = hash_refresh_token(raw_refresh_token)
  record = await RefreshToken.find_one({"token_hash": token_hash})
  if record is None:
    return

  now = datetime.now(UTC)
  if record.revoked_at is None:
    record.revoked_at = now
    await record.save()


async def revoke_all_user_tokens(user_id: PydanticObjectId) -> None:
  now = datetime.now(UTC)
  await RefreshToken.find({"user_id": user_id, "revoked_at": None}).update(  # pyright: ignore[reportGeneralTypeIssues]
    {"$set": {"revoked_at": now}}
  )


async def get_user_from_access_token(token: str) -> User:
  try:
    payload = decode_access_token(token)
    user_id = PydanticObjectId(payload["sub"])
  except (jwt.InvalidTokenError, KeyError, ValueError) as exc:
    raise AuthError("Invalid or expired access token", status_code=401) from exc

  user = await User.get(user_id)
  if user is None or not user.is_active:
    raise AuthError("User account is unavailable", status_code=401)
  return user
