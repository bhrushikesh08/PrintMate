import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.security import generate_secure_token, hash_token_sha256
from app.models.enums import (
    ActorType,
    ColorMode,
    OrderStatus,
    PageSelectionType,
    PrintJobStatus,
    PrintSides,
)
from app.models.order import Document, Order, OrderStatusHistory, PrintJob, PrintSetting
from app.models.user import Customer, User
from app.schemas.order import (
    AdminOrderCard,
    AdminOrderDetail,
    CustomerOrderStatusOut,
    OrderCreateResponse,
    OrderStatusHistoryOut,
    PrintSettingsOut,
)
from app.services.audit_service import log_audit_event
from app.services.pdf_service import (
    calculate_estimated_sheets,
    inspect_and_validate_pdf,
    sanitize_filename,
)
from app.services.printer_service import get_active_agent_and_printer
from app.services.storage_service import get_storage_backend

ORDER_CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def _generate_order_code() -> str:
    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    rand_part = "".join(secrets.choice(ORDER_CODE_ALPHABET) for _ in range(5))
    return f"PM-{date_part}-{rand_part}"


def record_status_transition(
    db: Session,
    order: Order,
    to_status: OrderStatus,
    *,
    actor_type: ActorType,
    actor_id: Optional[str] = None,
    note: Optional[str] = None,
) -> None:
    prev_status = order.status
    order.status = to_status
    history = OrderStatusHistory(
        order_id=order.id,
        from_status=prev_status,
        to_status=to_status,
        changed_by_type=actor_type,
        changed_by_id=actor_id,
        note=note,
    )
    db.add(history)


def _validate_print_options_against_printer(
    db: Session,
    *,
    color_mode: ColorMode,
    copies: int,
    paper_size: str,
    sides: PrintSides,
) -> None:
    settings = get_settings()
    if copies < 1 or copies > settings.MAX_COPIES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Copies must be between 1 and {settings.MAX_COPIES}.",
        )

    _, printer, _ = get_active_agent_and_printer(db)
    if printer is not None:
        if sides == PrintSides.DOUBLE and not printer.supports_duplex:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Double-sided printing is not supported by the connected printer ({printer.name}). Please select Single-sided.",
            )
        if color_mode == ColorMode.COLOR and not printer.supports_color:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Color printing is not supported by the connected printer ({printer.name}). Please select Black & White.",
            )
        supported_sizes = [s.upper() for s in (printer.supported_paper_sizes or ["A4"])]
        if paper_size.upper() not in supported_sizes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Paper size '{paper_size}' is not supported by {printer.name}. Supported: {', '.join(supported_sizes)}.",
            )
    else:
        # Strict rule: never assume double-sided or exotic paper sizes when no driver has reported capabilities
        if sides == PrintSides.DOUBLE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Double-sided printing cannot be selected because printer capabilities have not been confirmed yet. Please choose Single-sided.",
            )
        if paper_size.upper() != "A4":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only A4 paper size is available until the shop printer confirms additional sizes.",
            )


def create_customer_order(
    db: Session,
    *,
    file_bytes: bytes,
    filename: str,
    customer_name: str,
    customer_phone: Optional[str],
    customer_email: Optional[str],
    color_mode: ColorMode,
    copies: int,
    paper_size: str,
    sides: PrintSides,
    page_selection_type: PageSelectionType,
    page_range: Optional[str],
    notes: Optional[str],
    idempotency_key: Optional[str],
    client_ip: Optional[str],
) -> OrderCreateResponse:
    # 1. Idempotency check (prevents duplicate submission on network retry / double click)
    if idempotency_key:
        existing = db.execute(
            select(Order)
            .options(joinedload(Order.document), joinedload(Order.print_settings))
            .where(Order.idempotency_key == idempotency_key)
        ).scalar_one_or_none()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Duplicate order submission detected. Order {existing.order_code} was already created.",
            )

    clean_filename = sanitize_filename(filename)

    # 2. Validate & inspect PDF with PyMuPDF
    pdf_info = inspect_and_validate_pdf(file_bytes, clean_filename)

    # 3. Validate print settings against connected printer driver capabilities
    _validate_print_options_against_printer(
        db,
        color_mode=color_mode,
        copies=copies,
        paper_size=paper_size,
        sides=sides,
    )

    estimated_sheets = calculate_estimated_sheets(
        total_pages=pdf_info.page_count,
        copies=copies,
        sides=sides,
        selection_type=page_selection_type,
        page_range=page_range,
    )

    # 4. Duplicate upload check: same SHA-256 submitted in the last 3 minutes without a distinct request
    # (Protects against accidental double upload of the exact same PDF by the same customer name)
    recent_dup = db.execute(
        select(Order)
        .join(Document, Document.order_id == Order.id)
        .join(Customer, Customer.id == Order.customer_id)
        .where(
            Document.sha256_hash == pdf_info.sha256_hash,
            Customer.name == (customer_name.strip() or "Walk-in Customer"),
            Order.status.in_(
                [
                    OrderStatus.RECEIVED,
                    OrderStatus.PROCESSING,
                    OrderStatus.READY_FOR_APPROVAL,
                    OrderStatus.APPROVED,
                    OrderStatus.QUEUED,
                ]
            ),
        )
    ).scalar_one_or_none()
    if recent_dup and not idempotency_key:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"This exact document is already in an active order ({recent_dup.order_code}).",
        )

    order_code = _generate_order_code()
    while db.execute(select(Order.id).where(Order.order_code == order_code)).scalar_one_or_none():
        order_code = _generate_order_code()

    raw_tracking_token = generate_secure_token(24)
    tracking_token_hash = hash_token_sha256(raw_tracking_token)
    storage_key = f"orders/{order_code}/{uuid4()}.pdf"

    # 5. Persist file to private object storage first
    storage = get_storage_backend()
    storage.put_bytes(storage_key, file_bytes, content_type="application/pdf")

    try:
        customer = Customer(
            name=customer_name.strip() or "Walk-in Customer",
            phone=customer_phone.strip() if customer_phone else None,
            email=customer_email.strip().lower() if customer_email else None,
        )
        db.add(customer)
        db.flush()

        order = Order(
            order_code=order_code,
            customer_id=customer.id,
            tracking_token_hash=tracking_token_hash,
            status=OrderStatus.RECEIVED,
            idempotency_key=idempotency_key,
            notes=notes.strip() if notes else None,
        )
        db.add(order)
        db.flush()

        db.add(
            OrderStatusHistory(
                order_id=order.id,
                from_status=None,
                to_status=OrderStatus.RECEIVED,
                changed_by_type=ActorType.CUSTOMER,
                note="Order received from customer portal.",
            )
        )

        record_status_transition(
            db,
            order,
            OrderStatus.PROCESSING,
            actor_type=ActorType.SYSTEM,
            note="Validating PDF document and print options.",
        )

        doc = Document(
            order_id=order.id,
            original_filename=clean_filename,
            storage_key=storage_key,
            content_type="application/pdf",
            file_size_bytes=pdf_info.file_size_bytes,
            sha256_hash=pdf_info.sha256_hash,
            page_count=pdf_info.page_count,
            pdf_metadata_json=pdf_info.metadata,
            is_validated=True,
        )
        db.add(doc)

        ps = PrintSetting(
            order_id=order.id,
            color_mode=color_mode,
            copies=copies,
            paper_size=paper_size.upper(),
            sides=sides,
            page_selection_type=page_selection_type,
            page_range=page_range.strip() if page_range else None,
            estimated_sheets=estimated_sheets,
        )
        db.add(ps)

        record_status_transition(
            db,
            order,
            OrderStatus.READY_FOR_APPROVAL,
            actor_type=ActorType.SYSTEM,
            note="Document verified and waiting for operator approval.",
        )

        log_audit_event(
            db,
            actor_type=ActorType.CUSTOMER,
            actor_id=str(customer.id),
            action="ORDER_CREATED",
            resource_type="Order",
            resource_id=order.order_code,
            ip_address=client_ip,
            details={
                "filename": clean_filename,
                "page_count": pdf_info.page_count,
                "copies": copies,
                "color_mode": color_mode.value,
                "sides": sides.value,
            },
        )

        db.commit()
        db.refresh(order)
        db.refresh(ps)
    except Exception:
        db.rollback()
        try:
            storage.delete(storage_key)
        except Exception:
            pass
        raise

    return OrderCreateResponse(
        order_code=order.order_code,
        tracking_token=raw_tracking_token,
        status=order.status,
        original_filename=clean_filename,
        file_size_bytes=pdf_info.file_size_bytes,
        page_count=pdf_info.page_count,
        print_settings=PrintSettingsOut.model_validate(ps),
        created_at=order.created_at,
        message="Your PDF has been uploaded and is waiting for shop approval.",
    )


def get_customer_order_by_token(
    db: Session, order_code: str, tracking_token: str
) -> Order:
    token_hash = hash_token_sha256(tracking_token)
    order = db.execute(
        select(Order)
        .options(
            joinedload(Order.customer),
            joinedload(Order.document),
            joinedload(Order.print_settings),
            joinedload(Order.status_history),
        )
        .where(
            Order.order_code == order_code.strip().upper(),
            Order.tracking_token_hash == token_hash,
        )
    ).unique().scalar_one_or_none()

    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found or tracking token is invalid.",
        )
    return order


def to_customer_status_out(order: Order) -> CustomerOrderStatusOut:
    assert order.document is not None
    assert order.print_settings is not None
    assert order.customer is not None
    return CustomerOrderStatusOut(
        order_code=order.order_code,
        status=order.status,
        customer_name=order.customer.name,
        original_filename=order.document.original_filename,
        file_size_bytes=order.document.file_size_bytes,
        page_count=order.document.page_count,
        print_settings=PrintSettingsOut.model_validate(order.print_settings),
        rejection_reason=order.rejection_reason,
        created_at=order.created_at,
        updated_at=order.updated_at,
        completed_at=order.completed_at,
        delivered_at=order.delivered_at,
        status_history=[
            OrderStatusHistoryOut.model_validate(h) for h in order.status_history
        ],
    )


def to_admin_order_card(order: Order) -> AdminOrderCard:
    assert order.document is not None
    assert order.print_settings is not None
    assert order.customer is not None
    latest_job = None
    if order.print_jobs:
        latest_job = sorted(order.print_jobs, key=lambda j: j.created_at)[-1]
    return AdminOrderCard(
        id=order.id,
        order_code=order.order_code,
        customer_name=order.customer.name,
        customer_phone=order.customer.phone,
        original_filename=order.document.original_filename,
        file_size_bytes=order.document.file_size_bytes,
        page_count=order.document.page_count,
        copies=order.print_settings.copies,
        color_mode=order.print_settings.color_mode,
        sides=order.print_settings.sides,
        paper_size=order.print_settings.paper_size,
        page_selection_type=order.print_settings.page_selection_type,
        page_range=order.print_settings.page_range,
        estimated_sheets=order.print_settings.estimated_sheets,
        status=order.status,
        rejection_reason=order.rejection_reason,
        notes=order.notes,
        latest_job_status=latest_job.status if latest_job else None,
        latest_job_error=latest_job.error_message if latest_job else None,
        spooler_job_id=latest_job.spooler_job_id if latest_job else None,
        created_at=order.created_at,
        updated_at=order.updated_at,
        completed_at=order.completed_at,
        delivered_at=order.delivered_at,
    )


def to_admin_order_detail(order: Order) -> AdminOrderDetail:
    card = to_admin_order_card(order)
    assert order.customer is not None
    return AdminOrderDetail(
        **card.model_dump(),
        customer_email=order.customer.email,
        approved_at=order.approved_at,
        status_history=[
            OrderStatusHistoryOut.model_validate(h) for h in order.status_history
        ],
    )


def approve_order(
    db: Session,
    *,
    order_id: UUID,
    admin_user: User,
    start_print: bool,
    confirmed: bool,
    note: Optional[str],
    ip_address: Optional[str],
) -> Order:
    order = db.execute(
        select(Order)
        .options(
            joinedload(Order.customer),
            joinedload(Order.document),
            joinedload(Order.print_settings),
            joinedload(Order.print_jobs),
            joinedload(Order.status_history),
        )
        .where(Order.id == order_id)
    ).unique().scalar_one_or_none()

    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    if start_print and not confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Operator confirmation is required before sending a document to the printer.",
        )

    if order.status == OrderStatus.REJECTED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Rejected orders cannot be approved or printed.",
        )

    if order.status in (
        OrderStatus.QUEUED,
        OrderStatus.SUBMITTED_TO_SPOOLER,
        OrderStatus.SPOOLING,
        OrderStatus.SPOOLER_COMPLETED,
        OrderStatus.COMPLETED,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Order is already in '{order.status.value}' state. Duplicate printing is blocked.",
        )

    if order.status in (OrderStatus.FAILED, OrderStatus.UNKNOWN) and start_print:
        # Check if there's an explicit confirmation or require manual review
        # Spec: "Do not automatically resubmit jobs after uncertain failures. Prevent accidental duplicate printing."
        # Even for manual re-print after failure, we enforce strict confirmation; here we only allow if from READY_FOR_APPROVAL/APPROVED
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Previous print job failed or had uncertain status. Please inspect the physical printer output before creating a new order.",
        )

    if order.status == OrderStatus.READY_FOR_APPROVAL:
        order.approved_by_user_id = admin_user.id
        order.approved_at = datetime.now(timezone.utc)
        record_status_transition(
            db,
            order,
            OrderStatus.APPROVED,
            actor_type=ActorType.ADMIN,
            actor_id=str(admin_user.id),
            note=note or "Order approved by operator.",
        )

    if start_print:
        # Ensure no active PrintJob already exists for this order
        active_job = db.execute(
            select(PrintJob).where(
                PrintJob.order_id == order.id,
                PrintJob.status.in_(
                    [
                        PrintJobStatus.QUEUED,
                        PrintJobStatus.CLAIMED,
                        PrintJobStatus.SUBMITTED_TO_SPOOLER,
                        PrintJobStatus.SPOOLING,
                        PrintJobStatus.SPOOLER_COMPLETED,
                    ]
                ),
            )
        ).scalar_one_or_none()
        if active_job:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A print job already exists for this order.",
            )

        # Verify print settings against current printer capabilities before queuing
        assert order.print_settings is not None
        _validate_print_options_against_printer(
            db,
            color_mode=order.print_settings.color_mode,
            copies=order.print_settings.copies,
            paper_size=order.print_settings.paper_size,
            sides=order.print_settings.sides,
        )

        record_status_transition(
            db,
            order,
            OrderStatus.QUEUED,
            actor_type=ActorType.ADMIN,
            actor_id=str(admin_user.id),
            note="Queued for desktop printing agent.",
        )
        job = PrintJob(
            order_id=order.id,
            status=PrintJobStatus.QUEUED,
        )
        db.add(job)

    log_audit_event(
        db,
        actor_type=ActorType.ADMIN,
        actor_id=str(admin_user.id),
        action="ORDER_QUEUED_FOR_PRINT" if start_print else "ORDER_APPROVED",
        resource_type="Order",
        resource_id=order.order_code,
        ip_address=ip_address,
        details={"start_print": start_print},
    )

    db.commit()
    db.refresh(order)
    return order


def mark_order_completed(
    db: Session,
    *,
    order_id: UUID,
    admin_user: User,
    note: Optional[str],
    ip_address: Optional[str],
) -> Order:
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

    if order.status == OrderStatus.COMPLETED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Order is already marked completed.",
        )

    if order.status not in (
        OrderStatus.SPOOLER_COMPLETED,
        OrderStatus.FAILED,
        OrderStatus.UNKNOWN,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Order cannot be marked completed from '{order.status.value}' status.",
        )

    now = datetime.now(timezone.utc)
    order.delivered_at = now
    order.delivered_by_user_id = admin_user.id

    record_status_transition(
        db,
        order,
        OrderStatus.COMPLETED,
        actor_type=ActorType.ADMIN,
        actor_id=str(admin_user.id),
        note=(note.strip() if note and note.strip() else "Order printed and handed over to customer."),
    )

    log_audit_event(
        db,
        actor_type=ActorType.ADMIN,
        actor_id=str(admin_user.id),
        action="ORDER_MARKED_COMPLETED",
        resource_type="Order",
        resource_id=order.order_code,
        ip_address=ip_address,
        details={"delivered_at": now.isoformat()},
    )

    db.commit()
    db.refresh(order)
    return order


def reject_order(
    db: Session,
    *,
    order_id: UUID,
    admin_user: User,
    reason: str,
    ip_address: Optional[str],
) -> Order:
    order = db.execute(
        select(Order)
        .options(
            joinedload(Order.customer),
            joinedload(Order.document),
            joinedload(Order.print_settings),
            joinedload(Order.print_jobs),
            joinedload(Order.status_history),
        )
        .where(Order.id == order_id)
    ).unique().scalar_one_or_none()

    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    if order.status not in (
        OrderStatus.RECEIVED,
        OrderStatus.PROCESSING,
        OrderStatus.READY_FOR_APPROVAL,
        OrderStatus.APPROVED,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Order cannot be rejected once it is '{order.status.value}'.",
        )

    order.rejection_reason = reason.strip()
    record_status_transition(
        db,
        order,
        OrderStatus.REJECTED,
        actor_type=ActorType.ADMIN,
        actor_id=str(admin_user.id),
        note=f"Rejected: {order.rejection_reason}",
    )

    log_audit_event(
        db,
        actor_type=ActorType.ADMIN,
        actor_id=str(admin_user.id),
        action="ORDER_REJECTED",
        resource_type="Order",
        resource_id=order.order_code,
        ip_address=ip_address,
        details={"reason": order.rejection_reason},
    )

    db.commit()
    db.refresh(order)
    return order


def mark_order_completed(
    db: Session,
    *,
    order_id: UUID,
    admin_user: User,
    note: Optional[str],
    ip_address: Optional[str],
) -> Order:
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

    if order.status == OrderStatus.COMPLETED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Order is already marked completed.",
        )

    if order.status not in (
        OrderStatus.SPOOLER_COMPLETED,
        OrderStatus.FAILED,
        OrderStatus.UNKNOWN,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Order cannot be marked completed from '{order.status.value}' status.",
        )

    now = datetime.now(timezone.utc)
    order.delivered_at = now
    order.delivered_by_user_id = admin_user.id

    record_status_transition(
        db,
        order,
        OrderStatus.COMPLETED,
        actor_type=ActorType.ADMIN,
        actor_id=str(admin_user.id),
        note=(note.strip() if note and note.strip() else "Order printed and handed over to customer."),
    )

    log_audit_event(
        db,
        actor_type=ActorType.ADMIN,
        actor_id=str(admin_user.id),
        action="ORDER_MARKED_COMPLETED",
        resource_type="Order",
        resource_id=order.order_code,
        ip_address=ip_address,
        details={"delivered_at": now.isoformat()},
    )

    db.commit()
    db.refresh(order)
    return order


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def retry_failed_order(
    db: Session,
    *,
    order_id: UUID,
    admin_user: User,
    confirmed: bool,
    ip_address: Optional[str],
) -> Order:
    if not confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Operator confirmation is required before retrying a print job.",
        )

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

    if order.status not in (OrderStatus.FAILED, OrderStatus.UNKNOWN):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only FAILED or UNKNOWN orders can be retried (current status: {order.status.value}).",
        )

    latest_job = (
        sorted(order.print_jobs, key=lambda j: j.created_at)[-1]
        if order.print_jobs
        else None
    )
    if latest_job and latest_job.spooler_job_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Previous job reached the Windows Print Spooler (spooler_job_id present). Check the physical printer before creating a new order.",
        )

    now = datetime.now(timezone.utc)
    if latest_job:
        latest_job.status = PrintJobStatus.QUEUED
        latest_job.attempt_count = 0
        latest_job.claim_token = None
        latest_job.agent_id = None
        latest_job.error_code = None
        latest_job.error_message = None
        latest_job.claimed_at = None
        latest_job.updated_at = now
    else:
        db.add(PrintJob(order_id=order.id, status=PrintJobStatus.QUEUED, attempt_count=0))

    record_status_transition(
        db,
        order,
        OrderStatus.QUEUED,
        actor_type=ActorType.ADMIN,
        actor_id=str(admin_user.id),
        note="Operator confirmed retry of failed/unknown job without spooler ID.",
    )
    log_audit_event(
        db,
        actor_type=ActorType.ADMIN,
        actor_id=str(admin_user.id),
        action="ORDER_RETRY_QUEUED",
        resource_type="Order",
        resource_id=order.order_code,
        ip_address=ip_address,
        details={"previous_job_id": str(latest_job.id) if latest_job else None},
    )
    db.commit()
    db.refresh(order)
    return order


def mark_order_completed(
    db: Session,
    *,
    order_id: UUID,
    admin_user: User,
    note: Optional[str],
    ip_address: Optional[str],
) -> Order:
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

    if order.status == OrderStatus.COMPLETED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Order is already marked completed.",
        )

    if order.status not in (
        OrderStatus.SPOOLER_COMPLETED,
        OrderStatus.FAILED,
        OrderStatus.UNKNOWN,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Order cannot be marked completed from '{order.status.value}' status.",
        )

    now = datetime.now(timezone.utc)
    order.delivered_at = now
    order.delivered_by_user_id = admin_user.id

    record_status_transition(
        db,
        order,
        OrderStatus.COMPLETED,
        actor_type=ActorType.ADMIN,
        actor_id=str(admin_user.id),
        note=(note.strip() if note and note.strip() else "Order printed and handed over to customer."),
    )

    log_audit_event(
        db,
        actor_type=ActorType.ADMIN,
        actor_id=str(admin_user.id),
        action="ORDER_MARKED_COMPLETED",
        resource_type="Order",
        resource_id=order.order_code,
        ip_address=ip_address,
        details={"delivered_at": now.isoformat()},
    )

    db.commit()
    db.refresh(order)
    return order


def claim_next_queued_job(db: Session, agent_id: UUID) -> Optional[PrintJob]:
    """
    1. Releases stale CLAIMED jobs older than STALE_CLAIM_SECONDS back to QUEUED.
    2. Fails any QUEUED jobs that have already reached MAX_JOB_ATTEMPTS.
    3. Atomically claims the oldest QUEUED PrintJob with attempt_count < MAX_JOB_ATTEMPTS.
    """
    settings = get_settings()
    now = datetime.now(timezone.utc)
    stale_cutoff = now - timedelta(seconds=settings.STALE_CLAIM_SECONDS)

    # 1. Release stale CLAIMED jobs (never acknowledged, so order remains QUEUED)
    claimed_jobs = (
        db.execute(select(PrintJob).where(PrintJob.status == PrintJobStatus.CLAIMED))
        .scalars()
        .all()
    )
    released_any = False
    for job in claimed_jobs:
        claimed_at = _as_utc(job.claimed_at)
        if claimed_at is not None and claimed_at < stale_cutoff:
            res = db.execute(
                update(PrintJob)
                .where(
                    PrintJob.id == job.id,
                    PrintJob.status == PrintJobStatus.CLAIMED,
                )
                .values(
                    status=PrintJobStatus.QUEUED,
                    claim_token=None,
                    agent_id=None,
                    error_code="STALE_CLAIM_RECLAIMED",
                    updated_at=now,
                )
            )
            if res.rowcount == 1:
                released_any = True
    if released_any:
        db.commit()

    # 2. Fail any QUEUED jobs at or above MAX_JOB_ATTEMPTS
    capped_jobs = (
        db.execute(
            select(PrintJob)
            .options(joinedload(PrintJob.order).joinedload(Order.status_history))
            .join(Order, Order.id == PrintJob.order_id)
            .where(
                PrintJob.status == PrintJobStatus.QUEUED,
                Order.status == OrderStatus.QUEUED,
                PrintJob.attempt_count >= settings.MAX_JOB_ATTEMPTS,
            )
        )
        .unique()
        .scalars()
        .all()
    )
    if capped_jobs:
        for capped in capped_jobs:
            capped.status = PrintJobStatus.FAILED
            capped.claim_token = None
            capped.error_code = "MAX_ATTEMPTS"
            capped.error_message = (
                f"Job reached maximum claim attempts ({settings.MAX_JOB_ATTEMPTS}) without completion."
            )
            capped.updated_at = now
            if capped.order and capped.order.status == OrderStatus.QUEUED:
                record_status_transition(
                    db,
                    capped.order,
                    OrderStatus.FAILED,
                    actor_type=ActorType.SYSTEM,
                    note="Print job failed after reaching MAX_ATTEMPTS.",
                )
        db.commit()

    # 3. Select oldest eligible QUEUED job under the attempt cap
    candidate = db.execute(
        select(PrintJob)
        .join(Order, Order.id == PrintJob.order_id)
        .where(
            PrintJob.status == PrintJobStatus.QUEUED,
            Order.status == OrderStatus.QUEUED,
            PrintJob.attempt_count < settings.MAX_JOB_ATTEMPTS,
        )
        .order_by(PrintJob.created_at.asc())
        .limit(1)
    ).scalar_one_or_none()

    if not candidate:
        return None

    claim_token = generate_secure_token(24)

    res = db.execute(
        update(PrintJob)
        .where(
            PrintJob.id == candidate.id,
            PrintJob.status == PrintJobStatus.QUEUED,
        )
        .values(
            status=PrintJobStatus.CLAIMED,
            agent_id=agent_id,
            claim_token=claim_token,
            claimed_at=now,
            attempt_count=PrintJob.attempt_count + 1,
            updated_at=now,
        )
    )
    if res.rowcount != 1:
        db.rollback()
        return None

    db.commit()
    return db.execute(
        select(PrintJob)
        .options(
            joinedload(PrintJob.order).joinedload(Order.document),
            joinedload(PrintJob.order).joinedload(Order.print_settings),
        )
        .where(PrintJob.id == candidate.id)
    ).unique().scalar_one_or_none()
