import os
import sys
import tempfile
from pathlib import Path

os.environ["STORAGE_DIR"] = tempfile.mkdtemp(prefix="dpr-shield-test-")
os.environ["LLM_API_KEY"] = ""
os.environ["DEMO_USERS"] = "true"
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import pytest  # noqa: E402

SAMPLES = ROOT / "samples"


@pytest.fixture(scope="session")
def analysed():
    from app.analysis import engine
    from app.analysis.extract import extract
    return {p.name[0]: engine.analyse(extract(p)) for p in sorted(SAMPLES.glob("*.pdf"))}


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from app.main import app
    with TestClient(app) as c:
        yield c


def _head(client, email, password):
    return {"Authorization": "Bearer " + client.post("/api/login", json={"email": email, "password": password}).json()["token"]}


@pytest.fixture(scope="session")
def reviewer(client):
    return _head(client, "reviewer@demo.local", "review123")


@pytest.fixture(scope="session")
def viewer(client):
    return _head(client, "viewer@demo.local", "view123")
