from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import (
    AgentStatus,
    ColorMode,
    PageSelectionType,
    PrinterConnectionStatus,
    PrintJobStatus,
    PrintSides,
)


class AgentRegisterRequest(BaseModel):
    device_identifier: str = Field(..., min_length=3, max_length=128)
    name: str = Field(..., min_length=2, max_length=120)
    hostname: str = Field(..., min_length=1, max_length=255)
    os_version: str = Field(default="Windows", max_length=120)
    agent_version: str = Field(default="1.0.0", max_length=32)
    bootstrap_secret: Optional[str] = Field(default=None, min_length=8, max_length=256)
    enrollment_secret: Optional[str] = Field(default=None, min_length=8, max_length=256)
    pairing_code: Optional[str] = Field(default=None, min_length=6, max_length=128)


class AgentRegisterResponse(BaseModel):
    agent_id: UUID
    device_identifier: str
    access_token: str
    refresh_token: str
    expires_in: int
    token_type: str = "bearer"
    enrollment_secret: Optional[str] = None


class AgentResetEnrollmentResponse(BaseModel):
    agent_id: UUID
    device_identifier: str
    pairing_code: str
    expires_at: datetime


class AgentRefreshRequest(BaseModel):
    device_identifier: str = Field(..., min_length=3, max_length=128)
    refresh_token: str = Field(..., min_length=16)


class AgentHeartbeatRequest(BaseModel):
    hostname: Optional[str] = None
    agent_version: Optional[str] = None
    pending_local_jobs: int = Field(default=0, ge=0)


class AgentHeartbeatResponse(BaseModel):
    agent_id: UUID
    status: AgentStatus
    server_time: datetime
    queued_jobs_count: int


class PrinterCapabilitiesPayload(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    driver_name: Optional[str] = Field(default=None, max_length=255)
    port_name: Optional[str] = Field(default=None, max_length=255)
    is_selected: bool = True
    is_default: bool = False
    status: PrinterConnectionStatus
    status_detail: Optional[str] = Field(default=None, max_length=500)
    supports_color: bool = False
    supports_duplex: bool = False
    supported_paper_sizes: List[str] = Field(default_factory=lambda: ["A4"])
    raw_capabilities: Dict[str, Any] = Field(default_factory=dict)


class AgentPrinterStatusUpdateRequest(BaseModel):
    printers: List[PrinterCapabilitiesPayload] = Field(default_factory=list)


class PrinterStatusOut(BaseModel):
    id: UUID
    name: str
    driver_name: Optional[str] = None
    port_name: Optional[str] = None
    is_selected: bool
    is_default: bool
    status: PrinterConnectionStatus
    status_detail: Optional[str] = None
    supports_color: bool
    supports_duplex: bool
    supported_paper_sizes: List[str]
    last_checked_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class AgentNextJobOut(BaseModel):
    job_id: UUID
    order_code: str
    claim_token: str
    document_filename: str
    sha256_hash: str
    file_size_bytes: int
    page_count: int
    download_url: str
    color_mode: ColorMode
    copies: int
    paper_size: str
    sides: PrintSides
    page_selection_type: PageSelectionType
    page_range: Optional[str] = None
    target_printer_name: Optional[str] = None


class AgentNextJobResponse(BaseModel):
    has_job: bool
    job: Optional[AgentNextJobOut] = None


class AgentJobAcknowledgeRequest(BaseModel):
    claim_token: str = Field(..., min_length=8)
    printer_name: Optional[str] = None
    spooler_job_id: Optional[int] = Field(default=None, ge=0)
    note: Optional[str] = Field(default=None, max_length=500)


class AgentJobStatusUpdateRequest(BaseModel):
    claim_token: str = Field(..., min_length=8)
    status: PrintJobStatus
    spooler_job_id: Optional[int] = Field(default=None, ge=0)
    error_code: Optional[str] = Field(default=None, max_length=64)
    error_message: Optional[str] = Field(default=None, max_length=1000)
    note: Optional[str] = Field(default=None, max_length=500)


class AgentJobActionResponse(BaseModel):
    job_id: UUID
    job_status: PrintJobStatus
    order_status: str
    message: str
