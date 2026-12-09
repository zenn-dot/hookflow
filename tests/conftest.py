import os

# Must be set BEFORE any `app` module is imported, so tests never need PostgreSQL.
os.environ["DATABASE_URL"] = "sqlite://"

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.services import delivery as delivery_service  # noqa: E402


@pytest.fixture()
def client():
    """A test client backed by a fresh in-memory SQLite database."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


class FakeReceiver:
    """Stands in for the network. Records requests and replies with queued responses.

    Queue items can be an httpx.Response (returned) or an Exception (raised).
    The last queued item repeats forever.
    """

    def __init__(self):
        self.calls = []
        self.queue = [httpx.Response(200, text="ok")]

    def reply_with(self, *responses):
        self.queue = list(responses)

    def __call__(self, url, body, headers):
        self.calls.append({"url": url, "body": body, "headers": headers})
        item = self.queue.pop(0) if len(self.queue) > 1 else self.queue[0]
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture()
def receiver(monkeypatch):
    fake = FakeReceiver()
    monkeypatch.setattr(delivery_service, "http_post", fake)
    return fake


# ---- small helpers used by several test files ----
TEST_SECRET = "test-secret-1234567890"


def create_webhook(client, **overrides):
    payload = {
        "name": "My webhook",
        "url": "https://example.com/hook",
        "secret": TEST_SECRET,
        **overrides,
    }
    response = client.post("/webhooks", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def create_event(client, webhook_id, **overrides):
    payload = {
        "webhook_id": webhook_id,
        "event_type": "order.created",
        "payload": {"order_id": 42},
        **overrides,
    }
    return client.post("/events", json=payload)
