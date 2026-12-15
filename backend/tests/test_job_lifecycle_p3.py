from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.agent import AuditLog
from app.models.order import Order, PrintJob
from tests.conftest import make_sample_pdf


def _admin_headers(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/api/auth/login",
        json={"username_or_email": "admin", "password": "AdminPass123!"},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _setup_agent_and_queued_order(
    client: TestClient,
) -> tuple[dict[str, str], dict[str, str], str]:
    admin_hdrs = _admin_headers(client)
    reg = client.post(
        "/api/agent/register",
        json={
            "device_identifier": "p3-agent-01",
            "name": "Shop PC",
            "hostname": "SHOP",
            "bootstrap_secret": "test-bootstrap-secret-123",
        },
    ).json()
    agent_hdrs = {"Authorization": f"Bearer {reg['access_token']}"}

    client.post(
        "/api/agent/printer/status",
        headers=agent_hdrs,
        json={
            "printers": [
                {
                    "name": "EPSON L3250",
                    "is_selected": True,
                    "is_default": True,
                    "status": "CONNECTED",
                    "supports_color": False,
                    "supports_duplex": False,
                    "supported_paper_sizes": ["A4"],
                }
            ]
        },
    )

    pdf_bytes = make_sample_pdf(1)
    client.post(
        "/api/orders",
        files={"file": ("job.pdf", pdf_bytes, "application/pdf")},
        data={"customer_name": "Bala", "copies": "1"},
    )
    order_id = client.get("/api/admin/dashboard", headers=admin_hdrs).json()["active_orders"][0]["id"]
    client.post(
        f"/api/admin/orders/{order_id}/approve",
        headers=admin_hdrs,
        json={"start_print": True, "confirmed": True},
    )
    return admin_hdrs, agent_hdrs, order_id


def test_stale_claim_reclaimed_and_max_attempts_capped(
    client: TestClient, test_db_and_storage: Session
) -> None:
    admin_hdrs, agent_hdrs, order_id = _setup_agent_and_queued_order(client)

    # Attempt 1: agent claims job, then crashes before acknowledge
    c1 = client.get("/api/agent/jobs/next", headers=agent_hdrs).json()
    assert c1["has_job"] is True
    job_id = UUID(c1["job"]["job_id"])

    # While fresh, another poll gets nothing (no double claim)
    assert client.get("/api/agent/jobs/next", headers=agent_hdrs).json()["has_job"] is False

    # Age claimed_at past STALE_CLAIM_SECONDS (300s)
    job_row = test_db_and_storage.get(PrintJob, job_id)
    assert job_row is not None
    job_row.claimed_at = datetime.now(timezone.utc) - timedelta(seconds=360)
    test_db_and_storage.commit()

    # Attempt 2: stale claim is released and re-claimed
    c2 = client.get("/api/agent/jobs/next", headers=agent_hdrs).json()
    assert c2["has_job"] is True
    assert c2["job"]["job_id"] == str(job_id)

    test_db_and_storage.expire_all()
    job_row = test_db_and_storage.get(PrintJob, job_id)
    assert job_row is not None
    assert job_row.attempt_count == 2
    assert job_row.error_code == "STALE_CLAIM_RECLAIMED"

    # Attempt 3: age again and claim 3rd time
    job_row.claimed_at = datetime.now(timezone.utc) - timedelta(seconds=360)
    test_db_and_storage.commit()
    c3 = client.get("/api/agent/jobs/next", headers=agent_hdrs).json()
    assert c3["has_job"] is True

    # Age past 3rd attempt -> exceeds MAX_JOB_ATTEMPTS (3): job & order become FAILED, next poll returns none
    test_db_and_storage.expire_all()
    job_row = test_db_and_storage.get(PrintJob, job_id)
    assert job_row is not None
    assert job_row.attempt_count == 3
    job_row.claimed_at = datetime.now(timezone.utc) - timedelta(seconds=360)
    test_db_and_storage.commit()

    c4 = client.get("/api/agent/jobs/next", headers=agent_hdrs).json()
    assert c4["has_job"] is False

    test_db_and_storage.expire_all()
    job_row = test_db_and_storage.get(PrintJob, job_id)
    order_row = test_db_and_storage.get(Order, UUID(order_id))
    assert job_row is not None and job_row.status.value == "FAILED"
    assert job_row.error_code == "MAX_ATTEMPTS"
    assert order_row is not None and order_row.status.value == "FAILED"

    # Retry without spooler_job_id succeeds when confirmed=True
    assert (
        client.post(
            f"/api/admin/orders/{order_id}/retry",
            headers=admin_hdrs,
            json={"confirmed": False},
        ).status_code
        == 400
    )

    retry_resp = client.post(
        f"/api/admin/orders/{order_id}/retry",
        headers=admin_hdrs,
        json={"confirmed": True},
    )
    assert retry_resp.status_code == 200
    assert retry_resp.json()["status"] == "QUEUED"

    test_db_and_storage.expire_all()
    job_row = test_db_and_storage.get(PrintJob, job_id)
    assert job_row is not None
    assert job_row.attempt_count == 0
    assert job_row.status.value == "QUEUED"

    audit = test_db_and_storage.execute(
        select(AuditLog).where(AuditLog.action == "ORDER_RETRY_QUEUED")
    ).scalar_one_or_none()
    assert audit is not None

    # Now simulate failure AFTER spooler_job_id was captured -> retry must return 409
    c_retry = client.get("/api/agent/jobs/next", headers=agent_hdrs).json()["job"]
    client.post(
        f"/api/agent/jobs/{c_retry['job_id']}/status",
        headers=agent_hdrs,
        json={
            "claim_token": c_retry["claim_token"],
            "status": "UNKNOWN",
            "spooler_job_id": 77,
            "error_message": "Timeout waiting on spooler",
        },
    )
    blocked_retry = client.post(
        f"/api/admin/orders/{order_id}/retry",
        headers=admin_hdrs,
        json={"confirmed": True},
    )
    assert blocked_retry.status_code == 409
