import base64
import io
import uuid


def generate_qr_payload(event_id: int, user_id: int) -> str:
    """Generate a unique, tamper-resistant QR payload string (FR-07)."""
    token = uuid.uuid4().hex[:16].upper()
    return f"ZCHUB-EVT{event_id}-USR{user_id}-{token}"


def parse_qr_payload(payload: str):
    """Parse payload format ZCHUB-EVT<event_id>-USR<user_id>-<token> if valid."""
    if not payload or not isinstance(payload, str):
        return None
    parts = payload.strip().split("-")
    if len(parts) != 4 or parts[0] != "ZCHUB":
        return None
    if not parts[1].startswith("EVT") or not parts[2].startswith("USR"):
        return None
    try:
        return {
            "event_id": int(parts[1][3:]),
            "user_id": int(parts[2][3:]),
            "token": parts[3],
        }
    except ValueError:
        return None


def generate_qr_data_uri(payload: str):
    """Render a QR code PNG as a base64 data URI when qrcode/Pillow is available."""
    try:
        import qrcode

        qr = qrcode.QRCode(version=1, box_size=6, border=2)
        qr.add_data(payload)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        encoded = base64.b64encode(buf.getvalue()).decode("ascii")
        return f"data:image/png;base64,{encoded}"
    except Exception:
        return None