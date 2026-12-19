from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import (
    ColorMode,
    OrderStatus,
    PageSelectionType,
    PrintJobStatus,
    PrintSides,
)


class PrintSettingsOut(BaseModel):
    color_mode: ColorMode
    copies: int
    paper_size: str
    sides: PrintSides
    page_selection_type: PageSelectionType
    page_range: Optional[str] = None
    estimated_sheets: int

    model_config = {"from_attributes": True}


class OrderStatusHistoryOut(BaseModel):
    from_status: Optional[OrderStatus] = None
    to_status: OrderStatus
    note: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class PublicPrinterCapabilitiesOut(BaseModel):
    agent_online: bool
    printer_connected: bool
    printer_status: str
    printer_name: Optional[str] = None
    supports_color: bool
    supports_duplex: bool
    supported_paper_sizes: List[str]
    max_copies: int
    max_upload_size_mb: int
    status_message: str


class OrderCreateResponse(BaseModel):
    order_code: str
    tracking_token: str
    status: OrderStatus
    original_filename: str
    file_size_bytes: int
    page_count: int
    print_settings: PrintSettingsOut
    created_at: datetime
    message: str


class CustomerOrderStatusOut(BaseModel):
    order_code: str
    status: OrderStatus
    customer_name: str
    original_filename: str
    file_size_bytes: int
    page_count: int
    print_settings: PrintSettingsOut
    rejection_reason: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime] = None
    delivered_at: Optional[datetime] = None
    status_history: List[OrderStatusHistoryOut]


class AdminPrinterIndicator(BaseModel):
    indicator: str  # "PRINTER_CONNECTED" | "PRINTER_OFFLINE" | "PRINTER_ERROR" | "AGENT_DISCONNECTED"
    label: str
    printer_name: Optional[str] = None
    driver_name: Optional[str] = None
    supports_color: bool = False
    supports_duplex: bool = False
    supported_paper_sizes: List[str] = Field(default_factory=lambda: ["A4"])
    last_heartbeat_at: Optional[datetime] = None
    detail: Optional[str] = None


class AdminDashboardCounts(BaseModel):
    new_orders: int
    waiting_for_approval: int
    printing: int
    completed_orders: int
    todays_total_orders: int


class AdminOrderCard(BaseModel):
    id: UUID
    order_code: str
    customer_name: str
    customer_phone: Optional[str] = None
    original_filename: str
    file_size_bytes: int
    page_count: int
    copies: int
    color_mode: ColorMode
    sides: PrintSides
    paper_size: str
    page_selection_type: PageSelectionType
    page_range: Optional[str] = None
    estimated_sheets: int
    status: OrderStatus
    rejection_reason: Optional[str] = None
    notes: Optional[str] = None
    latest_job_status: Optional[PrintJobStatus] = None
    latest_job_error: Optional[str] = None
    spooler_job_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime] = None
    delivered_at: Optional[datetime] = None


class AdminOrderDetail(AdminOrderCard):
    customer_email: Optional[str] = None
    approved_at: Optional[datetime] = None
    status_history: List[OrderStatusHistoryOut]


class AdminDashboardOut(BaseModel):
    counts: AdminDashboardCounts
    printer_status: AdminPrinterIndicator
    active_orders: List[AdminOrderCard]


class AdminApproveRequest(BaseModel):
    start_print: bool = False
    confirmed: bool = False
    note: Optional[str] = Field(default=None, max_length=500)


class AdminRejectRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)


class AdminRetryRequest(BaseModel):
    confirmed: bool = False


class AdminCompleteRequest(BaseModel):
    note: Optional[str] = Field(default=None, max_length=500)


class DocumentInspectResponse(BaseModel):
    filename: str
    file_size_bytes: int
    page_count: int
    sha256_hash: str
    paper_dimensions: List[str]
    is_valid_pdf: bool
