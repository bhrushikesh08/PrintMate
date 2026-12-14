from fastapi.testclient import TestClient

from tests.conftest import make_sample_pdf


def _get_admin_headers(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/api/auth/login",
        json={"username_or_email": "admin", "password": "AdminPass123!"},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _register_agent(client: TestClient) -> tuple[dict[str, str], str]:
    reg = client.post(
        "/api/agent/register",
        json={
            "device_identifier": "test-win-pc-01",
            "name": "Test Shop PC",
            "hostname": "SHOP-PC",
            "os_version": "Windows 11",
            "agent_version": "1.0.0",
            "bootstrap_secret": "test-bootstrap-secret-123",
        },
    )
    assert reg.status_code == 200
    data = reg.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data["refresh_token"]


def test_full_order_approval_and_atomic_agent_printing(client: TestClient) -> None:
    admin_headers = _get_admin_headers(client)
    agent_headers, agent_refresh = _register_agent(client)

    # Agent reports Epson printer with color=True, duplex=False
    printer_resp = client.post(
        "/api/agent/printer/status",
        headers=agent_headers,
        json={
            "printers": [
                {
                    "name": "EPSON L3250 Series",
                    "driver_name": "EPSON L3250 Series",
                    "port_name": "USB001",
                    "is_selected": True,
                    "is_default": True,
                    "status": "CONNECTED",
                    "status_detail": "Ready",
                    "supports_color": True,
                    "supports_duplex": False,
                    "supported_paper_sizes": ["A4"],
                }
            ]
        },
    )
    assert printer_resp.status_code == 200

    # Public capabilities reflect detected printer truthfully
    caps = client.get("/api/orders/printer-capabilities").json()
    assert caps["printer_connected"] is True
    assert caps["supports_color"] is True
    assert caps["supports_duplex"] is False

    # Customer submits a Color, Single-sided order
    pdf_bytes = make_sample_pdf(2, text_prefix="Invoice")
    order_resp = client.post(
        "/api/orders",
        files={"file": ("invoice.pdf", pdf_bytes, "application/pdf")},
        data={
            "customer_name": "Anitha",
            "color_mode": "COLOR",
            "copies": "1",
            "paper_size": "A4",
            "sides": "SINGLE",
            "page_selection_type": "ALL",
        },
    )
    assert order_resp.status_code == 201
    order_code = order_resp.json()["order_code"]
    tracking_token = order_resp.json()["tracking_token"]

    # Before approval, agent must receive no jobs
    poll_empty = client.get("/api/agent/jobs/next", headers=agent_headers)
    assert poll_empty.status_code == 200
    assert poll_empty.json()["has_job"] is False

    # Mother views dashboard and gets order UUID
    dash = client.get("/api/admin/dashboard", headers=admin_headers).json()
    assert dash["printer_status"]["indicator"] == "PRINTER_CONNECTED"
    assert len(dash["active_orders"]) == 1
    order_id = dash["active_orders"][0]["id"]

    # Attempting Print Now without confirmation fails
    unconfirmed = client.post(
        f"/api/admin/orders/{order_id}/approve",
        headers=admin_headers,
        json={"start_print": True, "confirmed": False},
    )
    assert unconfirmed.status_code == 400

    # Mother clicks Print Now with confirmation
    approved = client.post(
        f"/api/admin/orders/{order_id}/approve",
        headers=admin_headers,
        json={"start_print": True, "confirmed": True},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "QUEUED"

    # Second Print Now attempt is blocked (duplicate protection)
    dup_print = client.post(
        f"/api/admin/orders/{order_id}/approve",
        headers=admin_headers,
        json={"start_print": True, "confirmed": True},
    )
    assert dup_print.status_code == 409

    # Agent claims the job atomically
    claim1 = client.get("/api/agent/jobs/next", headers=agent_headers).json()
    assert claim1["has_job"] is True
    job = claim1["job"]
    assert job["order_code"] == order_code

    # Second poll gets nothing (atomic claiming!)
    claim2 = client.get("/api/agent/jobs/next", headers=agent_headers).json()
    assert claim2["has_job"] is False

    # Unauthenticated download blocked; wrong claim token blocked; valid claim token succeeds
    assert client.get(f"/api/agent/jobs/{job['job_id']}/document").status_code == 401
    assert (
        client.get(
            f"/api/agent/jobs/{job['job_id']}/document",
            headers={**agent_headers, "X-Claim-Token": "wrong-token"},
        ).status_code
        == 403
    )
    dl = client.get(
        f"/api/agent/jobs/{job['job_id']}/document",
        headers={**agent_headers, "X-Claim-Token": job["claim_token"]},
    )
    assert dl.status_code == 200
    assert dl.content == pdf_bytes

    # Agent acknowledges and updates spooler states
    ack = client.post(
        f"/api/agent/jobs/{job['job_id']}/acknowledge",
        headers=agent_headers,
        json={"claim_token": job["claim_token"], "printer_name": "EPSON L3250 Series", "spooler_job_id": 42},
    )
    assert ack.status_code == 200
    assert ack.json()["order_status"] == "SUBMITTED_TO_SPOOLER"

    spooling = client.post(
        f"/api/agent/jobs/{job['job_id']}/status",
        headers=agent_headers,
        json={"claim_token": job["claim_token"], "status": "SPOOLING", "spooler_job_id": 42},
    )
    assert spooling.status_code == 200
    assert spooling.json()["order_status"] == "SPOOLING"

    completed = client.post(
        f"/api/agent/jobs/{job['job_id']}/status",
        headers=agent_headers,
        json={"claim_token": job["claim_token"], "status": "SPOOLER_COMPLETED", "spooler_job_id": 42},
    )
    assert completed.status_code == 200
    assert completed.json()["order_status"] == "SPOOLER_COMPLETED"

    # Customer tracking sees SPOOLER_COMPLETED
    track = client.get(f"/api/orders/{order_code}/status?token={tracking_token}").json()
    assert track["status"] == "SPOOLER_COMPLETED"

    # Agent token refresh works
    refreshed = client.post(
        "/api/agent/refresh",
        json={"device_identifier": "test-win-pc-01", "refresh_token": agent_refresh},
    )
    assert refreshed.status_code == 200
    assert refreshed.json()["access_token"]
