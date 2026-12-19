from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.enums import ActorType, OrderStatus
from app.models.order import Document, Order
from app.services.audit_service import log_audit_event
from app.services.storage_service import get_storage_backend

logger = get_logger("printmate.retention")

TERMINAL_ORDER_STATUSES = [
    OrderStatus.SPOOLER_COMPLETED,
    OrderStatus.COMPLETED,
    OrderStatus.REJECTED,
    OrderStatus.FAILED,
    OrderStatus.UNKNOWN,
]


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def purge_documents(db: Session, retention_hours: Optional[int] = None) -> int:
    """
    Deletes stored document bytes for terminal orders untouched for DOCUMENT_RETENTION_HOURS,
    sets documents.purged_at, keeps the DB metadata rows intact, and writes DOCUMENT_PURGED audit logs.
    """
    settings = get_settings()
    hours = retention_hours if retention_hours is not None else settings.DOCUMENT_RETENTION_HOURS
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=hours)

    docs = (
        db.execute(
            select(Document)
            .options(joinedload(Document.order))
            .join(Order, Order.id == Document.order_id)
            .where(
                Document.purged_at.is_(None),
                Order.status.in_(TERMINAL_ORDER_STATUSES),
            )
        )
        .unique()
        .scalars()
        .all()
    )

    storage = get_storage_backend()
    purged_count = 0

    for doc in docs:
        if _as_utc(doc.order.updated_at) > cutoff:
            continue
        storage.delete(doc.storage_key)
        doc.purged_at = now
        log_audit_event(
            db,
            actor_type=ActorType.SYSTEM,
            actor_id=None,
            action="DOCUMENT_PURGED",
            resource_type="Document",
            resource_id=str(doc.id),
            details={"order_code": doc.order.order_code},
        )
        purged_count += 1

    if purged_count > 0:
        db.commit()
        logger.info("Purged expired documents", extra={"extra_data": {"count": purged_count}})

    return purged_count
