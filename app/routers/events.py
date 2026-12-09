from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Event, Webhook
from app.schemas import EventCreate, EventOut
from app.services import delivery as delivery_service

router = APIRouter(prefix="/events", tags=["Events"])


@router.post("", response_model=EventOut, status_code=status.HTTP_201_CREATED)
def create_event(body: EventCreate, db: Session = Depends(get_db)):
    """Create an event and deliver it to the webhook right away (synchronously).

    The response includes the delivery result. A failed delivery still returns
    201 because the event was created; check `delivery.status`.
    """
    webhook = db.get(Webhook, body.webhook_id)
    if webhook is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Webhook not found")
    if not webhook.is_active:
        raise HTTPException(status.HTTP_409_CONFLICT, "Webhook is inactive")

    event = Event(webhook_id=webhook.id, event_type=body.event_type, payload=body.payload)
    db.add(event)
    db.commit()
    db.refresh(event)

    delivery = delivery_service.create_delivery(db, event)
    delivery_service.attempt_delivery(db, delivery)

    db.refresh(event)
    return event


@router.get("", response_model=list[EventOut])
def list_events(
    webhook_id: int | None = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = select(Event).order_by(Event.id.desc()).offset(skip).limit(limit)
    if webhook_id is not None:
        stmt = stmt.where(Event.webhook_id == webhook_id)
    return db.scalars(stmt).all()


@router.get("/{event_id}", response_model=EventOut)
def get_event(event_id: int, db: Session = Depends(get_db)):
    event = db.get(Event, event_id)
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Event not found")
    return event
