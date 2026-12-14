from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional


class PrinterStatusEnum(str, Enum):
    CONNECTED = "CONNECTED"
    OFFLINE = "OFFLINE"
    ERROR = "ERROR"


class SpoolerOutcomeStatus(str, Enum):
    SUBMITTED_TO_SPOOLER = "SUBMITTED_TO_SPOOLER"
    SPOOLING = "SPOOLING"
    SPOOLER_COMPLETED = "SPOOLER_COMPLETED"
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"


@dataclass
class PrinterDeviceInfo:
    name: str
    driver_name: Optional[str] = None
    port_name: Optional[str] = None
    is_default: bool = False
    status: PrinterStatusEnum = PrinterStatusEnum.OFFLINE
    status_detail: str = ""
    supports_color: bool = False
    supports_duplex: bool = False
    supported_paper_sizes: List[str] = field(default_factory=lambda: ["A4"])
    raw_capabilities: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PrintJobRequest:
    job_id: str
    order_code: str
    pdf_path: str
    document_name: str
    color_mode: str  # "BW" | "COLOR"
    copies: int
    paper_size: str
    sides: str  # "SINGLE" | "DOUBLE"
    page_numbers: List[int]  # 1-based page numbers


@dataclass
class PrintJobOutcome:
    status: SpoolerOutcomeStatus
    spooler_job_id: Optional[int] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    note: Optional[str] = None


StatusCallback = Callable[[SpoolerOutcomeStatus, Optional[int], Optional[str]], None]


class PrinterProvider(ABC):
    @abstractmethod
    def list_printers(self) -> List[PrinterDeviceInfo]:
        raise NotImplementedError

    @abstractmethod
    def get_printer_info(self, printer_name: str) -> Optional[PrinterDeviceInfo]:
        raise NotImplementedError

    @abstractmethod
    def print_pdf(
        self,
        printer_name: str,
        request: PrintJobRequest,
        on_progress: Optional[StatusCallback] = None,
    ) -> PrintJobOutcome:
        raise NotImplementedError

    @abstractmethod
    def print_test_page(self, printer_name: str) -> PrintJobOutcome:
        raise NotImplementedError
