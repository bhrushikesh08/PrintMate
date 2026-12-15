import hashlib
from pathlib import Path

import fitz
import httpx
import pytest

from agent.config import AgentConfig
from agent.service import PrintMateAgentService
from communication.client import BackendClient
from pdf.processor import cleanup_temp_file, resolve_page_numbers, validate_downloaded_pdf
from printing.base import (
    PrinterDeviceInfo,
    PrinterStatusEnum,
    PrintJobRequest,
    SpoolerOutcomeStatus,
)
from printing.mock_provider import MockPrinterProvider


def _create_pdf(path: Path, pages: int = 3) -> tuple[Path, str]:
    doc = fitz.open()
    for i in range(1, pages + 1):
        p = doc.new_page()
        p.insert_text((72, 100), f"Desktop Agent Test Page {i}")
    data = doc.tobytes()
    doc.close()
    path.write_bytes(data)
    return path, hashlib.sha256(data).hexdigest()


def test_pdf_validation_and_page_ranges(tmp_path: Path) -> None:
    pdf_path, sha = _create_pdf(tmp_path / "sample.pdf", pages=5)
    count = validate_downloaded_pdf(pdf_path, sha)
    assert count == 5
    assert resolve_page_numbers("ALL", None, count) == [1, 2, 3, 4, 5]
    assert resolve_page_numbers("CUSTOM", "1-3, 5", count) == [1, 2, 3, 5]

    with pytest.raises(ValueError, match="checksum mismatch"):
        validate_downloaded_pdf(pdf_path, "0" * 64)

    cleanup_temp_file(pdf_path)
    assert not pdf_path.exists()


def test_printer_discovery_and_unsupported_settings(tmp_path: Path) -> None:
    pdf_path, _ = _create_pdf(tmp_path / "doc.pdf", pages=2)
    provider = MockPrinterProvider(
        printers=[
            PrinterDeviceInfo(
                name="EPSON L3210",
                driver_name="EPSON L3210 Series",
                port_name="USB001",
                is_default=True,
                status=PrinterStatusEnum.CONNECTED,
                status_detail="Ready",
                supports_color=True,
                supports_duplex=False,
                supported_paper_sizes=["A4"],
            )
        ]
    )
    discovered = provider.list_printers()
    assert len(discovered) == 1
    assert discovered[0].supports_duplex is False

    # Requesting unsupported double-sided fails clearly instead of silently ignoring
    outcome = provider.print_pdf(
        "EPSON L3210",
        PrintJobRequest(
            job_id="j1",
            order_code="PM-1",
            pdf_path=str(pdf_path),
            document_name="doc.pdf",
            color_mode="BW",
            copies=1,
            paper_size="A4",
            sides="DOUBLE",
            page_numbers=[1, 2],
        ),
    )
    assert outcome.status == SpoolerOutcomeStatus.FAILED
    assert outcome.error_code == "UNSUPPORTED_DUPLEX"


def test_printer_offline_scenario(tmp_path: Path) -> None:
    pdf_path, _ = _create_pdf(tmp_path / "doc.pdf", pages=1)
    provider = MockPrinterProvider(
        printers=[
            PrinterDeviceInfo(
                name="EPSON L3250",
                status=PrinterStatusEnum.OFFLINE,
                status_detail="USB unplugged",
            )
        ]
    )
    outcome = provider.print_pdf(
        "EPSON L3250",
        PrintJobRequest(
            job_id="j2",
            order_code="PM-2",
            pdf_path=str(pdf_path),
            document_name="doc.pdf",
            color_mode="BW",
            copies=1,
            paper_size="A4",
            sides="SINGLE",
            page_numbers=[1],
        ),
    )
    assert outcome.status == SpoolerOutcomeStatus.FAILED
    assert outcome.error_code == "PRINTER_UNAVAILABLE"


def test_agent_cycle_with_mock_backend_and_duplicate_retry_safety(tmp_path: Path) -> None:
    pdf_path, pdf_sha = _create_pdf(tmp_path / "source.pdf", pages=2)
    pdf_bytes = pdf_path.read_bytes()

    reported_statuses: list[dict] = []
    poll_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal poll_count
        path = request.url.path
        if path.endswith("/agent/register"):
            return httpx.Response(
                200,
                json={
                    "agent_id": "agent-1",
                    "device_identifier": "pc-01",
                    "access_token": "tok-1",
                    "refresh_token": "ref-1",
                    "expires_in": 900,
                },
            )
        if path.endswith("/agent/printer/status"):
            return httpx.Response(200, json=[])
        if path.endswith("/agent/heartbeat"):
            return httpx.Response(
                200,
                json={
                    "agent_id": "agent-1",
                    "status": "ONLINE",
                    "server_time": "2026-12-14T12:00:00Z",
                    "queued_jobs_count": 1 if poll_count == 0 else 0,
                },
            )
        if path.endswith("/agent/jobs/next"):
            poll_count += 1
            # Even if backend erroneously returned the same job_id twice, local guard blocks duplicate!
            return httpx.Response(
                200,
                json={
                    "has_job": True,
                    "job": {
                        "job_id": "job-123",
                        "order_code": "PM-TEST-1",
                        "claim_token": "claim-abc",
                        "document_filename": "source.pdf",
                        "sha256_hash": pdf_sha,
                        "file_size_bytes": len(pdf_bytes),
                        "page_count": 2,
                        "download_url": "/api/agent/jobs/job-123/document",
                        "color_mode": "BW",
                        "copies": 1,
                        "paper_size": "A4",
                        "sides": "SINGLE",
                        "page_selection_type": "ALL",
                        "page_range": None,
                        "target_printer_name": "EPSON L3250 Series (Mock)",
                    },
                },
            )
        if path.endswith("/agent/jobs/job-123/document"):
            return httpx.Response(200, content=pdf_bytes)
        if path.endswith("/agent/jobs/job-123/acknowledge"):
            return httpx.Response(
                200,
                json={
                    "job_id": "job-123",
                    "job_status": "SUBMITTED_TO_SPOOLER",
                    "order_status": "SUBMITTED_TO_SPOOLER",
                    "message": "ok",
                },
            )
        if path.endswith("/agent/jobs/job-123/status"):
            import json

            reported_statuses.append(json.loads(request.content.decode()))
            return httpx.Response(
                200,
                json={
                    "job_id": "job-123",
                    "job_status": reported_statuses[-1]["status"],
                    "order_status": reported_statuses[-1]["status"],
                    "message": "ok",
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    config = AgentConfig(
        PRINTMATE_BACKEND_URL="http://mockserver/api",
        PRINTMATE_DEVICE_ID="pc-01",
        PRINTMATE_TEMP_DIR=str(tmp_path / "temp_jobs"),
        PRINTMATE_SECRET_FILE=str(tmp_path / ".agent_secret"),
    )
    client = BackendClient(config, http_client=httpx.Client(transport=transport))
    provider = MockPrinterProvider(simulate_outcome=SpoolerOutcomeStatus.UNKNOWN)
    service = PrintMateAgentService(config=config, client=client, printer_provider=provider)

    # Cycle 1: downloads, validates, submits to spooler, outcome UNKNOWN -> recorded, temp file cleaned
    service.run_single_cycle()
    assert service.snapshot.backend_connected is True
    assert len(provider.submitted_requests) == 1
    assert reported_statuses[-1]["status"] == "UNKNOWN"
    assert not (tmp_path / "temp_jobs" / "PM-TEST-1_job-123.pdf").exists()

    # Cycle 2: even if backend returns same job_id again, retry safety blocks duplicate physical print!
    service.run_single_cycle()
    assert len(provider.submitted_requests) == 1
    assert reported_statuses[-1]["error_code"] == "DUPLICATE_LOCAL_GUARD"


def test_agent_disconnection_handled_gracefully(tmp_path: Path) -> None:
    def failing_handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Backend unreachable")

    config = AgentConfig(
        PRINTMATE_BACKEND_URL="http://offline-host/api",
        PRINTMATE_DEVICE_ID="pc-02",
        PRINTMATE_TEMP_DIR=str(tmp_path / "temp_jobs"),
        PRINTMATE_SECRET_FILE=str(tmp_path / ".agent_secret"),
    )
    client = BackendClient(config, http_client=httpx.Client(transport=httpx.MockTransport(failing_handler)))
    provider = MockPrinterProvider()
    service = PrintMateAgentService(config=config, client=client, printer_provider=provider)

    service.run_single_cycle()
    assert service.snapshot.backend_connected is False
    assert "Connection error" in service.snapshot.last_message
