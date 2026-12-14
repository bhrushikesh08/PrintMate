from fastapi.testclient import TestClient

from tests.conftest import make_sample_pdf


def test_pdf_validation_rejects_non_pdf(client: TestClient) -> None:
    resp = client.post(
        "/api/orders/inspect",
        files={"file": ("malware.exe", b"MZ\x90\x00not a pdf", "application/octet-stream")},
    )
    assert resp.status_code == 400
    assert "valid PDF" in resp.json()["detail"]

    # Spoofed .pdf extension with non-PDF bytes
    resp2 = client.post(
        "/api/orders/inspect",
        files={"file": ("fake.pdf", b"hello plain text", "application/pdf")},
    )
    assert resp2.status_code == 400


def test_inspect_and_submit_order_and_track(client: TestClient) -> None:
    pdf_bytes = make_sample_pdf(num_pages=4)

    inspect_resp = client.post(
        "/api/orders/inspect",
        files={"file": ("notes.pdf", pdf_bytes, "application/pdf")},
    )
    assert inspect_resp.status_code == 200
    assert inspect_resp.json()["page_count"] == 4
    assert inspect_resp.json()["is_valid_pdf"] is True

    # Double-sided must fail when no printer has reported duplex capability
    bad_duplex = client.post(
        "/api/orders",
        files={"file": ("notes.pdf", pdf_bytes, "application/pdf")},
        data={
            "customer_name": "Ravi",
            "color_mode": "BW",
            "copies": "2",
            "paper_size": "A4",
            "sides": "DOUBLE",
            "page_selection_type": "ALL",
        },
    )
    assert bad_duplex.status_code == 400
    assert "Double-sided" in bad_duplex.json()["detail"]

    # Valid order with idempotency key
    create_resp = client.post(
        "/api/orders",
        files={"file": ("notes.pdf", pdf_bytes, "application/pdf")},
        data={
            "customer_name": "Ravi Kumar",
            "customer_phone": "9876543210",
            "color_mode": "BW",
            "copies": "2",
            "paper_size": "A4",
            "sides": "SINGLE",
            "page_selection_type": "CUSTOM",
            "page_range": "1-3",
        },
        headers={"Idempotency-Key": "order-req-001"},
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["status"] == "READY_FOR_APPROVAL"
    assert created["page_count"] == 4
    assert created["print_settings"]["estimated_sheets"] == 6  # 3 pages * 2 copies
    order_code = created["order_code"]
    token = created["tracking_token"]

    # Duplicate idempotency key is rejected
    dup_resp = client.post(
        "/api/orders",
        files={"file": ("notes.pdf", pdf_bytes, "application/pdf")},
        data={"customer_name": "Ravi Kumar", "copies": "2"},
        headers={"Idempotency-Key": "order-req-001"},
    )
    assert dup_resp.status_code == 409

    # Tracking without token fails
    no_tok = client.get(f"/api/orders/{order_code}/status")
    assert no_tok.status_code == 401

    # Tracking with valid token works and omits internal IDs
    track_resp = client.get(f"/api/orders/{order_code}/status?token={token}")
    assert track_resp.status_code == 200
    status_body = track_resp.json()
    assert status_body["order_code"] == order_code
    assert "id" not in status_body
    assert len(status_body["status_history"]) == 3

    # Preview page image works with valid token
    preview_resp = client.get(f"/api/orders/{order_code}/preview/page/1?token={token}")
    assert preview_resp.status_code == 200
    assert preview_resp.headers["content-type"] == "image/png"
