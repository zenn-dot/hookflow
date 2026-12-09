from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from app.models import DeliveryStatus


# ---------- Webhooks ----------
class WebhookCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    url: HttpUrl
    # Optional: if omitted, the server generates a strong secret.
    secret: str | None = Field(default=None, min_length=16, max_length=128)
    is_active: bool = True


class WebhookUpdate(BaseModel):
    """All fields optional (PATCH). The secret cannot be changed in this MVP."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    url: HttpUrl | None = None
    is_active: bool | None = None


class WebhookOut(BaseModel):
    """Public view of a webhook. Note: no `secret` field."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    url: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class WebhookCreated(WebhookOut):
    """Create response. `secret` is only filled in when the server generated it,
    and this is the only time it is ever shown."""

    secret: str | None = None


# ---------- Deliveries ----------
class DeliveryAttemptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    attempt_number: int
    success: bool
    status_code: int | None
    response_body: str | None
    error: str | None
    duration_ms: int
    created_at: datetime


class DeliveryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_id: int
    status: DeliveryStatus
    attempt_count: int
    last_status_code: int | None
    last_error: str | None
    last_attempt_at: datetime | None
    created_at: datetime


class DeliveryDetail(DeliveryOut):
    """Delivery plus its full attempt history."""

    attempts: list[DeliveryAttemptOut]


# ---------- Events ----------
class EventCreate(BaseModel):
    webhook_id: int
    event_type: str = Field(min_length=1, max_length=100, examples=["order.created"])
    payload: dict[str, Any]


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    webhook_id: int
    event_type: str
    payload: dict[str, Any]
    created_at: datetime
    delivery: DeliveryOut | None = None
