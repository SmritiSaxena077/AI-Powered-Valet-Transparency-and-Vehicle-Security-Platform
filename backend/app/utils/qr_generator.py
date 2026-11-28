import qrcode
import io
import base64
from pathlib import Path

def generate_ticket_qr_base64(ticket_uuid: str, pin: str = "1234") -> str:
    """
    Generates a high-contrast QR code for digital valet tickets.
    Returns base64 data URL for instant frontend rendering.
    """
    qr_payload = f"https://valetai.com/ticket/{ticket_uuid}?pin={pin}"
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
