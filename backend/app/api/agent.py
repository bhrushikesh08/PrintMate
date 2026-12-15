import hmac
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_agent
from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import limit_agent_register
from app.core.security import create_jwt_token, generate_secure_token, hash_token_sha256
from app.models.agent import DesktopAgent, Printer
from app.models.enums import (
    ActorType,
    AgentStatus,
    OrderStatus,
    PrintJobStatus,
    UserRole,
)
from app.models.order import Order, PrintJob
from app.schemas.agent import (
    AgentHeartbeatRequest,
    AgentHeartbeatResponse,
    AgentJobAcknowledgeRequest,
    AgentJobActionResponse,
    AgentJobStatusUpdateRequest,
    AgentNextJobOut,
    AgentNextJobResponse,
    AgentPrinterStatusUpdateRequest,
    AgentRefreshRequest,
    AgentRegisterRequest,
    AgentRegisterResponse,
    PrinterStatusOut,
)
from app.services.audit_service import log_audit_event
from app.services.order_service import claim_next_queued_job, record_status_transition
from app.services.storage_service import get_storage_backend

router = APIRouter(prefix="/agent", tags=["Desktop Agent"])


def _issue_agent_tokens(agent: DesktopAgent) -> tuple[str, str, int]:
    settings = get_settings()
    access_delta = timedelta(minutes=settings.AGENT_TOKEN_EXPIRE_MINUTES)
    access_token = create_jwt_token(
        subject=str(agent.id),
        role=UserRole.AGENT.value,
        token_type="agent_access",
        expires_delta=access_delta,
        extra_claims={"device_id": agent.device_identifier},
    )
    raw_refresh = generate_secure_token(32)
    agent.refresh_token_hash = hash_token_sha256(raw_refresh)
    return access_token, raw_refresh, settings.AGENT_TOKEN_EXPIRE_MINUTES * 60


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@router.post("/register", response_model=AgentRegisterResponse, dependencies=[Depends(limit_agent_register)])
def register_agent(
    payload: AgentRegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AgentRegisterResponse:
    settings = get_settings()
    agent = db.execute(
        select(DesktopAgent).where(DesktopAgent.device_identifier == payload.device_identifier)
    ).scalar_one_or_none()

    now = datetime.now(timezone.utc)
    issued_enrollment_secret: Optional[str] = None

    if agent is None:
        if not payload.bootstrap_secret or not hmac.compare_digest(
            payload.bootstrap_secret.encode("utf-8"),
            settings.PRINTMATE_BOOTSTRAP_SECRET.encode("utf-8"),
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid agent bootstrap secret.",
            )

        issued_enrollment_secret = generate_secure_token(32)
        agent = DesktopAgent(
            name=payload.name,
            device_identifier=payload.device_identifier,
            hostname=payload.hostname,
            os_version=payload.os_version,
            agent_version=payload.agent_version,
            api_key_hash=hash_token_sha256(issued_enrollment_secret),
            status=AgentStatus.ONLINE,
            last_heartbeat_at=now,
        )
        db.add(agent)
        db.flush()
    else:
        if not agent.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This desktop agent has been deactivated.",
            )

        if payload.enrollment_secret:
            if not agent.api_key_hash or not hmac.compare_digest(
                hash_token_sha256(payload.enrollment_secret),
                agent.api_key_hash,
            ):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid device enrollment secret.",
                )
        elif payload.pairing_code:
            if not agent.enrollment_code_hash:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Pairing code has already been used or no enrollment reset is pending.",
                )
            expires_at = _as_utc(agent.enrollment_code_expires_at)
            if not expires_at or expires_at < now:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Pairing code has expired. Request a new reset from the admin.",
                )
            if not hmac.compare_digest(
                hash_token_sha256(payload.pairing_code),
                agent.enrollment_code_hash,
            ):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid pairing code.",
                )
            issued_enrollment_secret = generate_secure_token(32)
            agent.api_key_hash = hash_token_sha256(issued_enrollment_secret)
            agent.enrollment_code_hash = None
            agent.enrollment_code_expires_at = None
        elif payload.bootstrap_secret:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Device is already enrolled. Re-authenticate with its enrollment secret, refresh token, or an admin pairing code.",
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Enrollment credentials are required.",
            )

        agent.name = payload.name
        agent.hostname = payload.hostname
        agent.os_version = payload.os_version
        agent.agent_version = payload.agent_version
        agent.status = AgentStatus.ONLINE
        agent.last_heartbeat_at = now

    access_token, raw_refresh, expires_in = _issue_agent_tokens(agent)
    log_audit_event(
        db,
        actor_type=ActorType.AGENT,
        actor_id=str(agent.id),
        action="AGENT_REGISTERED",
        resource_type="DesktopAgent",
        resource_id=agent.device_identifier,
        ip_address=request.client.host if request.client else None,
        details={"hostname": payload.hostname, "agent_version": payload.agent_version},
    )
    db.commit()
    db.refresh(agent)

    return AgentRegisterResponse(
        agent_id=agent.id,
        device_identifier=agent.device_identifier,
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=expires_in,
        enrollment_secret=issued_enrollment_secret,
    )


@router.post("/refresh", response_model=AgentRegisterResponse)
def refresh_agent_token(
    payload: AgentRefreshRequest,
    db: Session = Depends(get_db),
) -> AgentRegisterResponse:
    agent = db.execute(
        select(DesktopAgent).where(DesktopAgent.device_identifier == payload.device_identifier)
    ).scalar_one_or_none()

    if (
        not agent
        or not agent.is_active
        or not agent.refresh_token_hash
        or not hmac.compare_digest(
            hash_token_sha256(payload.refresh_token),
            agent.refresh_token_hash,
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid agent refresh credentials.",
        )

    access_token, raw_refresh, expires_in = _issue_agent_tokens(agent)
    db.commit()
    return AgentRegisterResponse(
        agent_id=agent.id,
        device_identifier=agent.device_identifier,
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=expires_in,
    )


@router.post("/heartbeat", response_model=AgentHeartbeatResponse)
def agent_heartbeat(
    payload: AgentHeartbeatRequest,
    agent: DesktopAgent = Depends(get_current_agent),
    db: Session = Depends(get_db),
) -> AgentHeartbeatResponse:
    now = datetime.now(timezone.utc)
    agent.status = AgentStatus.ONLINE
    agent.last_heartbeat_at = now
    if payload.hostname:
        agent.hostname = payload.hostname
    if payload.agent_version:
        agent.agent_version = payload.agent_version

    queued_count = db.execute(
        select(func.count(PrintJob.id)).where(PrintJob.status == PrintJobStatus.QUEUED)
    ).scalar_one()

    db.commit()
    return AgentHeartbeatResponse(
        agent_id=agent.id,
        status=agent.status,
        server_time=now,
        queued_jobs_count=queued_count,
    )


@router.get("/printer/status", response_model=List[PrinterStatusOut])
def get_agent_printer_status(
    agent: DesktopAgent = Depends(get_current_agent),
    db: Session = Depends(get_db),
) -> List[PrinterStatusOut]:
    printers = (
        db.execute(
            select(Printer)
            .where(Printer.agent_id == agent.id)
            .order_by(Printer.is_selected.desc(), Printer.name.asc())
        )
        .scalars()
        .all()
    )
    return [PrinterStatusOut.model_validate(p) for p in printers]


@router.post("/printer/status", response_model=List[PrinterStatusOut])
def update_agent_printer_status(
    payload: AgentPrinterStatusUpdateRequest,
    agent: DesktopAgent = Depends(get_current_agent),
    db: Session = Depends(get_db),
) -> List[PrinterStatusOut]:
    now = datetime.now(timezone.utc)
    agent.last_heartbeat_at = now
    agent.status = AgentStatus.ONLINE

    existing_printers = (
        db.execute(select(Printer).where(Printer.agent_id == agent.id)).scalars().all()
    )
    by_name = {p.name: p for p in existing_printers}
    seen_names = set()

    for item in payload.printers:
        seen_names.add(item.name)
        printer = by_name.get(item.name)
        if printer is None:
            printer = Printer(
                agent_id=agent.id,
                name=item.name,
            )
            db.add(printer)

        printer.driver_name = item.driver_name
        printer.port_name = item.port_name
        printer.is_selected = item.is_selected
        printer.is_default = item.is_default
        printer.status = item.status
        printer.status_detail = item.status_detail
        printer.supports_color = item.supports_color
        printer.supports_duplex = item.supports_duplex
        printer.supported_paper_sizes = item.supported_paper_sizes or ["A4"]
        printer.capabilities_json = item.raw_capabilities
        printer.last_checked_at = now

    # Mark unselected/missing printers as not selected
    for p in existing_printers:
        if p.name not in seen_names:
            p.is_selected = False

    db.commit()
    updated = (
        db.execute(
            select(Printer)
            .where(Printer.agent_id == agent.id)
            .order_by(Printer.is_selected.desc(), Printer.name.asc())
        )
        .scalars()
        .all()
    )
    return [PrinterStatusOut.model_validate(p) for p in updated]


@router.get("/jobs/next", response_model=AgentNextJobResponse)
def poll_next_job(
    agent: DesktopAgent = Depends(get_current_agent),
    db: Session = Depends(get_db),
) -> AgentNextJobResponse:
    now = datetime.now(timezone.utc)
    agent.last_heartbeat_at = now
    agent.status = AgentStatus.ONLINE
    db.commit()

    job = claim_next_queued_job(db, agent.id)
    if not job or not job.order or not job.order.document or not job.order.print_settings:
        return AgentNextJobResponse(has_job=False, job=None)

    selected_printer = (
        db.execute(
            select(Printer)
            .where(Printer.agent_id == agent.id, Printer.is_selected.is_(True))
            .limit(1)
        )
        .scalars()
        .first()
    )
    if selected_printer and job.printer_id is None:
        job.printer_id = selected_printer.id
        db.commit()

    doc = job.order.document
    ps = job.order.print_settings
    assert job.claim_token is not None

    return AgentNextJobResponse(
        has_job=True,
        job=AgentNextJobOut(
            job_id=job.id,
            order_code=job.order.order_code,
            claim_token=job.claim_token,
            document_filename=doc.original_filename,
            sha256_hash=doc.sha256_hash,
            file_size_bytes=doc.file_size_bytes,
            page_count=doc.page_count,
            download_url=f"/api/agent/jobs/{job.id}/document",
            color_mode=ps.color_mode,
            copies=ps.copies,
            paper_size=ps.paper_size,
            sides=ps.sides,
            page_selection_type=ps.page_selection_type,
            page_range=ps.page_range,
            target_printer_name=selected_printer.name if selected_printer else None,
        ),
    )


def _get_agent_claimed_job(
    db: Session,
    job_id: UUID,
    agent: DesktopAgent,
    claim_token: str,
) -> PrintJob:
    job = (
        db.execute(
            select(PrintJob)
            .options(
                joinedload(PrintJob.order).joinedload(Order.document),
                joinedload(PrintJob.order).joinedload(Order.status_history),
            )
            .where(PrintJob.id == job_id)
        )
        .unique()
        .scalar_one_or_none()
    )
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Print job not found.")
    if job.agent_id != agent.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This print job belongs to another agent.",
        )
    if not job.claim_token or not hmac.compare_digest(claim_token, job.claim_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid job claim token.",
        )
    return job


@router.get("/jobs/{job_id}/document")
def download_job_document(
    job_id: UUID,
    x_claim_token: str = Header(..., alias="X-Claim-Token"),
    agent: DesktopAgent = Depends(get_current_agent),
    db: Session = Depends(get_db),
) -> Response:
    job = _get_agent_claimed_job(db, job_id, agent, x_claim_token)
    if not job.order or not job.order.document:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    if job.order.document.purged_at is not None:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Document has expired and been purged.")

    pdf_bytes = get_storage_backend().get_bytes(job.order.document.storage_key)
    safe_name = job.order.document.original_filename.replace('"', "")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}"',
            "X-Document-SHA256": job.order.document.sha256_hash,
            "Cache-Control": "private, no-store",
        },
    )


@router.post("/jobs/{job_id}/acknowledge", response_model=AgentJobActionResponse)
def acknowledge_job(
    job_id: UUID,
    payload: AgentJobAcknowledgeRequest,
    agent: DesktopAgent = Depends(get_current_agent),
    db: Session = Depends(get_db),
) -> AgentJobActionResponse:
    job = _get_agent_claimed_job(db, job_id, agent, payload.claim_token)
    if job.status in (PrintJobStatus.SPOOLER_COMPLETED, PrintJobStatus.FAILED, PrintJobStatus.UNKNOWN):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Job already finalized as {job.status.value}.",
        )

    now = datetime.now(timezone.utc)
    if payload.spooler_job_id is not None:
        job.spooler_job_id = payload.spooler_job_id
    job.status = PrintJobStatus.SUBMITTED_TO_SPOOLER
    job.last_reported_at = now

    if job.order.status == OrderStatus.QUEUED:
        record_status_transition(
            db,
            job.order,
            OrderStatus.SUBMITTED_TO_SPOOLER,
            actor_type=ActorType.AGENT,
            actor_id=str(agent.id),
            note=payload.note or f"Submitted to Windows Print Spooler ({payload.printer_name or 'default'}).",
        )

    db.commit()
    return AgentJobActionResponse(
        job_id=job.id,
        job_status=job.status,
        order_status=job.order.status.value,
        message="Job acknowledged and marked as submitted to spooler.",
    )


@router.post("/jobs/{job_id}/status", response_model=AgentJobActionResponse)
def update_job_status(
    job_id: UUID,
    payload: AgentJobStatusUpdateRequest,
    agent: DesktopAgent = Depends(get_current_agent),
    db: Session = Depends(get_db),
) -> AgentJobActionResponse:
    job = _get_agent_claimed_job(db, job_id, agent, payload.claim_token)

    mapping = {
        PrintJobStatus.SUBMITTED_TO_SPOOLER: OrderStatus.SUBMITTED_TO_SPOOLER,
        PrintJobStatus.SPOOLING: OrderStatus.SPOOLING,
        PrintJobStatus.SPOOLER_COMPLETED: OrderStatus.SPOOLER_COMPLETED,
        PrintJobStatus.FAILED: OrderStatus.FAILED,
        PrintJobStatus.UNKNOWN: OrderStatus.UNKNOWN,
    }
    target_order_status: Optional[OrderStatus] = mapping.get(payload.status)
    if target_order_status is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported job status report '{payload.status.value}'.",
        )

    now = datetime.now(timezone.utc)
    job.status = payload.status
    job.last_reported_at = now
    if payload.spooler_job_id is not None:
        job.spooler_job_id = payload.spooler_job_id
    if payload.error_code:
        job.error_code = payload.error_code
    if payload.error_message:
        job.error_message = payload.error_message

    if job.order.status != target_order_status:
        record_status_transition(
            db,
            job.order,
            target_order_status,
            actor_type=ActorType.AGENT,
            actor_id=str(agent.id),
            note=payload.note or payload.error_message or f"Spooler status: {payload.status.value}",
        )

    if target_order_status == OrderStatus.SPOOLER_COMPLETED and job.order.completed_at is None:
        job.order.completed_at = now

    log_audit_event(
        db,
        actor_type=ActorType.AGENT,
        actor_id=str(agent.id),
        action=f"JOB_{payload.status.value}",
        resource_type="PrintJob",
        resource_id=str(job.id),
        details={
            "order_code": job.order.order_code,
            "spooler_job_id": job.spooler_job_id,
            "error_code": payload.error_code,
        },
    )

    db.commit()
    return AgentJobActionResponse(
        job_id=job.id,
        job_status=job.status,
        order_status=job.order.status.value,
        message=f"Job status updated to {job.status.value}.",
    )
