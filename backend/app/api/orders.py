from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import limit_upload
from app.models.enums import ColorMode, PageSelectionType, PrintSides
from app.schemas.order import (
    CustomerOrderStatusOut,
    DocumentInspectResponse,
    OrderCreateResponse,
    PublicPrinterCapabilitiesOut,
)
from app.services.order_service import (
    create_customer_order,
    get_customer_order_by_token,
    to_customer_status_out,
)
from app.services.pdf_service import inspect_and_validate_pdf, render_pdf_page_png, sanitize_filename
from app.services.printer_service import get_public_printer_capabilities
from app.services.storage_service import get_storage_backend

router = APIRouter(prefix="/orders", tags=["Customer Orders"])


@router.get("/printer-capabilities", response_model=PublicPrinterCapabilitiesOut)
def get_printer_capabilities(db: Session = Depends(get_db)) -> PublicPrinterCapabilitiesOut:
    return get_public_printer_capabilities(db)


@router.post(
    "/inspect",
    response_model=DocumentInspectResponse,
    dependencies=[Depends(limit_upload)],
)
async def inspect_pdf_document(file: UploadFile = File(...)) -> DocumentInspectResponse:
    data = await file.read()
    clean_name = sanitize_filename(file.filename or "document.pdf")
    info = inspect_and_validate_pdf(data, clean_name)
    return DocumentInspectResponse(
        filename=clean_name,
        file_size_bytes=info.file_size_bytes,
        page_count=info.page_count,
        sha256_hash=info.sha256_hash,
        paper_dimensions=info.paper_dimensions,
        is_valid_pdf=True,
    )


@router.post(
    "",
    response_model=OrderCreateResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_upload)],
)
async def submit_order(
    request: Request,
    file: UploadFile = File(...),
    customer_name: str = Form(default="Walk-in Customer", max_length=150),
    customer_phone: Optional[str] = Form(default=None, max_length=30),
    customer_email: Optional[str] = Form(default=None, max_length=255),
    color_mode: ColorMode = Form(default=ColorMode.BW),
    copies: int = Form(default=1, ge=1),
    paper_size: str = Form(default="A4", max_length=32),
    sides: PrintSides = Form(default=PrintSides.SINGLE),
    page_selection_type: PageSelectionType = Form(default=PageSelectionType.ALL),
    page_range: Optional[str] = Form(default=None, max_length=128),
    notes: Optional[str] = Form(default=None, max_length=500),
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
) -> OrderCreateResponse:
    file_bytes = await file.read()
    return create_customer_order(
        db,
        file_bytes=file_bytes,
        filename=file.filename or "document.pdf",
        customer_name=customer_name,
        customer_phone=customer_phone,
        customer_email=customer_email,
        color_mode=color_mode,
        copies=copies,
        paper_size=paper_size,
        sides=sides,
        page_selection_type=page_selection_type,
        page_range=page_range,
        notes=notes,
        idempotency_key=idempotency_key,
        client_ip=request.client.host if request.client else None,
    )


def _resolve_tracking_token(
    token_query: Optional[str], token_header: Optional[str]
) -> str:
    token = (token_header or token_query or "").strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A valid tracking token is required to view order details.",
        )
    return token


@router.get("/{order_code}/status", response_model=CustomerOrderStatusOut)
def get_order_status(
    order_code: str,
    token: Optional[str] = Query(default=None),
    x_tracking_token: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> CustomerOrderStatusOut:
    resolved_token = _resolve_tracking_token(token, x_tracking_token)
    order = get_customer_order_by_token(db, order_code, resolved_token)
    return to_customer_status_out(order)


@router.get("/{order_code}/preview/page/{page_number}")
def preview_customer_order_page(
    order_code: str,
    page_number: int,
    token: Optional[str] = Query(default=None),
    x_tracking_token: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> Response:
    resolved_token = _resolve_tracking_token(token, x_tracking_token)
    order = get_customer_order_by_token(db, order_code, resolved_token)
    if not order.document:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    if order.document.purged_at is not None:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Document has expired and been purged.")
    storage = get_storage_backend()
    pdf_bytes = storage.get_bytes(order.document.storage_key)
    png_bytes = render_pdf_page_png(pdf_bytes, page_number, dpi=110)
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"Cache-Control": "private, max-age=120"},
    )
