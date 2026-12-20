from PIL import Image

import app_net
from app_qr import build_qr_image, upload_url


def test_build_qr_image_returns_320_rgb_pil_image() -> None:
    img = build_qr_image("http://192.168.1.5:8000")
    assert isinstance(img, Image.Image)
    assert img.size == (320, 320)
    assert img.mode == "RGB"


def test_upload_url_uses_picked_lan_ip_and_falls_back_to_loopback(monkeypatch) -> None:
    monkeypatch.setattr(app_net, "pick_lan_ip", lambda: ("192.168.1.5", True))
    assert upload_url(8000) == "http://192.168.1.5:8000"

    monkeypatch.setattr(app_net, "pick_lan_ip", lambda: ("127.0.0.1", False))
    assert upload_url(8000) == "http://127.0.0.1:8000"
