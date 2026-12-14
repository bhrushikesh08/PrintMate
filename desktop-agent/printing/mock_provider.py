from typing import List, Optional

from printing.base import (
    PrinterDeviceInfo,
    PrinterProvider,
    PrinterStatusEnum,
    PrintJobOutcome,
    PrintJobRequest,
    SpoolerOutcomeStatus,
    StatusCallback,
)


class MockPrinterProvider(PrinterProvider):
    """
    Deterministic printer interface used in automated unit/integration tests
    and non-Windows environments. Never claims real hardware printed.
    """

    def __init__(
        self,
        printers: Optional[List[PrinterDeviceInfo]] = None,
        simulate_outcome: SpoolerOutcomeStatus = SpoolerOutcomeStatus.SPOOLER_COMPLETED,
    ) -> None:
        self.printers = printers if printers is not None else [
            PrinterDeviceInfo(
                name="EPSON L3250 Series (Mock)",
                driver_name="EPSON L3250 Series",
                port_name="USB001",
                is_default=True,
                status=PrinterStatusEnum.CONNECTED,
                status_detail="Ready",
                supports_color=True,
                supports_duplex=False,
                supported_paper_sizes=["A4"],
            )
        ]
        self.simulate_outcome = simulate_outcome
        self.submitted_requests: List[PrintJobRequest] = []
        self.test_pages_printed: List[str] = []
        self._next_spooler_id = 101

    def list_printers(self) -> List[PrinterDeviceInfo]:
        return list(self.printers)

    def get_printer_info(self, printer_name: str) -> Optional[PrinterDeviceInfo]:
        for p in self.printers:
            if p.name == printer_name:
                return p
        return None

    def print_pdf(
        self,
        printer_name: str,
        request: PrintJobRequest,
        on_progress: Optional[StatusCallback] = None,
    ) -> PrintJobOutcome:
        printer = self.get_printer_info(printer_name)
        if not printer:
            return PrintJobOutcome(
                status=SpoolerOutcomeStatus.FAILED,
                error_code="PRINTER_NOT_FOUND",
                error_message=f"Printer '{printer_name}' is not installed.",
            )
        if printer.status != PrinterStatusEnum.CONNECTED:
            return PrintJobOutcome(
                status=SpoolerOutcomeStatus.FAILED,
                error_code="PRINTER_UNAVAILABLE",
                error_message=f"Printer '{printer_name}' is {printer.status.value}: {printer.status_detail}",
            )
        if request.sides == "DOUBLE" and not printer.supports_duplex:
            return PrintJobOutcome(
                status=SpoolerOutcomeStatus.FAILED,
                error_code="UNSUPPORTED_DUPLEX",
                error_message=f"Double-sided printing is not supported by '{printer_name}'.",
            )
        if request.color_mode == "COLOR" and not printer.supports_color:
            return PrintJobOutcome(
                status=SpoolerOutcomeStatus.FAILED,
                error_code="UNSUPPORTED_COLOR",
                error_message=f"Color printing is not supported by '{printer_name}'.",
            )

        spool_id = self._next_spooler_id
        self._next_spooler_id += 1
        self.submitted_requests.append(request)

        if on_progress:
            on_progress(SpoolerOutcomeStatus.SUBMITTED_TO_SPOOLER, spool_id, "Submitted to mock spooler")
            on_progress(SpoolerOutcomeStatus.SPOOLING, spool_id, "Spooling pages")

        if self.simulate_outcome == SpoolerOutcomeStatus.FAILED:
            return PrintJobOutcome(
                status=SpoolerOutcomeStatus.FAILED,
                spooler_job_id=spool_id,
                error_code="SPOOLER_ERROR",
                error_message="Simulated spooler error during printing.",
            )
        if self.simulate_outcome == SpoolerOutcomeStatus.UNKNOWN:
            return PrintJobOutcome(
                status=SpoolerOutcomeStatus.UNKNOWN,
                spooler_job_id=spool_id,
                error_code="UNKNOWN_COMPLETION",
                error_message="Spooler status became uncertain; do not auto-retry.",
            )

        return PrintJobOutcome(
            status=SpoolerOutcomeStatus.SPOOLER_COMPLETED,
            spooler_job_id=spool_id,
            note="Mock spooler finished sending job.",
        )

    def print_test_page(self, printer_name: str) -> PrintJobOutcome:
        printer = self.get_printer_info(printer_name)
        if not printer or printer.status != PrinterStatusEnum.CONNECTED:
            return PrintJobOutcome(
                status=SpoolerOutcomeStatus.FAILED,
                error_code="PRINTER_UNAVAILABLE",
                error_message="Selected printer is offline or unavailable.",
            )
        self.test_pages_printed.append(printer_name)
        return PrintJobOutcome(
            status=SpoolerOutcomeStatus.SPOOLER_COMPLETED,
            spooler_job_id=999,
            note="Mock test page sent.",
        )
