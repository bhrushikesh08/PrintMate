import json
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from agent.config import AgentConfig
from communication.client import BackendClient
from pdf.processor import cleanup_temp_file, resolve_page_numbers, validate_downloaded_pdf
from printing.base import (
    PrinterDeviceInfo,
    PrinterProvider,
    PrintJobOutcome,
    PrintJobRequest,
    SpoolerOutcomeStatus,
)


@dataclass
class AgentSnapshot:
    running: bool = False
    backend_connected: bool = False
    selected_printer_name: str = ""
    printers: List[PrinterDeviceInfo] = field(default_factory=list)
    pending_jobs_count: int = 0
    last_sync_at: Optional[datetime] = None
    last_message: str = "Agent stopped"


class PrintMateAgentService:
    def __init__(
        self,
        config: AgentConfig,
        client: BackendClient,
        printer_provider: PrinterProvider,
    ) -> None:
        self.config = config
        self.client = client
        self.printer_provider = printer_provider

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._worker_thread: Optional[threading.Thread] = None

        self.selected_printer_name = config.PRINTMATE_SELECTED_PRINTER
        self.snapshot = AgentSnapshot(selected_printer_name=self.selected_printer_name)
        self._ledger_path = self.config.temp_path / "processed_jobs.json"
        self._processed_jobs = self._load_processed_ledger()

    def _load_processed_ledger(self) -> set[str]:
        if not self._ledger_path.exists():
            return set()
        try:
            data = json.loads(self._ledger_path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return set(str(x) for x in data[-500:])
        except Exception:
            pass
        return set()

    def _mark_job_processed_locally(self, job_id: str) -> None:
        self._processed_jobs.add(job_id)
        try:
            recent = list(self._processed_jobs)[-500:]
            self._ledger_path.write_text(json.dumps(recent), encoding="utf-8")
        except OSError:
            pass

    def select_printer(self, printer_name: str) -> None:
        with self._lock:
            self.selected_printer_name = printer_name
            self.snapshot.selected_printer_name = printer_name

    def refresh_printers_and_sync(self) -> List[PrinterDeviceInfo]:
        printers = self.printer_provider.list_printers()
        with self._lock:
            if not self.selected_printer_name or not any(
                p.name == self.selected_printer_name for p in printers
            ):
                # Prefer an Epson printer or default printer if none selected yet
                epson = next((p for p in printers if "epson" in p.name.lower()), None)
                default_p = next((p for p in printers if p.is_default), None)
                chosen = epson or default_p or (printers[0] if printers else None)
                self.selected_printer_name = chosen.name if chosen else ""
            selected = self.selected_printer_name
            self.snapshot.printers = printers
            self.snapshot.selected_printer_name = selected

        self.client.report_printers(printers, selected)
        return printers

    def run_single_cycle(self) -> None:
        """
        Executes one deterministic synchronization + job processing cycle.
        Called continuously by the background loop and directly by automated tests.
        """
        try:
            self.refresh_printers_and_sync()
            hb = self.client.send_heartbeat(pending_local_jobs=0)
            with self._lock:
                self.snapshot.backend_connected = True
                self.snapshot.pending_jobs_count = int(hb.get("queued_jobs_count", 0))
                self.snapshot.last_sync_at = datetime.now(timezone.utc)
                self.snapshot.last_message = "Synchronized with backend"

            job = self.client.poll_next_job()
            if job:
                self._process_claimed_job(job)
        except Exception as exc:
            with self._lock:
                self.snapshot.backend_connected = False
                self.snapshot.last_message = f"Connection error: {exc}"

    def _process_claimed_job(self, job: dict) -> None:
        job_id = str(job["job_id"])
        claim_token = str(job["claim_token"])
        order_code = str(job["order_code"])

        # Local duplicate-print safeguard
        if job_id in self._processed_jobs:
            self.client.update_job_status(
                job_id=job_id,
                claim_token=claim_token,
                status_value=SpoolerOutcomeStatus.UNKNOWN.value,
                error_code="DUPLICATE_LOCAL_GUARD",
                error_message="Job already recorded in local desktop agent ledger; refused duplicate print.",
            )
            return

        target_printer = job.get("target_printer_name") or self.selected_printer_name
        if not target_printer:
            self.client.update_job_status(
                job_id=job_id,
                claim_token=claim_token,
                status_value=SpoolerOutcomeStatus.FAILED.value,
                error_code="NO_PRINTER_SELECTED",
                error_message="No printer is selected on the desktop agent.",
            )
            self._mark_job_processed_locally(job_id)
            return

        temp_pdf: Optional[Path] = self.config.temp_path / f"{order_code}_{job_id}.pdf"
        try:
            self.client.download_job_pdf(job_id, claim_token, temp_pdf)
            total_pages = validate_downloaded_pdf(temp_pdf, job["sha256_hash"])
            page_numbers = resolve_page_numbers(
                job["page_selection_type"], job.get("page_range"), total_pages
            )

            # Record locally BEFORE calling Windows Spooler StartDoc so a crash mid-print never duplicates
            self._mark_job_processed_locally(job_id)

            def on_progress(
                status_val: SpoolerOutcomeStatus,
                spool_id: Optional[int],
                note: Optional[str],
            ) -> None:
                try:
                    if status_val == SpoolerOutcomeStatus.SUBMITTED_TO_SPOOLER:
                        self.client.acknowledge_job(
                            job_id, claim_token, target_printer, spool_id, note
                        )
                    else:
                        self.client.update_job_status(
                            job_id,
                            claim_token,
                            status_val.value,
                            spooler_job_id=spool_id,
                            note=note,
                        )
                except Exception:
                    pass

            request = PrintJobRequest(
                job_id=job_id,
                order_code=order_code,
                pdf_path=str(temp_pdf),
                document_name=job["document_filename"],
                color_mode=job["color_mode"],
                copies=int(job["copies"]),
                paper_size=job["paper_size"],
                sides=job["sides"],
                page_numbers=page_numbers,
            )

            outcome: PrintJobOutcome = self.printer_provider.print_pdf(
                target_printer, request, on_progress=on_progress
            )

            self.client.update_job_status(
                job_id=job_id,
                claim_token=claim_token,
                status_value=outcome.status.value,
                spooler_job_id=outcome.spooler_job_id,
                error_code=outcome.error_code,
                error_message=outcome.error_message,
                note=outcome.note,
            )
            with self._lock:
                self.snapshot.last_message = (
                    f"Order {order_code}: {outcome.status.value}"
                    + (f" ({outcome.error_message})" if outcome.error_message else "")
                )
        except Exception as exc:
            self._mark_job_processed_locally(job_id)
            try:
                self.client.update_job_status(
                    job_id=job_id,
                    claim_token=claim_token,
                    status_value=SpoolerOutcomeStatus.FAILED.value,
                    error_code="AGENT_PROCESSING_ERROR",
                    error_message=str(exc),
                )
            except Exception:
                pass
            with self._lock:
                self.snapshot.last_message = f"Order {order_code} failed: {exc}"
        finally:
            cleanup_temp_file(temp_pdf)

    def send_test_print(self) -> PrintJobOutcome:
        if not self.selected_printer_name:
            return PrintJobOutcome(
                status=SpoolerOutcomeStatus.FAILED,
                error_code="NO_PRINTER_SELECTED",
                error_message="Please select a printer first.",
            )
        return self.printer_provider.print_test_page(self.selected_printer_name)

    def start(self) -> None:
        if self._worker_thread and self._worker_thread.is_alive():
            return
        self._stop_event.clear()
        with self._lock:
            self.snapshot.running = True
            self.snapshot.last_message = "Starting PrintMate Agent..."

        def _loop() -> None:
            while not self._stop_event.is_set():
                self.run_single_cycle()
                self._stop_event.wait(self.config.PRINTMATE_POLL_INTERVAL_SECONDS)
            with self._lock:
                self.snapshot.running = False
                self.snapshot.last_message = "Agent stopped"

        self._worker_thread = threading.Thread(target=_loop, name="PrintMateWorker", daemon=True)
        self._worker_thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._worker_thread and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=5.0)
        with self._lock:
            self.snapshot.running = False
            self.snapshot.last_message = "Agent stopped"
