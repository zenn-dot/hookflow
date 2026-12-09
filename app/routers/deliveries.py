from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Delivery, DeliveryStatus, Event
from app.schemas import DeliveryDetail, DeliveryOut
from app.services import delivery as delivery_service

router = APIRouter(prefix="/deliveries", tags=["Deliveries"])


def get_delivery_or_404(db: Session, delivery_id: int) -> Delivery:
    delivery = db.get(Delivery, delivery_id)
    if delivery is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Delivery not found")
    return delivery


@router.get("", response_model=list[DeliveryOut])
def list_deliveries(
    webhook_id: int | None = None,
    status_filter: DeliveryStatus | None = Query(None, alias="status"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = select(Delivery).order_by(Delivery.id.desc()).offset(skip).limit(limit)
    if webhook_id is not None:
        stmt = stmt.join(Event, Delivery.event_id == Event.id).where(Event.webhook_id == webhook_id)
    if status_filter is not None:
        stmt = stmt.where(Delivery.status == status_filter.value)
    return db.scalars(stmt).all()


@router.get("/{delivery_id}", response_model=DeliveryDetail)
def get_delivery(delivery_id: int, db: Session = Depends(get_db)):
    """Delivery details including the full attempt history (status codes, errors, timings)."""
    return get_delivery_or_404(db, delivery_id)


@router.post("/{delivery_id}/retry", response_model=DeliveryDetail)
def retry_delivery(delivery_id: int, db: Session = Depends(get_db)):
    """Retry a failed delivery. Limited to MAX_DELIVERY_ATTEMPTS total attempts."""
    delivery = get_delivery_or_404(db, delivery_id)

    if delivery.status == DeliveryStatus.SUCCESS.value:
        raise HTTPException(status.HTTP_409_CONFLICT, "Delivery already succeeded")
    if delivery.attempt_count >= settings.max_delivery_attempts:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Maximum attempts reached ({settings.max_delivery_attempts})",
        )
    if not delivery.event.webhook.is_active:
        raise HTTPException(status.HTTP_409_CONFLICT, "Webhook is inactive")

    return delivery_service.attempt_delivery(db, delivery)
