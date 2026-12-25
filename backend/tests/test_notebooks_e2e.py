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
def test_notebook_crud_and_owner_isolation(live_server: str) -> None:
  with Client(base_url=live_server, timeout=10.0) as client:
    owner_token = _register(client, "notebook-owner")
    other_token = _register(client, "notebook-other")
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    other_headers = {"Authorization": f"Bearer {other_token}"}

    created = client.post(
      "/api/v1/notebooks",
      headers=owner_headers,
      json={"title": "  Biology  ", "description": "Cell biology notes"},
    )
    assert created.status_code == 201
    notebook = created.json()
    notebook_id = notebook["id"]
    assert notebook["title"] == "Biology"
    assert notebook["description"] == "Cell biology notes"
    assert notebook["created_at"]
    assert notebook["updated_at"]
    assert "owner_id" not in notebook

    # A notebook is invisible to other accounts.
    assert client.get(f"/api/v1/notebooks/{notebook_id}", headers=other_headers).status_code == 404
    assert (
      client.patch(
        f"/api/v1/notebooks/{notebook_id}",
        headers=other_headers,
        json={"title": "Hijacked"},
      ).status_code
      == 404
    )
    assert (
      client.delete(f"/api/v1/notebooks/{notebook_id}", headers=other_headers).status_code == 404
    )

    fetched = client.get(f"/api/v1/notebooks/{notebook_id}", headers=owner_headers)
    assert fetched.status_code == 200
    assert fetched.json()["title"] == "Biology"

    updated = client.patch(
      f"/api/v1/notebooks/{notebook_id}",
      headers=owner_headers,
      json={"title": "Cell Biology", "description": None},
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "Cell Biology"
    assert updated.json()["description"] is None
    assert updated.json()["updated_at"] >= notebook["updated_at"]

    # List results are scoped, ordered, and paginated.
    for title in ("Chemistry", "Physics"):
      response = client.post("/api/v1/notebooks", headers=owner_headers, json={"title": title})
      assert response.status_code == 201

    page = client.get("/api/v1/notebooks?limit=2&offset=1", headers=owner_headers)
    assert page.status_code == 200
    page_body = page.json()
    assert page_body["total"] == 3
    assert page_body["limit"] == 2
    assert page_body["offset"] == 1
    assert len(page_body["items"]) == 2

    other_list = client.get("/api/v1/notebooks", headers=other_headers)
    assert other_list.status_code == 200
    assert other_list.json()["total"] == 0

    assert (
      client.delete(f"/api/v1/notebooks/{notebook_id}", headers=owner_headers).status_code == 204
    )
    assert client.get(f"/api/v1/notebooks/{notebook_id}", headers=owner_headers).status_code == 404


@pytest.mark.e2e
def test_notebook_validation_and_authentication(live_server: str) -> None:
  with Client(base_url=live_server, timeout=10.0) as client:
    assert client.get("/api/v1/notebooks").status_code == 401
    token = _register(client, "notebook-validation")
    headers = {"Authorization": f"Bearer {token}"}

    assert (
      client.post("/api/v1/notebooks", headers=headers, json={"title": "   "}).status_code == 422
    )
    assert client.post("/api/v1/notebooks", headers=headers, json={"title": ""}).status_code == 422
    assert client.get("/api/v1/notebooks?limit=101", headers=headers).status_code == 422
    assert (
      client.patch(
        "/api/v1/notebooks/000000000000000000000000", headers=headers, json={"title": None}
      ).status_code
      == 422
    )
    assert (
      client.patch(
        "/api/v1/notebooks/000000000000000000000000", headers=headers, json={}
      ).status_code
      == 400
    )
    assert (
      client.patch("/api/v1/notebooks/invalid-id", headers=headers, json={"title": "X"}).status_code
      == 422
    )
