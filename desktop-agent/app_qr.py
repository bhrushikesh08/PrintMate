import app_net
import qrcode
import qrcode.constants
from PIL import Image
from qrcode.image.pil import PilImage


def upload_url(port: int) -> str:
    result = app_net.pick_lan_ip()
    ip = result[0] if isinstance(result, tuple) else result
    if not ip:
        ip = "127.0.0.1"
    return f"http://{ip}:{port}"


def build_qr_image(url: str, size: int = 320) -> Image.Image:
    qr = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    qr.add_data(url)
    qr.make(fit=True)
    rendered = qr.make_image(image_factory=PilImage)
    pil_img = rendered.get_image() if hasattr(rendered, "get_image") else rendered
    return pil_img.convert("RGB").resize((size, size), Image.NEAREST)
