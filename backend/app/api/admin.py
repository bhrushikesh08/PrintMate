from datetime import datetime, time, timedelta, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_admin
from app.core.database import get_db
from app.core.security import generate_secure_token, hash_token_sha256
from app.models.agent import DesktopAgent
from app.models.enums import ActorType, OrderStatus
from app.models.order import Document, Order
from app.models.user import Customer, User
from app.schemas.agent import AgentResetEnrollmentResponse
from app.schemas.order import (
    AdminApproveRequest,
    AdminCompleteRequest,
    AdminDashboardCounts,
    AdminDashboardOut,
    AdminOrderCard,
    AdminOrderDetail,
    AdminRejectRequest,
    AdminRetryRequest,
)
from app.services.audit_service import log_audit_event
from app.services.order_service import (
    approve_order,
    mark_order_completed,
    reject_order,
    retry_failed_order,
    to_admin_order_card,
    to_admin_order_detail,
)
from app.services.pdf_service import render_pdf_page_png
from app.services.printer_service import get_admin_printer_indicator
from app.services.storage_service import get_storage_backend

router = APIRouter(prefix="/admin", tags=["Admin Dashboard"])

WAITING_STATUSES = [OrderStatus.RECEIVED, OrderStatus.PROCESSING, OrderStatus.READY_FOR_APPROVAL]
PRINTING_STATUSES = [
    OrderStatus.APPROVED,
    OrderStatus.QUEUED,
    OrderStatus.SUBMITTED_TO_SPOOLER,
    OrderStatus.SPOOLING,
]
AWAITING_COMPLETION_STATUSES = [OrderStatus.SPOOLER_COMPLETED]
COMPLETED_STATUSES = [OrderStatus.COMPLETED]


@router.get("/dashboard", response_model=AdminDashboardOut)
def get_admin_dashboard(
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminDashboardOut:
    today_start = datetime.combine(datetime.now(timezone.utc).date(), time.min, tzinfo=timezone.utc)

    waiting_count = db.execute(
        select(func.count(Order.id)).where(Order.status.in_(WAITING_STATUSES))
    ).scalar_one()

    new_orders_count = db.execute(
        select(func.count(Order.id)).where(Order.status == OrderStatus.READY_FOR_APPROVAL)
    ).scalar_one()

    printing_count = db.execute(
        select(func.count(Order.id)).where(Order.status.in_(PRINTING_STATUSES))
    ).scalar_one()

    completed_count = db.execute(
        select(func.count(Order.id)).where(Order.status.in_(COMPLETED_STATUSES))
    ).scalar_one()

    todays_total = db.execute(
        select(func.count(Order.id)).where(Order.created_at >= today_start)
    ).scalar_one()

    active_orders_rows = (
        db.execute(
            select(Order)
            .options(
                joinedload(Order.customer),
                joinedload(Order.document),
                joinedload(Order.print_settings),
                joinedload(Order.print_jobs),
            )
            .where(
                Order.status.in_(
                    WAITING_STATUSES
                    + PRINTING_STATUSES
                    + AWAITING_COMPLETION_STATUSES
                    + [OrderStatus.FAILED, OrderStatus.UNKNOWN]
                )
            )
            .order_by(Order.created_at.desc())
            .limit(50)
        )
        .unique()
        .scalars()
        .all()
    )

    return AdminDashboardOut(
        counts=AdminDashboardCounts(
            new_orders=new_orders_count,
            waiting_for_approval=waiting_count,
            printing=printing_count,
            completed_orders=completed_count,
            todays_total_orders=todays_total,
        ),
        printer_status=get_admin_printer_indicator(db),
        active_orders=[to_admin_order_card(o) for o in active_orders_rows],
    )


@router.get("/orders", response_model=List[AdminOrderCard])
def list_admin_orders(
    scope: str = Query(default="all", pattern="^(active|completed|all)$"),
    order_status: Optional[OrderStatus] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None, max_length=120),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> List[AdminOrderCard]:
    stmt = select(Order).options(
        joinedload(Order.customer),
        joinedload(Order.document),
        joinedload(Order.print_settings),
        joinedload(Order.print_jobs),
    )

    if order_status is not None:
        stmt = stmt.where(Order.status == order_status)
    elif scope == "active":
        stmt = stmt.where(
            Order.status.in_(
                WAITING_STATUSES
                + PRINTING_STATUSES
                + AWAITING_COMPLETION_STATUSES
                + [OrderStatus.FAILED, OrderStatus.UNKNOWN]
            )
        )
    elif scope == "completed":
        stmt = stmt.where(
            Order.status.in_(COMPLETED_STATUSES + [OrderStatus.REJECTED])
        )

    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = (
            stmt.join(Customer, Customer.id == Order.customer_id)
            .join(Document, Document.order_id == Order.id)
            .where(
                or_(
                    Order.order_code.ilike(q),
                    Customer.name.ilike(q),
                    Document.original_filename.ilike(q),
                )
            )
        )

    rows = (
        db.execute(stmt.order_by(Order.created_at.desc()).offset(offset).limit(limit))
        .unique()
        .scalars()
        .all()
    )
    return [to_admin_order_card(o) for o in rows]


@router.get("/orders/{order_id}", response_model=AdminOrderDetail)
def get_admin_order_detail(
    order_id: UUID,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminOrderDetail:
    order = (
        db.execute(
            select(Order)
            .options(
                joinedload(Order.customer),
                joinedload(Order.document),
                joinedload(Order.print_settings),
                joinedload(Order.print_jobs),
                joinedload(Order.status_history),
            )
            .where(Order.id == order_id)
        )
        .unique()
        .scalar_one_or_none()
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    return to_admin_order_detail(order)


@router.get("/orders/{order_id}/document/preview/{page_number}")
def admin_preview_document_page(
    order_id: UUID,
    page_number: int,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response:
    order = (
        db.execute(select(Order).options(joinedload(Order.document)).where(Order.id == order_id))
        .unique()
        .scalar_one_or_none()
    )
    if not order or not order.document:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    if order.document.purged_at is not None:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Document has expired and been purged.")
    pdf_bytes = get_storage_backend().get_bytes(order.document.storage_key)
    png_bytes = render_pdf_page_png(pdf_bytes, page_number, dpi=140)
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"Cache-Control": "private, max-age=120"},
    )


@router.get("/orders/{order_id}/document/pdf")
def admin_stream_document_pdf(
    order_id: UUID,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response:
    order = (
        db.execute(select(Order).options(joinedload(Order.document)).where(Order.id == order_id))
        .unique()
        .scalar_one_or_none()
    )
    if not order or not order.document:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    if order.document.purged_at is not None:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Document has expired and been purged.")
    pdf_bytes = get_storage_backend().get_bytes(order.document.storage_key)
    safe_name = order.document.original_filename.replace('"', "")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.post("/orders/{order_id}/approve", response_model=AdminOrderDetail)
def admin_approve_order(
    order_id: UUID,
    payload: AdminApproveRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminOrderDetail:
    order = approve_order(
        db,
        order_id=order_id,
        admin_user=admin_user,
        start_print=payload.start_print,
        confirmed=payload.confirmed,
        note=payload.note,
        ip_address=request.client.host if request.client else None,
    )
    return to_admin_order_detail(order)


@router.post("/orders/{order_id}/reject", response_model=AdminOrderDetail)
def admin_reject_order(
    order_id: UUID,
    payload: AdminRejectRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminOrderDetail:
    order = reject_order(
        db,
        order_id=order_id,
        admin_user=admin_user,
        reason=payload.reason,
        ip_address=request.client.host if request.client else None,
    )
    return to_admin_order_detail(order)


@router.post("/orders/{order_id}/retry", response_model=AdminOrderDetail)
def admin_retry_order(
    order_id: UUID,
    payload: AdminRetryRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminOrderDetail:
    order = retry_failed_order(
        db,
        order_id=order_id,
        admin_user=admin_user,
        confirmed=payload.confirmed,
        ip_address=request.client.host if request.client else None,
    )
    return to_admin_order_detail(order)


@router.post("/orders/{order_id}/complete", response_model=AdminOrderDetail)
def admin_complete_order(
    order_id: UUID,
    payload: AdminCompleteRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminOrderDetail:
    order = mark_order_completed(
        db,
        order_id=order_id,
        admin_user=admin_user,
        note=payload.note,
        ip_address=request.client.host if request.client else None,
    )
    return to_admin_order_detail(order)


@router.post("/agents/{agent_id}/reset-enrollment", response_model=AgentResetEnrollmentResponse)
def reset_agent_enrollment(
    agent_id: UUID,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AgentResetEnrollmentResponse:
    agent = db.get(DesktopAgent, agent_id)
    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Desktop agent not found.",
        )

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=15)
    pairing_code = generate_secure_token(12)

    agent.api_key_hash = ""
    agent.refresh_token_hash = None
    agent.enrollment_code_hash = hash_token_sha256(pairing_code)
    agent.enrollment_code_expires_at = expires_at

    log_audit_event(
        db,
        actor_type=ActorType.ADMIN,
        actor_id=str(admin_user.id),
        action="AGENT_ENROLLMENT_RESET",
        resource_type="DesktopAgent",
        resource_id=agent.device_identifier,
        ip_address=request.client.host if request.client else None,
        details={"expires_at": expires_at.isoformat()},
    )
    db.commit()

    return AgentResetEnrollmentResponse(
        agent_id=agent.id,
        device_identifier=agent.device_identifier,
        pairing_code=pairing_code,
        expires_at=expires_at,
    )
