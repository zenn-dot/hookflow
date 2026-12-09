from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Webhook
from app.schemas import WebhookCreate, WebhookCreated, WebhookOut, WebhookUpdate
from app.security import generate_secret

router = APIRouter(prefix="/webhooks", tags=["Webhooks"])


def get_webhook_or_404(db: Session, webhook_id: int) -> Webhook:
    webhook = db.get(Webhook, webhook_id)
    if webhook is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Webhook not found")
    return webhook


@router.post("", response_model=WebhookCreated, status_code=status.HTTP_201_CREATED)
def create_webhook(body: WebhookCreate, db: Session = Depends(get_db)):
    """Register a webhook. If you don't send a `secret`, one is generated and
    returned in this response only. Save it: it cannot be retrieved later."""
    generated = body.secret is None
    webhook = Webhook(
        name=body.name,
        url=str(body.url),
        secret=body.secret or generate_secret(),
        is_active=body.is_active,
    )
    db.add(webhook)
    db.commit()
    db.refresh(webhook)

    # Build from the public schema (which has no secret) and add the secret
    # explicitly, so it can never leak by accident through from_attributes.
    public = WebhookOut.model_validate(webhook).model_dump()
    return WebhookCreated(**public, secret=webhook.secret if generated else None)


@router.get("", response_model=list[WebhookOut])
def list_webhooks(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = select(Webhook).order_by(Webhook.id).offset(skip).limit(limit)
    return db.scalars(stmt).all()


@router.get("/{webhook_id}", response_model=WebhookOut)
def get_webhook(webhook_id: int, db: Session = Depends(get_db)):
    return get_webhook_or_404(db, webhook_id)


@router.patch("/{webhook_id}", response_model=WebhookOut)
def update_webhook(webhook_id: int, body: WebhookUpdate, db: Session = Depends(get_db)):
    webhook = get_webhook_or_404(db, webhook_id)
    changes = body.model_dump(exclude_unset=True)
    if "url" in changes and changes["url"] is not None:
        changes["url"] = str(changes["url"])
    for field, value in changes.items():
        if value is None:  # ignore explicit nulls; none of these fields may be null
            continue
        setattr(webhook, field, value)
    db.commit()
    db.refresh(webhook)
    return webhook


@router.delete("/{webhook_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_webhook(webhook_id: int, db: Session = Depends(get_db)):
    """Deletes the webhook along with its events and delivery history."""
    webhook = get_webhook_or_404(db, webhook_id)
    db.delete(webhook)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
