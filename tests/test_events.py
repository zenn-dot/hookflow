import json

import httpx

from app.security import verify_signature
from tests.conftest import TEST_SECRET, create_event, create_webhook


def test_event_is_delivered_with_valid_signature(client, receiver):
    webhook = create_webhook(client, url="https://example.com/hook")

    response = create_event(client, webhook["id"])

    assert response.status_code == 201
    delivery = response.json()["delivery"]
    assert delivery["status"] == "success"
    assert delivery["attempt_count"] == 1
    assert delivery["last_status_code"] == 200

    # Inspect what was actually "sent" over the (fake) network.
    assert len(receiver.calls) == 1
    call = receiver.calls[0]
    assert call["url"].startswith("https://example.com/hook")
    assert json.loads(call["body"])["data"] == {"order_id": 42}
    assert call["headers"]["X-HookFlow-Event"] == "order.created"
    assert verify_signature(
        TEST_SECRET,
        call["headers"]["X-HookFlow-Timestamp"],
        call["body"],
        call["headers"]["X-HookFlow-Signature"],
    )


def test_non_2xx_response_marks_delivery_failed(client, receiver):
    receiver.reply_with(httpx.Response(500, text="server exploded"))
    webhook = create_webhook(client)

    response = create_event(client, webhook["id"])

    assert response.status_code == 201  # the event itself was created
    delivery = response.json()["delivery"]
    assert delivery["status"] == "failed"
    assert delivery["last_status_code"] == 500
    assert "500" in delivery["last_error"]


def test_network_error_marks_delivery_failed(client, receiver):
    receiver.reply_with(httpx.ConnectError("connection refused"))
    webhook = create_webhook(client)

    delivery = create_event(client, webhook["id"]).json()["delivery"]

    assert delivery["status"] == "failed"
    assert delivery["last_status_code"] is None
    assert "ConnectError" in delivery["last_error"]


def test_event_for_unknown_webhook_returns_404(client, receiver):
    assert create_event(client, 999).status_code == 404
    assert receiver.calls == []


def test_event_for_inactive_webhook_returns_409(client, receiver):
    webhook = create_webhook(client, is_active=False)
    assert create_event(client, webhook["id"]).status_code == 409
    assert receiver.calls == []


def test_event_validation(client, receiver):
    webhook = create_webhook(client)
    bad_payload = {"webhook_id": webhook["id"], "event_type": "x", "payload": "not-an-object"}
    assert client.post("/events", json=bad_payload).status_code == 422
    missing_type = {"webhook_id": webhook["id"], "payload": {}}
    assert client.post("/events", json=missing_type).status_code == 422


def test_get_event_includes_delivery(client, receiver):
    webhook = create_webhook(client)
    event_id = create_event(client, webhook["id"]).json()["id"]

    response = client.get(f"/events/{event_id}")

    assert response.status_code == 200
    assert response.json()["delivery"]["status"] == "success"
    assert client.get("/events/999").status_code == 404


def test_deleting_webhook_removes_its_events(client, receiver):
    webhook = create_webhook(client)
    event_id = create_event(client, webhook["id"]).json()["id"]

    client.delete(f"/webhooks/{webhook['id']}")

    assert client.get(f"/events/{event_id}").status_code == 404
