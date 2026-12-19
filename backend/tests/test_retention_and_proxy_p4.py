from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import rate_limiter
from app.models.agent import AuditLog
from app.models.order import Document, Order
from app.services.retention_service import purge_documents
from tests.conftest import make_sample_pdf


def test_document_retention_purge_and_410_after_purge(
    client: TestClient, test_db_and_storage: Session
) -> None:
    # 1. Register agent & printer
    reg = client.post(
        "/api/agent/register",
        json={
            "device_identifier": "p4-agent-01",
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

    # 2. Customer uploads PDF
    pdf_bytes = make_sample_pdf(2, text_prefix="Retention Test")
    create_resp = client.post(
        "/api/orders",
        files={"file": ("retain.pdf", pdf_bytes, "application/pdf")},
        data={"customer_name": "Sita", "copies": "1"},
    )
    assert create_resp.status_code == 201
    order_code = create_resp.json()["order_code"]
    tracking_token = create_resp.json()["tracking_token"]

    # 3. Admin approves and prints
    login_resp = client.post(
        "/api/auth/login",
        json={"username_or_email": "admin", "password": "AdminPass123!"},
    )
    admin_hdrs = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}
    order_id = client.get("/api/admin/dashboard", headers=admin_hdrs).json()["active_orders"][0]["id"]

    client.post(
        f"/api/admin/orders/{order_id}/approve",
        headers=admin_hdrs,
        json={"start_print": True, "confirmed": True},
    )

    job = client.get("/api/agent/jobs/next", headers=agent_hdrs).json()["job"]
    dl_before = client.get(
        f"/api/agent/jobs/{job['job_id']}/document",
        headers={**agent_hdrs, "X-Claim-Token": job["claim_token"]},
    )
    assert dl_before.status_code == 200

    client.post(
        f"/api/agent/jobs/{job['job_id']}/status",
        headers=agent_hdrs,
        json={"claim_token": job["claim_token"], "status": "SPOOLER_COMPLETED", "spooler_job_id": 12},
    )
    client.post(
        f"/api/admin/orders/{order_id}/complete",
        headers=admin_hdrs,
        json={},
    )

    # Confirm file exists in storage before retention expires
    doc_row = test_db_and_storage.execute(
        select(Document).where(Document.order_id == UUID(order_id))
    ).scalar_one()
    storage_file = Path(get_settings().LOCAL_STORAGE_PATH) / doc_row.storage_key
    assert storage_file.exists()

    # Not purged yet while fresh
    assert purge_documents(test_db_and_storage) == 0
    assert storage_file.exists()

    # 4. Advance order updated_at past 24h retention and purge
    order_row = test_db_and_storage.get(Order, UUID(order_id))
    assert order_row is not None
    order_row.updated_at = datetime.now(timezone.utc) - timedelta(hours=25)
    test_db_and_storage.commit()

    purged = purge_documents(test_db_and_storage)
    assert purged == 1
    assert not storage_file.exists()

    test_db_and_storage.expire_all()
    doc_row = test_db_and_storage.execute(
        select(Document).where(Document.order_id == UUID(order_id))
    ).scalar_one()
    assert doc_row.purged_at is not None

    audit = test_db_and_storage.execute(
        select(AuditLog).where(AuditLog.action == "DOCUMENT_PURGED")
    ).scalar_one_or_none()
    assert audit is not None

    # Order row still lists in completed history
    completed_list = client.get(
        "/api/admin/orders?scope=completed", headers=admin_hdrs
    ).json()
    assert any(o["order_code"] == order_code for o in completed_list)

    # Preview, PDF, and download return 410 once purged
    assert (
        client.get(
            f"/api/admin/orders/{order_id}/document/preview/1", headers=admin_hdrs
        ).status_code
        == 410
    )
    assert (
        client.get(
            f"/api/admin/orders/{order_id}/document/pdf", headers=admin_hdrs
        ).status_code
        == 410
    )
    assert (
        client.get(
            f"/api/orders/{order_code}/preview/page/1?token={tracking_token}"
        ).status_code
        == 410
    )
    assert (
        client.get(
            f"/api/agent/jobs/{job['job_id']}/document",
            headers={**agent_hdrs, "X-Claim-Token": job["claim_token"]},
        ).status_code
        == 410
    )


def test_cookie_auth_without_cookie_returns_401(client: TestClient) -> None:
    resp = client.post("/api/auth/refresh")
    assert resp.status_code == 401


def test_rate_limit_proxy_headers_flag(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    rate_limiter.reset()
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_LOGIN_PER_MINUTE", "2")
    monkeypatch.setenv("TRUST_PROXY_HEADERS", "false")
    get_settings.cache_clear()

    try:
        # With TRUST_PROXY_HEADERS=false, distinct X-Forwarded-For headers share the same socket bucket
        for idx in range(2):
            r = client.post(
                "/api/auth/login",
                json={"username_or_email": "admin", "password": "wrong"},
                headers={"X-Forwarded-For": f"203.0.113.{idx + 1}"},
            )
            assert r.status_code == 401

        r_blocked = client.post(
            "/api/auth/login",
            json={"username_or_email": "admin", "password": "wrong"},
            headers={"X-Forwarded-For": "203.0.113.99"},
        )
        assert r_blocked.status_code == 429

        # With TRUST_PROXY_HEADERS=true, different X-Forwarded-For first hops have separate buckets
        rate_limiter.reset()
        monkeypatch.setenv("TRUST_PROXY_HEADERS", "true")
        get_settings.cache_clear()

        for ip in ("198.51.100.1, 10.0.0.1", "198.51.100.2, 10.0.0.1", "198.51.100.3, 10.0.0.1"):
            r_ok = client.post(
                "/api/auth/login",
                json={"username_or_email": "admin", "password": "wrong"},
                headers={"X-Forwarded-For": ip},
            )
            assert r_ok.status_code == 401
    finally:
        rate_limiter.reset()
        monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
        monkeypatch.setenv("TRUST_PROXY_HEADERS", "false")
        get_settings.cache_clear()
