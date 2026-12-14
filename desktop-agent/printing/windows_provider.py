import time
from typing import Any, Dict, List, Optional

import fitz
from PIL import Image, ImageDraw, ImageWin

from printing.base import (
    PrinterDeviceInfo,
    PrinterProvider,
    PrinterStatusEnum,
    PrintJobOutcome,
    PrintJobRequest,
    SpoolerOutcomeStatus,
    StatusCallback,
)

try:
    import win32con
    import win32gui
    import win32print
    import win32ui

    WIN32_AVAILABLE = True
except ImportError:
    WIN32_AVAILABLE = False


# Windows DeviceCapabilities constants
DC_PAPERS = 2
DC_DUPLEX = 7
DC_PAPERNAMES = 16
DC_COPIES = 18
DC_COLORDEVICE = 32

# Windows Printer Attributes / Status masks
PRINTER_ATTRIBUTE_WORK_OFFLINE = 0x00000400

JOB_STATUS_ERROR = 0x00000002
JOB_STATUS_SPOOLING = 0x00000008
JOB_STATUS_PRINTING = 0x00000010
JOB_STATUS_OFFLINE = 0x00000020
JOB_STATUS_PAPEROUT = 0x00000040
JOB_STATUS_PRINTED = 0x00000080
JOB_STATUS_DELETED = 0x00000100
JOB_STATUS_BLOCKED_DEVQ = 0x00000200
JOB_STATUS_USER_INTERVENTION = 0x00000400


class WindowsPrinterProvider(PrinterProvider):
    """
    Real Windows 10/11 Print Spooler integration via pywin32 (win32print + win32ui)
    and PyMuPDF page rendering.
    """

    def __init__(self) -> None:
        if not WIN32_AVAILABLE:
            raise RuntimeError("pywin32 is required on Windows for WindowsPrinterProvider.")

    def _map_printer_status(self, info2: Dict[str, Any]) -> tuple[PrinterStatusEnum, str]:
        status_flags = int(info2.get("Status") or 0)
        attributes = int(info2.get("Attributes") or 0)

        if status_flags & getattr(win32print, "PRINTER_STATUS_PAPER_JAM", 0x00000008):
            return PrinterStatusEnum.ERROR, "Paper jam detected"
        if status_flags & getattr(win32print, "PRINTER_STATUS_PAPER_OUT", 0x00000010):
            return PrinterStatusEnum.ERROR, "Printer is out of paper"
        if status_flags & getattr(win32print, "PRINTER_STATUS_DOOR_OPEN", 0x00400000):
            return PrinterStatusEnum.ERROR, "Printer cover/door is open"
        if status_flags & getattr(win32print, "PRINTER_STATUS_ERROR", 0x00000002):
            return PrinterStatusEnum.ERROR, "Printer driver reported an error"
        if status_flags & getattr(win32print, "PRINTER_STATUS_USER_INTERVENTION", 0x00100000):
            return PrinterStatusEnum.ERROR, "Printer requires user attention"
        if (
            status_flags & getattr(win32print, "PRINTER_STATUS_OFFLINE", 0x00000080)
            or status_flags & getattr(win32print, "PRINTER_STATUS_NOT_AVAILABLE", 0x00001000)
            or (attributes & PRINTER_ATTRIBUTE_WORK_OFFLINE)
        ):
            return PrinterStatusEnum.OFFLINE, "Printer is offline or USB disconnected"

        return PrinterStatusEnum.CONNECTED, "Ready"

    def _query_capabilities(self, name: str, port: str) -> Dict[str, Any]:
        supports_duplex = False
        supports_color = False
        paper_sizes: List[str] = []
        max_copies = 1

        try:
            duplex_val = win32print.DeviceCapabilities(name, port, DC_DUPLEX)
            supports_duplex = bool(duplex_val == 1)
        except Exception:
            supports_duplex = False

        try:
            color_val = win32print.DeviceCapabilities(name, port, DC_COLORDEVICE)
            supports_color = bool(color_val == 1)
        except Exception:
            supports_color = False

        try:
            copies_val = win32print.DeviceCapabilities(name, port, DC_COPIES)
            if isinstance(copies_val, int) and copies_val > 0:
                max_copies = copies_val
        except Exception:
            pass

        try:
            raw_names = win32print.DeviceCapabilities(name, port, DC_PAPERNAMES)
            if raw_names:
                normalized = []
                for item in raw_names:
                    clean = str(item).strip()
                    upper = clean.upper()
                    if "A4" in upper and "A4" not in normalized:
                        normalized.append("A4")
                    elif "LETTER" in upper and "Letter" not in normalized:
                        normalized.append("Letter")
                    elif "LEGAL" in upper and "Legal" not in normalized:
                        normalized.append("Legal")
                paper_sizes = normalized or ["A4"]
        except Exception:
            paper_sizes = ["A4"]

        return {
            "supports_duplex": supports_duplex,
            "supports_color": supports_color,
            "paper_sizes": paper_sizes or ["A4"],
            "max_copies": max_copies,
        }

    def list_printers(self) -> List[PrinterDeviceInfo]:
        try:
            default_printer = win32print.GetDefaultPrinter()
        except Exception:
            default_printer = ""

        flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
        raw_printers = win32print.EnumPrinters(flags, None, 2)
        results: List[PrinterDeviceInfo] = []

        for p_info in raw_printers:
            name = p_info.get("pPrinterName") or ""
            if not name:
                continue
            port = p_info.get("pPortName") or ""
            driver = p_info.get("pDriverName") or ""
            status_enum, detail = self._map_printer_status(p_info)
            caps = self._query_capabilities(name, port)

            results.append(
                PrinterDeviceInfo(
                    name=name,
                    driver_name=driver,
                    port_name=port,
                    is_default=(name == default_printer),
                    status=status_enum,
                    status_detail=detail,
                    supports_color=caps["supports_color"],
                    supports_duplex=caps["supports_duplex"],
                    supported_paper_sizes=caps["paper_sizes"],
                    raw_capabilities=caps,
                )
            )
        return results

    def get_printer_info(self, printer_name: str) -> Optional[PrinterDeviceInfo]:
        for p in self.list_printers():
            if p.name == printer_name:
                return p
        return None

    def _find_spooler_job_id(self, hprinter: Any, doc_title: str) -> Optional[int]:
        try:
            jobs = win32print.EnumJobs(hprinter, 0, -1, 1)
            for job in reversed(jobs):
                if job.get("pDocument") == doc_title:
                    return int(job.get("JobId"))
        except Exception:
            pass
        return None

    def _poll_spooler_job(
        self,
        printer_name: str,
        spooler_job_id: Optional[int],
        on_progress: Optional[StatusCallback],
        timeout_seconds: float = 20.0,
    ) -> PrintJobOutcome:
        if spooler_job_id is None:
            return PrintJobOutcome(
                status=SpoolerOutcomeStatus.UNKNOWN,
                spooler_job_id=None,
                error_code="NO_SPOOLER_JOB_ID",
                error_message="Document was sent to GDI but Windows Spooler Job ID could not be verified.",
            )

        deadline = time.monotonic() + timeout_seconds
        saw_spooling = False
        hprinter = None
        try:
            hprinter = win32print.OpenPrinter(printer_name)
            while time.monotonic() < deadline:
                try:
                    job_info = win32print.GetJob(hprinter, spooler_job_id, 1)
                except Exception:
                    # Job no longer in spooler queue -> spooler finished transmitting to driver/port
                    return PrintJobOutcome(
                        status=SpoolerOutcomeStatus.SPOOLER_COMPLETED,
                        spooler_job_id=spooler_job_id,
                        note="Windows Print Spooler completed transferring job to printer port.",
                    )

                st = int(job_info.get("Status") or 0)
                if st & (JOB_STATUS_ERROR | JOB_STATUS_PAPEROUT | JOB_STATUS_BLOCKED_DEVQ | JOB_STATUS_USER_INTERVENTION):
                    return PrintJobOutcome(
                        status=SpoolerOutcomeStatus.FAILED,
                        spooler_job_id=spooler_job_id,
                        error_code="SPOOLER_JOB_ERROR",
                        error_message=f"Windows Spooler reported error flags (0x{st:x}).",
                    )
                if st & JOB_STATUS_OFFLINE:
                    return PrintJobOutcome(
                        status=SpoolerOutcomeStatus.FAILED,
                        spooler_job_id=spooler_job_id,
                        error_code="PRINTER_OFFLINE_DURING_PRINT",
                        error_message="Printer went offline while spooling.",
                    )
                if st & JOB_STATUS_PRINTED:
                    return PrintJobOutcome(
                        status=SpoolerOutcomeStatus.SPOOLER_COMPLETED,
                        spooler_job_id=spooler_job_id,
                        note="Windows Spooler marked job as printed.",
                    )
                if (st & (JOB_STATUS_SPOOLING | JOB_STATUS_PRINTING)) and not saw_spooling:
                    saw_spooling = True
                    if on_progress:
                        on_progress(SpoolerOutcomeStatus.SPOOLING, spooler_job_id, "Spooling to printer")

                time.sleep(0.8)

            # Still in spooler after timeout -> report UNKNOWN rather than falsely claiming printed
            return PrintJobOutcome(
                status=SpoolerOutcomeStatus.UNKNOWN,
                spooler_job_id=spooler_job_id,
                error_code="SPOOLER_WAIT_TIMEOUT",
                error_message="Job is still in Windows Spooler after wait timeout; check printer queue.",
            )
        finally:
            if hprinter is not None:
                try:
                    win32print.ClosePrinter(hprinter)
                except Exception:
                    pass

    def print_pdf(
        self,
        printer_name: str,
        request: PrintJobRequest,
        on_progress: Optional[StatusCallback] = None,
    ) -> PrintJobOutcome:
        printer_info = self.get_printer_info(printer_name)
        if not printer_info:
            return PrintJobOutcome(
                status=SpoolerOutcomeStatus.FAILED,
                error_code="PRINTER_NOT_FOUND",
                error_message=f"Selected printer '{printer_name}' was not found in Windows.",
            )
        if printer_info.status != PrinterStatusEnum.CONNECTED:
            return PrintJobOutcome(
                status=SpoolerOutcomeStatus.FAILED,
                error_code="PRINTER_NOT_READY",
                error_message=f"Printer '{printer_name}' is {printer_info.status.value}: {printer_info.status_detail}",
            )

        if request.sides == "DOUBLE" and not printer_info.supports_duplex:
            return PrintJobOutcome(
                status=SpoolerOutcomeStatus.FAILED,
                error_code="UNSUPPORTED_DUPLEX",
                error_message=f"Double-sided printing is not supported by {printer_name}.",
            )
        if request.color_mode == "COLOR" and not printer_info.supports_color:
            return PrintJobOutcome(
                status=SpoolerOutcomeStatus.FAILED,
                error_code="UNSUPPORTED_COLOR",
                error_message=f"Color printing is not supported by {printer_name}.",
            )

        hprinter = None
        hdc = None
        dc = None
        doc = None
        spooler_job_id: Optional[int] = None
        doc_title = f"PrintMate-{request.order_code}-{request.document_name[:40]}"

        try:
            hprinter = win32print.OpenPrinter(printer_name)
            p_info = win32print.GetPrinter(hprinter, 2)
            devmode = p_info["pDevMode"]

            devmode.Fields |= win32con.DM_COPIES | win32con.DM_COLOR
            devmode.Copies = max(1, int(request.copies))
            devmode.Color = (
                win32con.DMCOLOR_COLOR
                if request.color_mode == "COLOR"
                else win32con.DMCOLOR_MONOCHROME
            )

            paper_map = {
                "A4": win32con.DMPAPER_A4,
                "LETTER": win32con.DMPAPER_LETTER,
                "LEGAL": win32con.DMPAPER_LEGAL,
            }
            if request.paper_size.upper() in paper_map:
                devmode.Fields |= win32con.DM_PAPERSIZE
                devmode.PaperSize = paper_map[request.paper_size.upper()]

            if printer_info.supports_duplex:
                devmode.Fields |= win32con.DM_DUPLEX
                devmode.Duplex = (
                    win32con.DMDUP_VERTICAL
                    if request.sides == "DOUBLE"
                    else win32con.DMDUP_SIMPLEX
                )

            hdc = win32gui.CreateDC("WINSPOOL", printer_name, devmode)
            dc = win32ui.CreateDCFromHandle(hdc)

            printable_w = dc.GetDeviceCaps(win32con.HORZRES)
            printable_h = dc.GetDeviceCaps(win32con.VERTRES)
            dpi_x = min(300, max(150, dc.GetDeviceCaps(win32con.LOGPIXELSX)))
            dpi_y = min(300, max(150, dc.GetDeviceCaps(win32con.LOGPIXELSY)))

            doc = fitz.open(request.pdf_path)
            dc.StartDoc(doc_title)
            spooler_job_id = self._find_spooler_job_id(hprinter, doc_title)

            if on_progress:
                on_progress(
                    SpoolerOutcomeStatus.SUBMITTED_TO_SPOOLER,
                    spooler_job_id,
                    f"Submitted to {printer_name}",
                )

            colorspace = fitz.csRGB if request.color_mode == "COLOR" else fitz.csGRAY
            for page_num in request.page_numbers:
                page = doc[page_num - 1]
                dc.StartPage()
                zoom_x = dpi_x / 72.0
                zoom_y = dpi_y / 72.0
                pix = page.get_pixmap(
                    matrix=fitz.Matrix(zoom_x, zoom_y),
                    colorspace=colorspace,
                    alpha=False,
                )
                mode = "RGB" if colorspace == fitz.csRGB else "L"
                img = Image.frombytes(mode, [pix.width, pix.height], pix.samples)
                if mode == "L":
                    img = img.convert("RGB")

                # Scale proportionally to fit printable page area
                scale = min(printable_w / img.width, printable_h / img.height)
                draw_w = int(img.width * scale)
                draw_h = int(img.height * scale)
                offset_x = max(0, (printable_w - draw_w) // 2)
                offset_y = max(0, (printable_h - draw_h) // 2)

                dib = ImageWin.Dib(img)
                dib.draw(dc.GetHandleOutput(), (offset_x, offset_y, offset_x + draw_w, offset_y + draw_h))
                dc.EndPage()

            dc.EndDoc()
            if spooler_job_id is None:
                spooler_job_id = self._find_spooler_job_id(hprinter, doc_title)

        except Exception as exc:
            # If StartDoc already fired, outcome is UNKNOWN (never auto-retry!)
            if spooler_job_id is not None:
                return PrintJobOutcome(
                    status=SpoolerOutcomeStatus.UNKNOWN,
                    spooler_job_id=spooler_job_id,
                    error_code="PRINT_EXCEPTION_AFTER_STARTDOC",
                    error_message=f"Exception after spooler start: {exc}",
                )
            return PrintJobOutcome(
                status=SpoolerOutcomeStatus.FAILED,
                error_code="WINDOWS_GDI_ERROR",
                error_message=str(exc),
            )
        finally:
            if doc is not None:
                try:
                    doc.close()
                except Exception:
                    pass
            if dc is not None:
                try:
                    dc.DeleteDC()
                except Exception:
                    pass
            elif hdc is not None:
                try:
                    win32gui.DeleteDC(hdc)
                except Exception:
                    pass
            if hprinter is not None:
                try:
                    win32print.ClosePrinter(hprinter)
                except Exception:
                    pass

        return self._poll_spooler_job(printer_name, spooler_job_id, on_progress)

    def print_test_page(self, printer_name: str) -> PrintJobOutcome:
        printer_info = self.get_printer_info(printer_name)
        if not printer_info or printer_info.status != PrinterStatusEnum.CONNECTED:
            return PrintJobOutcome(
                status=SpoolerOutcomeStatus.FAILED,
                error_code="PRINTER_NOT_READY",
                error_message="Selected printer is offline or unavailable.",
            )

        hprinter = None
        hdc = None
        dc = None
        doc_title = "PrintMate-Test-Page"
        spooler_job_id: Optional[int] = None
        try:
            hprinter = win32print.OpenPrinter(printer_name)
            p_info = win32print.GetPrinter(hprinter, 2)
            devmode = p_info["pDevMode"]
            hdc = win32gui.CreateDC("WINSPOOL", printer_name, devmode)
            dc = win32ui.CreateDCFromHandle(hdc)

            w = dc.GetDeviceCaps(win32con.HORZRES)
            h = dc.GetDeviceCaps(win32con.VERTRES)

            img = Image.new("RGB", (1240, 1754), "white")
            draw = ImageDraw.Draw(img)
            draw.rectangle([(60, 60), (1180, 1694)], outline="#2563EB", width=6)
            draw.text((120, 140), "PrintMate - Printer Test Page", fill="#0F1E3A")
            draw.text((120, 220), f"Printer: {printer_name}", fill="#1E293B")
            draw.text((120, 280), f"Driver: {printer_info.driver_name}", fill="#1E293B")
            draw.text(
                (120, 340),
                f"Color: {printer_info.supports_color} | Duplex: {printer_info.supports_duplex}",
                fill="#1E293B",
            )

            dc.StartDoc(doc_title)
            spooler_job_id = self._find_spooler_job_id(hprinter, doc_title)
            dc.StartPage()
            dib = ImageWin.Dib(img)
            dib.draw(dc.GetHandleOutput(), (0, 0, w, h))
            dc.EndPage()
            dc.EndDoc()
            if spooler_job_id is None:
                spooler_job_id = self._find_spooler_job_id(hprinter, doc_title)
        except Exception as exc:
            return PrintJobOutcome(
                status=SpoolerOutcomeStatus.FAILED,
                error_code="TEST_PRINT_ERROR",
                error_message=str(exc),
            )
        finally:
            if dc is not None:
                try:
                    dc.DeleteDC()
                except Exception:
                    pass
            elif hdc is not None:
                try:
                    win32gui.DeleteDC(hdc)
                except Exception:
                    pass
            if hprinter is not None:
                try:
                    win32print.ClosePrinter(hprinter)
                except Exception:
                    pass

        return self._poll_spooler_job(printer_name, spooler_job_id, None, timeout_seconds=12.0)
