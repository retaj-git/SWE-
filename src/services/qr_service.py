import base64
import io
import uuid
import qrcode


def generate_qr_payload(event_id: int, user_id: int) -> str:
    """Generate a unique, tamper-resistant QR payload string (FR-07 / FR-09)."""
    token = uuid.uuid4().hex[:16].upper()
    return f"ZCHUB-EVT{event_id}-USR{user_id}-{token}"


def generate_qr_image_bytes(payload: str) -> bytes:
    """Render a QR code payload as PNG bytes using the qrcode library."""
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()


def generate_qr_data_uri(payload: str) -> str:
    """Return a base64-encoded PNG data URI suitable for inline HTML <img> rendering."""
    encoded = base64.b64encode(generate_qr_image_bytes(payload)).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def is_valid_payload_format(payload: str) -> bool:
    """Quick structural validation before querying the database (FR-09)."""
    if not payload or not isinstance(payload, str):
        return False
    parts = payload.strip().split("-")
    return (
        len(parts) == 4
        and parts[0] == "ZCHUB"
        and parts[1].startswith("EVT")
        and parts[2].startswith("USR")
        and len(parts[3]) >= 8
    )
