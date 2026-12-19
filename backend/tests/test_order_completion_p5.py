from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.agent import AuditLog
from app.models.enums import ActorType, OrderStatus
from app.models.order import Order, OrderStatusHistory
from tests.conftest import make_sample_pdf


def _admin_headers(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/api/auth/login",
        json={"username_or_email": "admin", "password": "AdminPass123!"},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _register_agent_with_printer(client: TestClient) -> dict[str, str]:
    reg = client.post(
        "/api/agent/register",
        json={
            "device_identifier": "p5-agent-01",
            "name": "Shop PC",
            "hostname": "SHOP",
            "bootstrap_secret": "test-bootstrap-secret-123",
        },
    )
    assert reg.status_code == 200
    agent_hdrs = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    printer_resp = client.post(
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
    assert printer_resp.status_code == 200
    return agent_hdrs


def _create_queued_order(
    client: TestClient, admin_hdrs: dict[str, str], filename: str = "doc.pdf"
) -> tuple[str, str, str]:
    pdf_bytes = make_sample_pdf(1)
    create_resp = client.post(
        "/api/orders",
        files={"file": (filename, pdf_bytes, "application/pdf")},
        data={"customer_name": "Sunitha Customer", "copies": "1"},
    )
    assert create_resp.status_code == 201
    order_code = create_resp.json()["order_code"]
    tracking_token = create_resp.json()["tracking_token"]

    active = client.get("/api/admin/dashboard", headers=admin_hdrs).json()["active_orders"]
    order_id = next(o["id"] for o in active if o["order_code"] == order_code)

    app_resp = client.post(
        f"/api/admin/orders/{order_id}/approve",
        headers=admin_hdrs,
        json={"start_print": True, "confirmed": True},
    )
    assert app_resp.status_code == 200
    return order_id, order_code, tracking_token


def _drive_to_spooler_completed(
    client: TestClient, agent_hdrs: dict[str, str], target_status: str = "SPOOLER_COMPLETED"
) -> None:
    job = client.get("/api/agent/jobs/next", headers=agent_hdrs).json()["job"]
    assert job is not None
    ack = client.post(
        f"/api/agent/jobs/{job['job_id']}/acknowledge",
        headers=agent_hdrs,
        json={"claim_token": job["claim_token"], "printer_name": "EPSON L3250"},
    )
    assert ack.status_code == 200
    rep = client.post(
        f"/api/agent/jobs/{job['job_id']}/status",
        headers=agent_hdrs,
        json={"claim_token": job["claim_token"], "status": target_status},
    )
    assert rep.status_code == 200


def test_complete_after_spooler_completed_and_full_lifecycle(
    client: TestClient, test_db_and_storage: Session
) -> None:
    admin_hdrs = _admin_headers(client)
    agent_hdrs = _register_agent_with_printer(client)
    order_id, order_code, tracking_token = _create_queued_order(client, admin_hdrs, "handover.pdf")

    _drive_to_spooler_completed(client, agent_hdrs, "SPOOLER_COMPLETED")

    # 8. While SPOOLER_COMPLETED and not yet closed, order still appears in active_orders
    dash_before = client.get("/api/admin/dashboard", headers=admin_hdrs).json()
    assert any(o["order_code"] == order_code for o in dash_before["active_orders"])
    assert dash_before["counts"]["completed_orders"] == 0

    # 1. Mark as Completed
    complete_resp = client.post(
        f"/api/admin/orders/{order_id}/complete",
        headers=admin_hdrs,
        json={"note": "Picked up at counter"},
    )
    assert complete_resp.status_code == 200
    body = complete_resp.json()
    assert body["status"] == "COMPLETED"
    assert body["delivered_at"] is not None

    test_db_and_storage.expire_all()
    order_row = test_db_and_storage.get(Order, UUID(order_id))
    assert order_row is not None
    assert order_row.delivered_at is not None
    assert order_row.delivered_by_user_id is not None

    completed_hist = test_db_and_storage.execute(
        select(OrderStatusHistory).where(
            OrderStatusHistory.order_id == UUID(order_id),
            OrderStatusHistory.to_status == OrderStatus.COMPLETED,
        )
    ).scalars().all()
    assert len(completed_hist) == 1
    assert completed_hist[0].changed_by_type == ActorType.ADMIN

    audit = test_db_and_storage.execute(
        select(AuditLog).where(
            AuditLog.action == "ORDER_MARKED_COMPLETED",
            AuditLog.resource_id == order_code,
        )
    ).scalar_one_or_none()
    assert audit is not None

    # 3. Second POST /complete -> 409 and still only one COMPLETED history row
    dup_resp = client.post(
        f"/api/admin/orders/{order_id}/complete",
        headers=admin_hdrs,
        json={},
    )
    assert dup_resp.status_code == 409
    assert "already marked completed" in dup_resp.json()["detail"].lower()

    completed_hist_after = test_db_and_storage.execute(
        select(OrderStatusHistory).where(
            OrderStatusHistory.order_id == UUID(order_id),
            OrderStatusHistory.to_status == OrderStatus.COMPLETED,
        )
    ).scalars().all()
    assert len(completed_hist_after) == 1

    # 5. Cannot re-approve or retry a COMPLETED order
    assert (
        client.post(
            f"/api/admin/orders/{order_id}/approve",
            headers=admin_hdrs,
            json={"start_print": True, "confirmed": True},
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/admin/orders/{order_id}/retry",
            headers=admin_hdrs,
            json={"confirmed": True},
        ).status_code
        == 409
    )

    # 6. Appears in scope=completed, counted in completed_orders, absent from active_orders
    completed_list = client.get(
        "/api/admin/orders?scope=completed", headers=admin_hdrs
    ).json()
    assert any(o["order_code"] == order_code for o in completed_list)

    dash_after = client.get("/api/admin/dashboard", headers=admin_hdrs).json()
    assert dash_after["counts"]["completed_orders"] == 1
    assert not any(o["order_code"] == order_code for o in dash_after["active_orders"])

    # 7. Customer tracking status still 200 with COMPLETED and delivered_at
    track_resp = client.get(f"/api/orders/{order_code}/status?token={tracking_token}")
    assert track_resp.status_code == 200
    track_body = track_resp.json()
    assert track_body["status"] == "COMPLETED"
    assert track_body["delivered_at"] is not None


def test_complete_guards_and_auth(client: TestClient) -> None:
    admin_hdrs = _admin_headers(client)
    agent_hdrs = _register_agent_with_printer(client)
    order_id, _, _ = _create_queued_order(client, admin_hdrs, "queued_only.pdf")

    # 9. Without admin token -> 401/403
    no_auth = client.post(f"/api/admin/orders/{order_id}/complete", json={})
    assert no_auth.status_code in (401, 403)

    # 2. POST /complete on a QUEUED order -> 409 and status unchanged
    queued_resp = client.post(
        f"/api/admin/orders/{order_id}/complete",
        headers=admin_hdrs,
        json={},
    )
    assert queued_resp.status_code == 409
    detail_resp = client.get(f"/api/admin/orders/{order_id}", headers=admin_hdrs)
    assert detail_resp.json()["status"] == "QUEUED"

    # 4. POST /complete on a FAILED order -> 200
    _drive_to_spooler_completed(client, agent_hdrs, "FAILED")
    failed_complete = client.post(
        f"/api/admin/orders/{order_id}/complete",
        headers=admin_hdrs,
        json={"note": "Paper printed despite agent error"},
    )
    assert failed_complete.status_code == 200
    assert failed_complete.json()["status"] == "COMPLETED"
