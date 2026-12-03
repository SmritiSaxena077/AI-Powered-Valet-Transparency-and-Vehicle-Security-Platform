import qrcode
import io
import base64
from pathlib import Path

def generate_ticket_qr_base64(qr_payload_or_token: str, legacy_pin: str = "") -> str:
    """
    Generates a high-contrast QR code encoding ONLY a secure tokenized ticket URL.
    Never embeds OTPs, static PINs, or sensitive customer information.
    """
    raw = (qr_payload_or_token or "").strip()
    if raw.startswith("http://") or raw.startswith("https://"):
        qr_payload = raw
    else:
        qr_payload = f"https://ai-powered-valet-transparency-and.onrender.com/ticket/{raw}"

    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=3,
    )
    qr.add_data(qr_payload)
    qr.make(fit=True)

    img = qr.make_image(fill_color="#00F2FE", back_color="#0B0F19")
    buffered = io.BytesIO()
    img.save(buffered, format="PNG")
    img_str = base64.b64encode(buffered.getvalue()).decode("utf-8")
    return f"data:image/png;base64,{img_str}"

def save_ticket_qr_file(ticket_uuid: str, output_dir: str = "static/tickets") -> str:
    """Saves QR code image to disk and returns the relative static path."""
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    qr_payload = f"https://valetai.com/ticket/{ticket_uuid}"
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(qr_payload)
    qr.make(fit=True)

    img = qr.make_image(fill_color="#00F2FE", back_color="#0B0F19")
    filename = f"qr_{ticket_uuid}.png"
    file_path = Path(output_dir) / filename
    img.save(str(file_path))
    return f"/{output_dir}/{filename}"
