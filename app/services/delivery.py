"""Delivery logic: build the signed request, send it, record what happened."""

import json
import time

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Delivery, DeliveryAttempt, DeliveryStatus, Event, utcnow
from app.security import sign_payload


def build_body(event: Event) -> bytes:
    """The exact bytes we send AND sign. Must be the same bytes in both places."""
    data = {
        "id": event.id,
        "type": event.event_type,
        "created_at": event.created_at.isoformat(),
        "data": event.payload,
    }
    return json.dumps(data, separators=(",", ":"), sort_keys=True).encode()


def http_post(url: str, body: bytes, headers: dict[str, str]) -> httpx.Response:
    """The only function that touches the network (tests replace this one)."""
    return httpx.post(
        url,
        content=body,
        headers=headers,
        timeout=settings.delivery_timeout_seconds,
        follow_redirects=False,
    )


def create_delivery(db: Session, event: Event) -> Delivery:
    delivery = Delivery(event_id=event.id, status=DeliveryStatus.PENDING.value)
    db.add(delivery)
    db.commit()
    db.refresh(delivery)
    return delivery


def attempt_delivery(db: Session, delivery: Delivery) -> Delivery:
    """Make ONE delivery attempt and save the result.

    A 2xx response counts as success. Anything else (other status codes,
    timeouts, connection errors) counts as failed.
    """
    event = delivery.event
    webhook = event.webhook

    body = build_body(event)
    timestamp = str(int(time.time()))
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "HookFlow/1.0",
        "X-HookFlow-Event": event.event_type,
        "X-HookFlow-Delivery": str(delivery.id),
        "X-HookFlow-Timestamp": timestamp,
        "X-HookFlow-Signature": sign_payload(webhook.secret, timestamp, body),
    }

    status_code: int | None = None
    response_body: str | None = None
    error: str | None = None
    success = False

    started = time.perf_counter()
    try:
        response = http_post(webhook.url, body, headers)
        status_code = response.status_code
        response_body = response.text[: settings.response_body_max_chars]
        success = 200 <= status_code < 300
        if not success:
            error = f"Receiver responded with HTTP {status_code}"
    except httpx.HTTPError as exc:  # timeouts, connection refused, DNS errors, ...
        error = f"{type(exc).__name__}: {exc}"
    duration_ms = int((time.perf_counter() - started) * 1000)

    attempt_number = delivery.attempt_count + 1
    db.add(
        DeliveryAttempt(
            delivery_id=delivery.id,
            attempt_number=attempt_number,
            success=success,
            status_code=status_code,
            response_body=response_body,
            error=error,
            duration_ms=duration_ms,
        )
    )
    delivery.attempt_count = attempt_number
    delivery.status = (DeliveryStatus.SUCCESS if success else DeliveryStatus.FAILED).value
    delivery.last_status_code = status_code
    delivery.last_error = error
    delivery.last_attempt_at = utcnow()
    db.commit()
    db.refresh(delivery)
    return delivery
