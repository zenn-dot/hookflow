import httpx

from app.config import settings
from tests.conftest import create_event, create_webhook


def make_failed_delivery(client, receiver):
    receiver.reply_with(httpx.Response(500, text="boom"))
    webhook = create_webhook(client)
    event = create_event(client, webhook["id"]).json()
    return webhook, event["delivery"]


def test_retry_failed_delivery_can_succeed(client, receiver):
    _, delivery = make_failed_delivery(client, receiver)
    receiver.reply_with(httpx.Response(200, text="ok now"))

    response = client.post(f"/deliveries/{delivery['id']}/retry")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "success"
    assert body["attempt_count"] == 2
    # History keeps BOTH attempts.
    assert [a["attempt_number"] for a in body["attempts"]] == [1, 2]
    assert [a["success"] for a in body["attempts"]] == [False, True]
    assert body["attempts"][0]["status_code"] == 500
    assert body["attempts"][0]["response_body"] == "boom"


def test_cannot_retry_successful_delivery(client, receiver):
    webhook = create_webhook(client)
    delivery = create_event(client, webhook["id"]).json()["delivery"]

    response = client.post(f"/deliveries/{delivery['id']}/retry")

    assert response.status_code == 409
    assert len(receiver.calls) == 1  # no extra request was made


def test_retry_is_limited_by_max_attempts(client, receiver, monkeypatch):
    monkeypatch.setattr(settings, "max_delivery_attempts", 2)
    _, delivery = make_failed_delivery(client, receiver)  # attempt 1

    assert client.post(f"/deliveries/{delivery['id']}/retry").status_code == 200  # attempt 2
    response = client.post(f"/deliveries/{delivery['id']}/retry")  # would be attempt 3

    assert response.status_code == 409
    assert "Maximum attempts" in response.json()["detail"]
    assert len(receiver.calls) == 2


def test_cannot_retry_when_webhook_inactive(client, receiver):
    webhook, delivery = make_failed_delivery(client, receiver)
    client.patch(f"/webhooks/{webhook['id']}", json={"is_active": False})

    assert client.post(f"/deliveries/{delivery['id']}/retry").status_code == 409


def test_retry_unknown_delivery_returns_404(client):
    assert client.post("/deliveries/999/retry").status_code == 404


def test_get_delivery_shows_attempt_log(client, receiver):
    _, delivery = make_failed_delivery(client, receiver)

    body = client.get(f"/deliveries/{delivery['id']}").json()

    attempt = body["attempts"][0]
    assert attempt["status_code"] == 500
    assert attempt["duration_ms"] >= 0
    assert attempt["created_at"]
    assert client.get("/deliveries/999").status_code == 404


def test_list_deliveries_with_filters(client, receiver):
    ok_webhook = create_webhook(client, name="ok")
    create_event(client, ok_webhook["id"])  # success
    receiver.reply_with(httpx.Response(503, text="down"))
    bad_webhook = create_webhook(client, name="bad")
    create_event(client, bad_webhook["id"])  # failed

    assert len(client.get("/deliveries").json()) == 2
    failed = client.get("/deliveries", params={"status": "failed"}).json()
    assert len(failed) == 1 and failed[0]["status"] == "failed"
    by_webhook = client.get("/deliveries", params={"webhook_id": ok_webhook["id"]}).json()
    assert len(by_webhook) == 1 and by_webhook[0]["status"] == "success"
    assert client.get("/deliveries", params={"status": "bogus"}).status_code == 422
