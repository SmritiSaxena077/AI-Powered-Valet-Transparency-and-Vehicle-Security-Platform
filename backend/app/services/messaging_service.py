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
    Configurable SMS and WhatsApp customer messaging service (digital tickets & handover OTPs).
    Uses Twilio credentials when configured; otherwise records fallback status honestly.
    """

    @staticmethod
    def normalize_phone(phone: str) -> str:
        raw = (phone or "").strip()
        cleaned = "".join(ch for ch in raw if ch.isdigit() or ch == "+")
        if cleaned and not cleaned.startswith("+"):
            if len(cleaned) == 10:
                cleaned = f"+91{cleaned}"
            else:
                cleaned = f"+{cleaned}"
        return cleaned

    @staticmethod
    def build_ticket_url(ticket: ValetTicket, override_base: Optional[str] = None) -> str:
        base = (override_base or settings.PUBLIC_BASE_URL or "").strip().rstrip("/")
        if not base:
            base = "https://ai-powered-valet-transparency-and.onrender.com"
        token = ticket.public_access_token or ticket.ticket_uuid
        return f"{base}/ticket/{token}"

    @staticmethod
    def render_message(ticket: ValetTicket, ticket_url: str) -> str:
        plate = ticket.vehicle.license_plate if ticket.vehicle else "Vehicle"
        brand_model = (
            f"{ticket.vehicle.make} {ticket.vehicle.model}" if ticket.vehicle else "Valet Vehicle"
        )
        slot = ticket.parking_slot.slot_number if ticket.parking_slot else "Assigned"
        template = settings.TICKET_MESSAGE_TEMPLATE
        return template.format(
            ticket_id=ticket.ticket_uuid,
            plate=plate,
            brand_model=brand_model,
            slot=slot,
            pin="OTP-At-Handover",
            ticket_url=ticket_url,
            customer_name=ticket.customer_name or "Guest",
        )

    @staticmethod
    def _dispatch_twilio(target_channel: str, phone: str, body: str) -> Dict[str, Any]:
        has_twilio = bool(
            settings.TWILIO_ACCOUNT_SID
            and settings.TWILIO_AUTH_TOKEN
            and (
                (target_channel == "sms" and settings.TWILIO_SMS_FROM)
                or (target_channel == "whatsapp" and settings.TWILIO_WHATSAPP_FROM)
            )
        )
        if not has_twilio or settings.SMS_PROVIDER == "dev_fallback":
            return {
                "configured": False,
                "provider": "unconfigured" if not has_twilio else "dev_fallback",
                "delivery_status": "gateway_not_configured" if not has_twilio else "simulated_dev",
                "provider_msg_id": None,
                "error_message": None if has_twilio else "Twilio SMS/WhatsApp credentials are not configured.",
            }

        endpoint = (
            f"https://api.twilio.com/2010-04-01/Accounts/"
            f"{settings.TWILIO_ACCOUNT_SID}/Messages.json"
        )
        from_addr = (
            settings.TWILIO_WHATSAPP_FROM if target_channel == "whatsapp" else settings.TWILIO_SMS_FROM
        )
        to_addr = f"whatsapp:{phone}" if target_channel == "whatsapp" else phone
        if target_channel == "whatsapp" and not from_addr.startswith("whatsapp:"):
            from_addr = f"whatsapp:{from_addr}"

        try:
            resp = requests.post(
                endpoint,
                auth=(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN),
                data={"From": from_addr, "To": to_addr, "Body": body},
                timeout=15,
            )
            if 200 <= resp.status_code < 300:
                payload = resp.json()
                return {
                    "configured": True,
                    "provider": "twilio",
                    "delivery_status": "sent",
                    "provider_msg_id": payload.get("sid"),
                    "error_message": None,
                }
            return {
                "configured": True,
                "provider": "twilio",
                "delivery_status": "failed",
                "provider_msg_id": None,
                "error_message": resp.text[:300],
            }
        except Exception as exc:
            return {
                "configured": True,
                "provider": "twilio",
                "delivery_status": "failed",
                "provider_msg_id": None,
                "error_message": str(exc),
            }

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

        ticket_url = MessagingService.build_ticket_url(ticket, override_base=base_url)
        message_body = MessagingService.render_message(ticket, ticket_url)

        encoded_body = urllib.parse.quote(message_body)
        wa_digits = phone.lstrip("+")
        wa_me_url = f"https://wa.me/{wa_digits}?text={encoded_body}"
        sms_uri = f"sms:{phone}?body={encoded_body}"

        res = MessagingService._dispatch_twilio(target_channel, phone, message_body)
        if res["delivery_status"] == "sent":
            notice = f"Ticket delivered automatically via Twilio {target_channel.upper()}."
        elif res["error_message"]:
            notice = f"{res['error_message']} Use Phone SMS/WhatsApp launcher below to share directly."
        else:
            notice = "SMS/WhatsApp launcher prepared for staff device."

        log_row = MessageDeliveryLog(
            ticket_id=ticket.id,
            channel=target_channel,
            recipient_phone=phone,
            message_body=message_body,
            ticket_url=ticket_url,
            provider=res["provider"],
            delivery_status=res["delivery_status"],
            provider_message_id=res["provider_msg_id"],
            error_message=res["error_message"],
            created_at=datetime.now(timezone.utc),
        )
        db.add(log_row)
        ticket.ticket_delivery_status = f"{target_channel}_{res['delivery_status']}"
        db.commit()

        NotificationService.log_activity(
            db,
            action=f"TICKET_{target_channel.upper()}_{res['delivery_status'].upper()}",
            user_id=user_id,
            entity_type="valet_ticket",
            entity_id=ticket.id,
            details=f"Ticket {ticket.ticket_uuid} {target_channel.upper()} ({res['delivery_status']}) to {phone}.",
        )

        return {
            "ticket_id": ticket.id,
            "ticket_uuid": ticket.ticket_uuid,
            "channel": target_channel,
            "recipient_phone": phone,
            "ticket_url": ticket_url,
            "message_body": message_body,
            "provider": res["provider"],
            "delivery_status": res["delivery_status"],
            "configured": res["configured"],
            "provider_notice": notice,
            "wa_me_url": wa_me_url,
            "sms_uri": sms_uri,
        }

    @staticmethod
    def send_otp_message(
        db: Session,
        ticket: ValetTicket,
        otp_code: str,
        channel: str = "sms",
        user_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Dispatches handover OTP to customer's registered phone; never stores OTP in logs."""
        target_channel = "whatsapp" if channel.lower().strip() == "whatsapp" else "sms"
        phone = MessagingService.normalize_phone(ticket.customer_phone or "")
        if not phone:
            return {
                "configured": False,
                "provider": "none",
                "delivery_status": "missing_phone",
                "error_message": "Customer phone number missing.",
            }

        plate = ticket.vehicle.license_plate if ticket.vehicle else ticket.ticket_uuid
        body = (
            f"AI Valet Pro Security OTP for vehicle {plate} ({ticket.ticket_uuid}): {otp_code}. "
            f"Valid for {settings.OTP_EXPIRY_MINUTES} minutes. Share ONLY with authorized valet staff at handover."
        )
        res = MessagingService._dispatch_twilio(target_channel, phone, body)
        masked_body = f"OTP dispatch ({len(otp_code)} digits) for {plate} via {target_channel.upper()}"

        db.add(MessageDeliveryLog(
            ticket_id=ticket.id,
            channel=target_channel,
            recipient_phone=phone,
            message_body=masked_body,
            ticket_url=MessagingService.build_ticket_url(ticket),
            provider=res["provider"],
            delivery_status=res["delivery_status"],
            provider_message_id=res["provider_msg_id"],
            error_message=res["error_message"],
            created_at=datetime.now(timezone.utc),
        ))
        db.commit()

        NotificationService.log_activity(
            db,
            action=f"HANDOVER_OTP_{res['delivery_status'].upper()}",
            user_id=user_id,
            entity_type="valet_ticket",
            entity_id=ticket.id,
            details=f"Handover OTP dispatched for {plate} to {phone} (status={res['delivery_status']}).",
        )
        return res
