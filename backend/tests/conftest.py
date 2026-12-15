import os
import tempfile

# Must be set before the app is imported.
_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["LLM_PROVIDER"] = "fake"
os.environ["SEED_SYNC_ATTEMPTS"] = "1"
os.environ.setdefault("SAMPLEDB_HOST", "localhost")
os.environ.setdefault("SAMPLEDB_PORT", "5432")

import psycopg  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


def _sampledb_up() -> bool:
    try:
        psycopg.connect(host=os.environ["SAMPLEDB_HOST"], port=os.environ["SAMPLEDB_PORT"], dbname="sampledb",
                        user="analyst", password="analyst", connect_timeout=3).close()
        return True
    except Exception:  # noqa: BLE001
        return False


needs_sampledb = pytest.mark.skipif(not _sampledb_up(), reason="sample database not reachable")


@pytest.fixture(scope="session")
def client():
    from app.main import app

    with TestClient(app) as c:
        yield c


def login(client, email):
    r = client.post("/api/v1/auth/dev-login", json={"email": email})
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="session")
def admin(client):
    return login(client, "admin@querywise.local")


@pytest.fixture(scope="session")
def analyst(client):
    return login(client, "analyst@querywise.local")


@pytest.fixture(scope="session")
def viewer(client):
    return login(client, "viewer@querywise.local")
