import urllib.parse
from datetime import datetime, timezone
from typing import Dict, Any, Optional
import requests
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import MessageDeliveryLog, ValetTicket
from app.services.notification_service import NotificationService


class MessagingService:
    """
    Configurable SMS and WhatsApp customer ticket delivery service.
    Uses Twilio credentials from environment variables when available;
    otherwise runs a development fallback that records the rendered ticket
    message and returns clickable SMS/WhatsApp launch URLs.
    """

    @staticmethod
    def normalize_phone(phone: str) -> str:
        raw = (phone or "").strip()
        cleaned = "".join(ch for ch in raw if ch.isdigit() or ch == "+")
        if cleaned and not cleaned.startswith("+"):
            # Default to +91 for 10-digit Indian numbers if no country code provided
            if len(cleaned) == 10:
                cleaned = f"+91{cleaned}"
            else:
                cleaned = f"+{cleaned}"
        return cleaned

    @staticmethod
    def build_ticket_url(ticket_uuid: str, override_base: Optional[str] = None) -> str:
        base = (override_base or settings.PUBLIC_BASE_URL or "").strip().rstrip("/")
        if not base:
            base = "https://ai-powered-valet-transparency-and.onrender.com"
        return f"{base}/ticket/{ticket_uuid}"

    @staticmethod
    def render_message(ticket: ValetTicket, ticket_url: str) -> str:
        plate = ticket.vehicle.license_plate if ticket.vehicle else "Vehicle"
        brand_model = (
            f"{ticket.vehicle.make} {ticket.vehicle.model}" if ticket.vehicle else "Valet Vehicle"
        )
        slot = ticket.parking_slot.slot_number if ticket.parking_slot else "Assigned"
        pin = ticket.pin_code or "----"
        template = settings.TICKET_MESSAGE_TEMPLATE
        return template.format(
            ticket_id=ticket.ticket_uuid,
            plate=plate,
            brand_model=brand_model,
            slot=slot,
            pin=pin,
            ticket_url=ticket_url,
            customer_name=ticket.customer_name or "Guest",
        )

    @staticmethod
    def send_digital_ticket(
        db: Session,
        ticket: ValetTicket,
        channel: str = "sms",
        recipient_phone: Optional[str] = None,
        base_url: Optional[str] = None,
        user_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        target_channel = channel.lower().strip()
        if target_channel not in ("sms", "whatsapp"):
            target_channel = "sms"

        phone = MessagingService.normalize_phone(recipient_phone or ticket.customer_phone or "")
        if not phone:
            raise ValueError("Customer phone number is required to send digital ticket.")

        ticket_url = MessagingService.build_ticket_url(ticket.ticket_uuid, override_base=base_url)
        message_body = MessagingService.render_message(ticket, ticket_url)

        encoded_body = urllib.parse.quote(message_body)
        wa_digits = phone.lstrip("+")
        wa_me_url = f"https://wa.me/{wa_digits}?text={encoded_body}"
        sms_uri = f"sms:{phone}?body={encoded_body}"

        has_twilio = bool(
            settings.TWILIO_ACCOUNT_SID
            and settings.TWILIO_AUTH_TOKEN
            and (
                (target_channel == "sms" and settings.TWILIO_SMS_FROM)
                or (target_channel == "whatsapp" and settings.TWILIO_WHATSAPP_FROM)
            )
        )

        provider = "dev_fallback"
        delivery_status = "simulated_dev"
        provider_msg_id = None
        error_message = None
        notice = (
            "Automatic server-side delivery requires TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, "
            "and sender number in environment configuration. Development fallback logged the message; "
            "you can also launch SMS/WhatsApp directly from the phone."
        )

        if has_twilio and settings.SMS_PROVIDER != "dev_fallback":
            try:
                endpoint = (
                    f"https://api.twilio.com/2010-04-01/Accounts/"
                    f"{settings.TWILIO_ACCOUNT_SID}/Messages.json"
                )
                from_addr = (
                    settings.TWILIO_WHATSAPP_FROM
                    if target_channel == "whatsapp"
                    else settings.TWILIO_SMS_FROM
                )
                to_addr = f"whatsapp:{phone}" if target_channel == "whatsapp" else phone
                if target_channel == "whatsapp" and not from_addr.startswith("whatsapp:"):
                    from_addr = f"whatsapp:{from_addr}"

                resp = requests.post(
                    endpoint,
                    auth=(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN),
                    data={"From": from_addr, "To": to_addr, "Body": message_body},
                    timeout=15,
                )
                if 200 <= resp.status_code < 300:
                    payload = resp.json()
                    provider = "twilio"
                    delivery_status = "sent"
                    provider_msg_id = payload.get("sid")
                    notice = f"Ticket delivered automatically via Twilio {target_channel.upper()}."
                else:
                    provider = "twilio"
                    delivery_status = "failed"
                    error_message = resp.text[:300]
                    notice = f"Twilio delivery error ({resp.status_code}); fallback link generated."
            except Exception as exc:
                provider = "twilio"
                delivery_status = "failed"
                error_message = str(exc)
                notice = f"Twilio request exception ({exc}); fallback link generated."

        log_row = MessageDeliveryLog(
            ticket_id=ticket.id,
            channel=target_channel,
            recipient_phone=phone,
            message_body=message_body,
            ticket_url=ticket_url,
            provider=provider,
            delivery_status=delivery_status,
            provider_message_id=provider_msg_id,
            error_message=error_message,
            created_at=datetime.now(timezone.utc),
        )
        db.add(log_row)
        ticket.ticket_delivery_status = f"{target_channel}_{delivery_status}"
        db.commit()

        NotificationService.log_activity(
            db,
            action=f"TICKET_{target_channel.upper()}_{delivery_status.upper()}",
            user_id=user_id,
            entity_type="valet_ticket",
            entity_id=ticket.id,
            details=f"Ticket {ticket.ticket_uuid} {target_channel.upper()} ({delivery_status}) to {phone}.",
        )

        return {
            "ticket_id": ticket.id,
            "ticket_uuid": ticket.ticket_uuid,
            "channel": target_channel,
            "recipient_phone": phone,
            "ticket_url": ticket_url,
            "message_body": message_body,
            "provider": provider,
            "delivery_status": delivery_status,
            "configured": has_twilio,
            "provider_notice": notice,
            "wa_me_url": wa_me_url,
            "sms_uri": sms_uri,
        }
