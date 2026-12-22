import uuid

import pytest
from httpx import Client


def _extract_refresh_cookie(client: Client, base_url: str) -> str | None:
  jar = client.cookies.jar
  for cookie in jar:
    if cookie.name == "refresh_token":
      return cookie.value
  return client.cookies.get("refresh_token", domain="127.0.0.1", path="/api/v1/auth") or (
    Client(base_url=base_url).cookies.get("refresh_token")
  )


@pytest.mark.e2e
def test_live_register_login_me_and_duplicate(live_server: str) -> None:
  email = f"e2e-{uuid.uuid4().hex[:10]}@example.com"
  password = "StrongPassword123!"

  with Client(base_url=live_server, timeout=10.0) as client:
    reg = client.post(
      "/api/v1/auth/register",
      json={"email": email, "password": password, "full_name": "E2E Student"},
    )
    assert reg.status_code == 201
    body = reg.json()
    assert body["user"]["email"] == email
    access_token = body["tokens"]["access_token"]
    assert access_token

    # Duplicate email -> 409
    dup = client.post(
      "/api/v1/auth/register",
      json={"email": email, "password": password, "full_name": "E2E Student"},
    )
    assert dup.status_code == 409

    # /me without token -> 401
    assert client.get("/api/v1/auth/me").status_code == 401

    # /me with access token -> 200
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_token}"})
    assert me.status_code == 200
    assert me.json()["email"] == email

    # Login -> 200
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    assert login.json()["tokens"]["access_token"]


@pytest.mark.e2e
def test_live_refresh_rotation_and_reuse_detection(live_server: str) -> None:
  email = f"rotate-{uuid.uuid4().hex[:10]}@example.com"
  password = "StrongPassword123!"

  with Client(base_url=live_server, timeout=10.0) as client:
    reg = client.post(
      "/api/v1/auth/register",
      json={"email": email, "password": password},
    )
    assert reg.status_code == 201
    first_refresh = _extract_refresh_cookie(client, live_server)
    assert first_refresh

    # Rotate refresh token
    ref1 = client.post("/api/v1/auth/refresh")
    assert ref1.status_code == 200
    second_refresh = _extract_refresh_cookie(client, live_server)
    assert second_refresh and second_refresh != first_refresh

    # Replay first (already-rotated) refresh token -> 401 and revokes family
    client.cookies.set("refresh_token", first_refresh, domain="127.0.0.1", path="/api/v1/auth")
    replay = client.post("/api/v1/auth/refresh")
    assert replay.status_code == 401

    # Second refresh token must now also be revoked because family was revoked
    client.cookies.set("refresh_token", second_refresh, domain="127.0.0.1", path="/api/v1/auth")
    after_reuse = client.post("/api/v1/auth/refresh")
    assert after_reuse.status_code == 401


@pytest.mark.e2e
def test_live_logout_and_logout_all(live_server: str) -> None:
  email = f"logout-{uuid.uuid4().hex[:10]}@example.com"
  password = "StrongPassword123!"

  with Client(base_url=live_server, timeout=10.0) as client:
    reg = client.post(
      "/api/v1/auth/register",
      json={"email": email, "password": password},
    )
    assert reg.status_code == 201

    logout = client.post("/api/v1/auth/logout")
    assert logout.status_code == 200
    assert client.post("/api/v1/auth/refresh").status_code == 401

    # Login again and test logout-all
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    access_token = login.json()["tokens"]["access_token"]
    saved_refresh = _extract_refresh_cookie(client, live_server)
    assert saved_refresh

    logout_all = client.post(
      "/api/v1/auth/logout-all",
      headers={"Authorization": f"Bearer {access_token}"},
    )
    assert logout_all.status_code == 200

    client.cookies.set("refresh_token", saved_refresh, domain="127.0.0.1", path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401
