import time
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


@pytest.mark.e2e
def test_source_ingestion_and_notebook_retrieval(live_server: str) -> None:
  with Client(base_url=live_server, timeout=120.0) as client:
    owner_token = _register(client, "rag-owner")
    other_token = _register(client, "rag-other")
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    other_headers = {"Authorization": f"Bearer {other_token}"}

    notebook = client.post(
      "/api/v1/notebooks", headers=owner_headers, json={"title": "RAG integration"}
    )
    assert notebook.status_code == 201, notebook.text
    notebook_id = notebook.json()["id"]
    sources_url = f"/api/v1/notebooks/{notebook_id}/sources"

    source_text = (
      "Photosynthesis is the process by which green plants convert light energy "
      "into chemical energy. Chlorophyll captures sunlight. Plants use carbon "
      "dioxide and water to produce glucose and oxygen.\n\n"
      "Cellular respiration releases energy from glucose. Mitochondria are "
      "important organelles in this process.\n\n"
      "The water cycle describes evaporation, condensation, and precipitation."
    )
    uploaded = client.post(
      sources_url,
      headers=owner_headers,
      files={"file": ("biology.txt", source_text.encode(), "text/plain")},
    )
    assert uploaded.status_code == 201, uploaded.text
    source_id = uploaded.json()["id"]

    deadline = time.monotonic() + 30
    source = client.get(f"{sources_url}/{source_id}", headers=owner_headers)
    while source.status_code == 200 and source.json()["indexing_status"] in {
      "pending",
      "processing",
    }:
      if time.monotonic() >= deadline:
        break
      time.sleep(0.25)
      source = client.get(f"{sources_url}/{source_id}", headers=owner_headers)
    assert source.status_code == 200, source.text
    assert source.json()["indexing_status"] == "indexed", source.json()
    assert source.json()["chunk_count"] >= 1
    assert source.json()["embedding_model"] == "gemini-embedding-2"
    assert source.json()["embedding_dimensions"] == 768

    search_url = f"/api/v1/notebooks/{notebook_id}/search"
    search = client.post(
      search_url,
      headers=owner_headers,
      json={
        "query": "Comment les plantes transforment-elles la lumi?re du soleil en nourriture ?",
        "limit": 5,
      },
    )
    assert search.status_code == 200, search.text
    results = search.json()["results"]
    assert results
    assert results[0]["source_id"] == source_id
    assert "Photosynthesis" in results[0]["text"]
    assert results[0]["score"] > 0

    assert (
      client.post(search_url, headers=other_headers, json={"query": "photosynthesis"}).status_code
      == 404
    )
    assert client.delete(sources_url + "/" + source_id, headers=owner_headers).status_code == 204
    assert (
      client.post(search_url, headers=owner_headers, json={"query": "photosynthesis"}).json()[
        "results"
      ]
      == []
    )
    assert (
      client.delete(f"/api/v1/notebooks/{notebook_id}", headers=owner_headers).status_code == 204
    )
