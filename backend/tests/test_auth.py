import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from beanie import PydanticObjectId
from httpx import ASGITransport, AsyncClient

from app.core.security import (
  create_access_token,
  decode_access_token,
  hash_password,
  hash_refresh_token,
)
from app.db import indexes as db_indexes
from app.main import app
from app.models.user import User
from app.services import auth_service


@dataclass
class _FakeQuery:
  docs: list[dict[str, Any]]

  async def update(self, patch: dict[str, Any]) -> None:
    set_fields = patch.get("$set", {})
    for doc in self.docs:
      doc.update(set_fields)


class _FakeUser:
  store: dict[PydanticObjectId, dict[str, Any]] = {}

  def __init__(self, **kwargs: Any) -> None:
    data = dict(kwargs)
    if "id" in data and "_id" not in data:
      data["_id"] = data.pop("id")
    if "_id" not in data:
      data["_id"] = PydanticObjectId()
    self.__dict__.update(data)

  @property
  def id(self) -> PydanticObjectId:
    return self.__dict__["_id"]

  async def insert(self) -> "_FakeUser":
    _FakeUser.store[self.id] = dict(self.__dict__)
    return self

  async def save(self) -> "_FakeUser":
    _FakeUser.store[self.id] = dict(self.__dict__)
    return self

  @classmethod
  async def find_one(cls, filter_doc: dict[str, Any]) -> "_FakeUser | None":
    email = filter_doc.get("email")
    for doc in cls.store.values():
      if doc.get("email") == email:
        return cls(**doc)
    return None

  @classmethod
  async def get(cls, doc_id: PydanticObjectId) -> "_FakeUser | None":
    doc = cls.store.get(doc_id)
    if doc is None:
      return None
    return cls(**doc)


class _FakeRefreshToken:
  store: dict[PydanticObjectId, dict[str, Any]] = {}

  def __init__(self, **kwargs: Any) -> None:
    data: dict[str, Any] = {
      "revoked_at": None,
      "replaced_by_hash": None,
      "user_agent": None,
      "ip_address": None,
    }
    data.update(kwargs)
    if "id" in data and "_id" not in data:
      data["_id"] = data.pop("id")
    if "_id" not in data:
      data["_id"] = PydanticObjectId()
    object.__setattr__(self, "_data", data)

  def __getattr__(self, name: str) -> Any:
    data = object.__getattribute__(self, "_data")
    if name in data:
      return data[name]
    raise AttributeError(name)

  def __setattr__(self, name: str, value: Any) -> None:
    data = object.__getattribute__(self, "_data")
    data[name] = value

  @property
  def id(self) -> PydanticObjectId:
    return self._data["_id"]

  async def insert(self) -> "_FakeRefreshToken":
    _FakeRefreshToken.store[self.id] = dict(self._data)
    return self

  async def save(self) -> "_FakeRefreshToken":
    _FakeRefreshToken.store[self.id] = dict(self._data)
    return self

  @classmethod
  async def find_one(cls, filter_doc: dict[str, Any]) -> "_FakeRefreshToken | None":
    token_hash = filter_doc.get("token_hash")
    for doc in cls.store.values():
      if doc.get("token_hash") == token_hash:
        return cls(**doc)
    return None

  @classmethod
  def find(cls, filter_doc: dict[str, Any]) -> _FakeQuery:
    matched: list[dict[str, Any]] = []
    for doc in cls.store.values():
      ok = True
      for key, expected in filter_doc.items():
        if doc.get(key) != expected:
          ok = False
          break
      if ok:
        matched.append(doc)
    return _FakeQuery(matched)


async def _fake_get_user_from_access_token(token: str) -> User:
  payload = decode_access_token(token)
  user_id = PydanticObjectId(payload["sub"])
  user = await _FakeUser.get(user_id)
  if user is None or not user.is_active:
    raise auth_service.AuthError("User account is unavailable", status_code=401)
  return user  # type: ignore[return-value]


@asynccontextmanager
async def _open_client() -> AsyncGenerator[AsyncClient, None]:
  _FakeUser.store = {}
  _FakeRefreshToken.store = {}
  mp = pytest.MonkeyPatch()
  mp.setattr(auth_service, "User", _FakeUser)
  mp.setattr(auth_service, "RefreshToken", _FakeRefreshToken)
  mp.setattr("app.api.deps.get_user_from_access_token", _fake_get_user_from_access_token)

  async def _noop_ensure_indexes(_database: Any) -> None:
    return None

  mp.setattr(db_indexes, "ensure_indexes", _noop_ensure_indexes)
  try:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
      yield client
  finally:
    mp.undo()


@pytest.mark.anyio
async def test_register_login_me_and_duplicate() -> None:
  async with _open_client() as auth_client:
    payload = {
      "email": "Student@Example.com",
      "password": "StrongPassword123!",
      "full_name": "Ada Lovelace",
    }
    resp = await auth_client.post("/api/v1/auth/register", json=payload)
    assert resp.status_code == 201
    data = resp.json()
    assert data["user"]["email"] == "student@example.com"
    assert data["tokens"]["token_type"] == "bearer"
    assert "refresh_token" in auth_client.cookies

    # Duplicate email -> 409
    dup = await auth_client.post("/api/v1/auth/register", json=payload)
    assert dup.status_code == 409

    # /me without token -> 401
    unauth = await auth_client.get("/api/v1/auth/me")
    assert unauth.status_code == 401

    # /me with access token -> 200
    access_token = data["tokens"]["access_token"]
    me = await auth_client.get(
      "/api/v1/auth/me",
      headers={"Authorization": f"Bearer {access_token}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == "student@example.com"

    # Login -> 200
    login = await auth_client.post(
      "/api/v1/auth/login",
      json={"email": "student@example.com", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    assert login.json()["tokens"]["access_token"]


@pytest.mark.anyio
async def test_refresh_rotation_and_reuse_detection() -> None:
  async with _open_client() as auth_client:
    reg = await auth_client.post(
      "/api/v1/auth/register",
      json={"email": "rotate@example.com", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    first_refresh = auth_client.cookies.get("refresh_token")
    assert first_refresh

    # Rotate refresh token
    ref1 = await auth_client.post("/api/v1/auth/refresh")
    assert ref1.status_code == 200
    second_refresh = auth_client.cookies.get("refresh_token")
    assert second_refresh and second_refresh != first_refresh

    # Replay first (already-rotated) refresh token -> 401 and revokes family
    auth_client.cookies.set("refresh_token", first_refresh, path="/api/v1/auth")
    replay = await auth_client.post("/api/v1/auth/refresh")
    assert replay.status_code == 401

    # Second refresh token must now also be revoked because family was revoked
    auth_client.cookies.set("refresh_token", second_refresh, path="/api/v1/auth")
    after_reuse = await auth_client.post("/api/v1/auth/refresh")
    assert after_reuse.status_code == 401


@pytest.mark.anyio
async def test_logout_and_logout_all() -> None:
  async with _open_client() as auth_client:
    reg = await auth_client.post(
      "/api/v1/auth/register",
      json={"email": "logout@example.com", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201

    logout = await auth_client.post("/api/v1/auth/logout")
    assert logout.status_code == 200

    ref_after_logout = await auth_client.post("/api/v1/auth/refresh")
    assert ref_after_logout.status_code == 401

    # Login again and test logout-all
    login = await auth_client.post(
      "/api/v1/auth/login",
      json={"email": "logout@example.com", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    new_access = login.json()["tokens"]["access_token"]
    saved_refresh = auth_client.cookies.get("refresh_token")
    assert saved_refresh

    logout_all = await auth_client.post(
      "/api/v1/auth/logout-all",
      headers={"Authorization": f"Bearer {new_access}"},
    )
    assert logout_all.status_code == 200

    auth_client.cookies.set("refresh_token", saved_refresh, path="/api/v1/auth")
    ref_after_all = await auth_client.post("/api/v1/auth/refresh")
    assert ref_after_all.status_code == 401

    # Ensure helpers remain importable for coverage
    assert hash_refresh_token("x")
    assert hash_password("secret")
    token, _ = create_access_token(str(uuid.uuid4()))
    assert token
    _ = datetime.now(UTC) + timedelta(minutes=1)
