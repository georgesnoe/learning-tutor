import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from httpx import Client


@pytest.fixture(scope="session")
def live_server() -> Iterator[str]:
  """Start the real FastAPI app against an isolated E2E MongoDB database."""
  project_root = Path(__file__).resolve().parents[2]

  with socket.socket() as server_socket:
    server_socket.bind(("127.0.0.1", 0))
    port = server_socket.getsockname()[1]

  base_url = f"http://127.0.0.1:{port}"
  environment = os.environ.copy()
  environment["MONGODB_DATABASE"] = "learning_tutor_e2e_test"
  environment["APP_ENV"] = "test"
  environment["EMBEDDING_MODEL"] = "gemini-embedding-2"
  environment["EMBEDDING_DIMENSIONS"] = "768"

  process = subprocess.Popen(
    [
      sys.executable,
      "-m",
      "uvicorn",
      "app.main:app",
      "--host",
      "127.0.0.1",
      "--port",
      str(port),
      "--app-dir",
      str(project_root / "backend" / "src"),
    ],
    cwd=project_root,
    env=environment,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.STDOUT,
  )

  try:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
      if process.poll() is not None:
        pytest.fail(
          "The E2E server exited during startup. Check that MongoDB is running "
          "and that the root .env contains a valid MONGODB_URI."
        )

      try:
        with Client(base_url=base_url, timeout=1.0) as client:
          response = client.get("/api/v1/health/database")
        if response.status_code == 200:
          break
      except Exception:
        time.sleep(0.2)
    else:
      pytest.fail(
        "The E2E server did not become ready within 20 seconds. "
        "Check MongoDB availability and the backend startup configuration."
      )

    yield base_url
  finally:
    process.terminate()
    try:
      process.wait(timeout=5)
    except subprocess.TimeoutExpired:
      process.kill()
      process.wait(timeout=5)
