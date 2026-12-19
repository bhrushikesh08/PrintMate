import sys
from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import make_sample_pdf

# Allow importing desktop-agent modules for real cross-component integration testing
DESKTOP_AGENT_ROOT = Path(__file__).resolve().parents[2] / "desktop-agent"
if str(DESKTOP_AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_AGENT_ROOT))

from agent.config import AgentConfig  # noqa: E402
from agent.service import PrintMateAgentService  # noqa: E402
from communication.client import BackendClient  # noqa: E402
from printing.base import PrinterDeviceInfo, PrinterStatusEnum  # noqa: E402
from printing.mock_provider import MockPrinterProvider  # noqa: E402


def test_real_agent_service_end_to_end_with_fastapi_backend(
    client: TestClient, tmp_path: Path
) -> None:
    agent_cfg = AgentConfig(
        PRINTMATE_BACKEND_URL="http://testserver/api",
        PRINTMATE_AGENT_NAME="Mom-Shop-PC",
        PRINTMATE_DEVICE_ID="e2e-win-pc-01",
        PRINTMATE_BOOTSTRAP_SECRET="test-bootstrap-secret-123",
        PRINTMATE_TEMP_DIR=str(tmp_path / "agent_tmp"),
        PRINTMATE_SECRET_FILE=str(tmp_path / ".agent_secret"),
    )
    # Use FastAPI TestClient directly as the httpx.Client transport
    backend_client = BackendClient(agent_cfg, http_client=client)
    mock_printer = MockPrinterProvider(
        printers=[
            PrinterDeviceInfo(
                name="EPSON L3250 Series",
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
    )
    agent_service = PrintMateAgentService(
        config=agent_cfg, client=backend_client, printer_provider=mock_printer
    )

    # 1. Agent performs initial sync cycle -> registers & reports printer capabilities
    agent_service.run_single_cycle()
    assert agent_service.snapshot.backend_connected is True

    caps = client.get("/api/orders/printer-capabilities").json()
    assert caps["agent_online"] is True
    assert caps["printer_connected"] is True
    assert caps["printer_name"] == "EPSON L3250 Series"
    assert caps["supports_color"] is True
    assert caps["supports_duplex"] is False

    # 2. Customer submits an order
    pdf_bytes = make_sample_pdf(3, text_prefix="E2E Print")
    create_resp = client.post(
        "/api/orders",
        files={"file": ("e2e_doc.pdf", pdf_bytes, "application/pdf")},
        data={
            "customer_name": "Lakshmi",
            "color_mode": "COLOR",
            "copies": "2",
            "paper_size": "A4",
            "sides": "SINGLE",
            "page_selection_type": "CUSTOM",
            "page_range": "1,3",
        },
        headers={"Idempotency-Key": "e2e-idem-1"},
    )
    assert create_resp.status_code == 201
    order_code = create_resp.json()["order_code"]
    tracking_token = create_resp.json()["tracking_token"]

    # 3. Admin logs in, views page preview, and approves with Print Now
    login_resp = client.post(
        "/api/auth/login",
        json={"username_or_email": "admin", "password": "AdminPass123!"},
    )
    admin_headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}
    dash = client.get("/api/admin/dashboard", headers=admin_headers).json()
    order_id = dash["active_orders"][0]["id"]

    preview_img = client.get(
        f"/api/admin/orders/{order_id}/document/preview/2",
        headers=admin_headers,
    )
    assert preview_img.status_code == 200
    assert preview_img.headers["content-type"] == "image/png"

    client.post(
        f"/api/admin/orders/{order_id}/approve",
        headers=admin_headers,
        json={"start_print": True, "confirmed": True},
    )

    # 4. Agent runs one polling cycle -> downloads PDF, prints via MockPrinterProvider, cleans temp file
    agent_service.run_single_cycle()
    assert len(mock_printer.submitted_requests) == 1
    printed_req = mock_printer.submitted_requests[0]
    assert printed_req.order_code == order_code
    assert printed_req.copies == 2
    assert printed_req.color_mode == "COLOR"
    assert printed_req.page_numbers == [1, 3]
    assert list((tmp_path / "agent_tmp").glob("*.pdf")) == []

    # 5. Customer tracker and Admin dashboard both reflect SPOOLER_COMPLETED until operator closes
    track = client.get(f"/api/orders/{order_code}/status?token={tracking_token}").json()
    assert track["status"] == "SPOOLER_COMPLETED"

    dash_after = client.get("/api/admin/dashboard", headers=admin_headers).json()
    assert dash_after["counts"]["completed_orders"] == 0
    assert dash_after["counts"]["waiting_for_approval"] == 0
    assert any(o["order_code"] == order_code for o in dash_after["active_orders"])

    complete_resp = client.post(
        f"/api/admin/orders/{order_id}/complete",
        headers=admin_headers,
        json={},
    )
    assert complete_resp.status_code == 200
    assert complete_resp.json()["status"] == "COMPLETED"

    dash_closed = client.get("/api/admin/dashboard", headers=admin_headers).json()
    assert dash_closed["counts"]["completed_orders"] == 1
    assert not any(o["order_code"] == order_code for o in dash_closed["active_orders"])


def test_admin_order_rejection_flow(client: TestClient) -> None:
    pdf_bytes = make_sample_pdf(1)
    create_resp = client.post(
        "/api/orders",
        files={"file": ("blurry.pdf", pdf_bytes, "application/pdf")},
        data={"customer_name": "Kiran", "copies": "1"},
    )
    order_code = create_resp.json()["order_code"]
    token = create_resp.json()["tracking_token"]

    login_resp = client.post(
        "/api/auth/login",
        json={"username_or_email": "admin", "password": "AdminPass123!"},
    )
    admin_headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}
    order_id = client.get("/api/admin/dashboard", headers=admin_headers).json()["active_orders"][0]["id"]

    rej = client.post(
        f"/api/admin/orders/{order_id}/reject",
        headers=admin_headers,
        json={"reason": "Pages are blank"},
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "REJECTED"

    track = client.get(f"/api/orders/{order_code}/status?token={token}").json()
    assert track["status"] == "REJECTED"
    assert track["rejection_reason"] == "Pages are blank"
