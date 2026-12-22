import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings

password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
  return password_hasher.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
  return password_hasher.verify(plain_password, password_hash)


def create_access_token(
  subject: str, *, extra_claims: dict[str, Any] | None = None
) -> tuple[str, int]:
  settings = get_settings()
  now = datetime.now(UTC)
  expires_delta = timedelta(minutes=settings.access_token_expire_minutes)
  expires_at = now + expires_delta

  payload: dict[str, Any] = {
    "sub": subject,
    "type": "access",
    "iat": int(now.timestamp()),
    "exp": int(expires_at.timestamp()),
  }
  if extra_claims:
    payload.update(extra_claims)

  token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
  return token, int(expires_delta.total_seconds())


def decode_access_token(token: str) -> dict[str, Any]:
  settings = get_settings()
  payload = jwt.decode(
    token,
    settings.jwt_secret_key,
    algorithms=[settings.jwt_algorithm],
    options={"require": ["sub", "exp", "iat"]},
  )
  if payload.get("type") != "access":
    raise jwt.InvalidTokenError("Invalid token type")
  return payload


def generate_refresh_token() -> str:
  return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
  return hashlib.sha256(token.encode("utf-8")).hexdigest()
