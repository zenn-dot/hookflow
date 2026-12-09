from tests.conftest import create_webhook


def test_create_webhook_generates_secret_and_shows_it_once(client):
    response = client.post("/webhooks", json={"name": "A", "url": "https://example.com/hook"})
    assert response.status_code == 201
    body = response.json()
    assert body["secret"].startswith("whsec_")
    assert body["is_active"] is True

    # The secret must never come back on later reads.
    fetched = client.get(f"/webhooks/{body['id']}").json()
    assert "secret" not in fetched


def test_create_webhook_with_own_secret_does_not_echo_it(client):
    body = create_webhook(client, secret="my-own-secret-123456")
    assert body["secret"] is None


def test_list_webhooks_never_exposes_secret(client):
    create_webhook(client, name="one")
    create_webhook(client, name="two")
    response = client.get("/webhooks")
    assert response.status_code == 200
    items = response.json()
    assert [w["name"] for w in items] == ["one", "two"]
    assert all("secret" not in w for w in items)


def test_get_webhook_not_found(client):
    assert client.get("/webhooks/999").status_code == 404


def test_create_webhook_validates_input(client):
    assert client.post("/webhooks", json={"name": "x", "url": "not-a-url"}).status_code == 422
    assert client.post("/webhooks", json={"name": "", "url": "https://a.com"}).status_code == 422
    too_short = {"name": "x", "url": "https://a.com", "secret": "short"}
    assert client.post("/webhooks", json=too_short).status_code == 422


def test_update_webhook(client):
    webhook = create_webhook(client)
    response = client.patch(
        f"/webhooks/{webhook['id']}",
        json={"name": "Renamed", "url": "https://example.org/new", "is_active": False},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Renamed"
    assert body["url"].startswith("https://example.org/new")
    assert body["is_active"] is False
    assert "secret" not in body


def test_update_webhook_not_found(client):
    assert client.patch("/webhooks/999", json={"name": "x"}).status_code == 404


def test_delete_webhook(client):
    webhook = create_webhook(client)
    assert client.delete(f"/webhooks/{webhook['id']}").status_code == 204
    assert client.get(f"/webhooks/{webhook['id']}").status_code == 404
    assert client.delete(f"/webhooks/{webhook['id']}").status_code == 404
