import pytest
from fastapi.testclient import TestClient

from veritas.api import routes
from veritas.app import app
from veritas.database import AuditRepository
from veritas.service import AuditService


@pytest.fixture()
def client(tmp_path, monkeypatch):
    repo = AuditRepository(tmp_path / "test.db")
    routes.service = AuditService(repository=repo)
    with TestClient(app) as test_client:
        yield test_client
