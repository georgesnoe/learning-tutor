import uuid

import pytest
from httpx import Client


def _register(client: Client, email_prefix: str) -> str:
  email = f"{email_prefix}-{uuid.uuid4().hex[:10]}@example.com"
  response = client.post(
    "/api/v1/auth/register",
    json={"email": email, "password": "StrongPassword123!"},
  )
  assert response.status_code == 201
  return response.json()["tokens"]["access_token"]


@pytest.mark.e2e
def test_source_listing_authorization_and_validation(live_server: str) -> None:
  with Client(base_url=live_server, timeout=10.0) as client:
    owner_token = _register(client, "source-owner")
    other_token = _register(client, "source-other")
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    other_headers = {"Authorization": f"Bearer {other_token}"}

    notebook_response = client.post(
      "/api/v1/notebooks", headers=owner_headers, json={"title": "Source tests"}
    )
    assert notebook_response.status_code == 201
    notebook_id = notebook_response.json()["id"]
    source_url = f"/api/v1/notebooks/{notebook_id}/sources"

    assert client.get(source_url).status_code == 401
    assert client.get(source_url, headers=owner_headers).json()["total"] == 0
    assert client.get(source_url, headers=other_headers).status_code == 404

    # Local/private hosts are rejected before the URL fetch is attempted.
    private_url = client.post(
      f"{source_url}/url", headers=owner_headers, json={"url": "http://127.0.0.1/"}
    )
    assert private_url.status_code == 422

    unsupported = client.post(
      source_url,
      headers=owner_headers,
      files={"file": ("payload.exe", b"not executable", "application/octet-stream")},
    )
    assert unsupported.status_code == 415
