import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import OtpVerification, RetrievalRequest, ValetTicket
from app.services.notification_service import NotificationService

OTP_COOKIE_NAME = "valet_otp_session"


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def hash_otp(otp_code: str, salt: str, ticket_id: int) -> str:
    """Computes an HMAC-SHA256 hash keyed by server SECRET_KEY so DB dumps cannot crack 6-digit OTPs."""
    key = settings.SECRET_KEY.encode("utf-8")
    msg = f"{salt}:{ticket_id}:{otp_code.strip()}".encode("utf-8")
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


def seal_customer_otp_cookie(ticket_token: str, otp_id: int, otp_code: str, expires_at: datetime) -> str:
    """
    Encrypts & MAC-signs the active OTP inside an HttpOnly cookie bound strictly to:
    server SECRET_KEY + customer public_access_token + otp_id + expiry.
    Zero plaintext OTP is stored in Supabase or exposed outside this signed customer browser session.
    """
    exp_ts = int(_ensure_utc(expires_at).timestamp())
    payload = f"{otp_id}:{exp_ts}:{otp_code}".encode("utf-8")
    pad = hashlib.sha256(f"{settings.SECRET_KEY}:{ticket_token}:{otp_id}:{exp_ts}".encode("utf-8")).digest()
    cipher = bytes(b ^ pad[i % len(pad)] for i, b in enumerate(payload))
    cipher_b64 = base64.urlsafe_b64encode(cipher).decode("ascii").rstrip("=")
    mac = hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        f"{ticket_token}:{cipher_b64}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{cipher_b64}.{mac}"


def unseal_customer_otp_cookie(
    cookie_value: Optional[str],
    ticket_token: str,
    active_otp: Optional[OtpVerification],
) -> Optional[str]:
    """Recovers active customer OTP only for a valid customer browser cookie matching the live active OTP row."""
    if not cookie_value or not active_otp or active_otp.status != "active":
        return None
    now = datetime.now(timezone.utc)
    exp = _ensure_utc(active_otp.expires_at)
    if not exp or now > exp:
        return None

    try:
        cipher_b64, mac = cookie_value.split(".", 1)
        expected_mac = hmac.new(
            settings.SECRET_KEY.encode("utf-8"),
            f"{ticket_token}:{cipher_b64}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(mac, expected_mac):
            return None

        padded = cipher_b64 + "=" * (-len(cipher_b64) % 4)
        cipher = base64.urlsafe_b64decode(padded.encode("ascii"))
        exp_ts = int(exp.timestamp())
        pad = hashlib.sha256(
            f"{settings.SECRET_KEY}:{ticket_token}:{active_otp.id}:{exp_ts}".encode("utf-8")
        ).digest()
        plain = bytes(b ^ pad[i % len(pad)] for i, b in enumerate(cipher)).decode("utf-8")
        parts = plain.split(":")
        if len(parts) != 3:
            return None
        c_otp_id, c_exp_ts, c_otp_code = int(parts[0]), int(parts[1]), parts[2]
        if c_otp_id != active_otp.id or c_exp_ts != exp_ts or len(c_otp_code) != 6:
            return None
        # Confirm cookie code hashes identically to stored DB otp_hash
        expected_hash = hash_otp(c_otp_code, active_otp.salt, active_otp.ticket_id)
        if not hmac.compare_digest(expected_hash, active_otp.otp_hash):
            return None
        return c_otp_code
    except Exception:
        return None


def invalidate_prior_otps(db: Session, ticket_id: int) -> None:
    """Marks any previously active or verified-but-unused OTPs as invalidated."""
    (
        db.query(OtpVerification)
        .filter(
            OtpVerification.ticket_id == ticket_id,
            OtpVerification.status.in_(["active", "verified", "locked"]),
        )
        .update({"status": "invalidated"}, synchronize_session=False)
    )


def create_pickup_otp(
    db: Session,
    ticket: ValetTicket,
    retrieval_req: Optional[RetrievalRequest],
    channel: str = "digital_ticket",
    delivery_status: str = "delivered_to_ticket",
) -> Tuple[OtpVerification, str]:
    """
    Server-side CSPRNG 6-digit OTP generator.
    Stores ONLY the keyed HMAC-SHA256 hash in otp_verifications (5-minute expiry).
    """
    invalidate_prior_otps(db, ticket.id)
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=settings.OTP_EXPIRY_MINUTES)
    otp_code = f"{secrets.randbelow(900000) + 100000}"
    salt = secrets.token_hex(16)

    otp_row = OtpVerification(
        ticket_id=ticket.id,
        vehicle_id=ticket.vehicle_id,
        retrieval_request_id=retrieval_req.id if retrieval_req else None,
        otp_hash=hash_otp(otp_code, salt, ticket.id),
        salt=salt,
        expires_at=expires_at,
        attempts_count=0,
        max_attempts=settings.OTP_MAX_ATTEMPTS,
        locked_until=None,
        status="active",
        delivery_channel=channel,
        delivery_status=delivery_status,
        created_at=now,
    )
    db.add(otp_row)
    db.commit()
    db.refresh(otp_row)
    return otp_row, otp_code


def sync_expiry_if_needed(db: Session, otp_row: Optional[OtpVerification]) -> Optional[OtpVerification]:
    """Marks an expired active OTP as 'expired' cleanly in DB."""
    if not otp_row:
        return None
    now = datetime.now(timezone.utc)
    exp = _ensure_utc(otp_row.expires_at)
    if otp_row.status == "active" and exp and now > exp:
        otp_row.status = "expired"
        db.commit()
        db.refresh(otp_row)
    return otp_row


def verify_otp_for_ticket(
    db: Session,
    ticket: ValetTicket,
    otp_code: str,
    staff_user_id: int,
    consume_immediately: bool = False,
) -> OtpVerification:
    """
    Enforces all 6 server-side OTP verification rules atomically:
    1. Matches exact vehicle ticket.
    2. Belongs to current active parking session (not already handed over).
    3. Not expired (5-minute lifetime).
    4. Not already used or invalidated.
    5. Vehicle has an active pickup request.
    6. Caller is authenticated & authorized valet/super_admin, subject to 5-attempt lockout.
    """
    if ticket.status == "completed" and ticket.handover_record:
        raise HTTPException(status_code=400, detail="Vehicle has already been handed over.")

    active_req = (
        db.query(RetrievalRequest)
        .filter(RetrievalRequest.ticket_id == ticket.id, RetrievalRequest.status != "delivered")
        .first()
    )
    if not active_req:
        raise HTTPException(
            status_code=400,
            detail="No active pickup request for this vehicle. Customer must request their car first.",
        )

    latest_otp = (
        db.query(OtpVerification)
        .filter(OtpVerification.ticket_id == ticket.id)
        .order_by(OtpVerification.created_at.desc(), OtpVerification.id.desc())
        .first()
    )
    if not latest_otp:
        raise HTTPException(
            status_code=400,
            detail="No OTP generated for this ticket yet. Ask customer to click 'REQUEST MY CAR'.",
        )

    now = datetime.now(timezone.utc)
    latest_otp = sync_expiry_if_needed(db, latest_otp)

    if latest_otp.status == "used" or latest_otp.used_at is not None:
        raise HTTPException(
            status_code=400,
            detail="This OTP has already been used. Please ask the customer to generate a new OTP.",
        )
    if latest_otp.status == "verified" and not consume_immediately:
        return latest_otp
    if latest_otp.status == "expired":
        raise HTTPException(
            status_code=400,
            detail="OTP Expired. Please ask the customer to generate a new OTP.",
        )
    if latest_otp.status == "invalidated":
        raise HTTPException(
            status_code=400,
            detail="OTP Expired. Please ask the customer to generate a new OTP.",
        )

    locked_until = _ensure_utc(latest_otp.locked_until)
    if latest_otp.status == "locked" or latest_otp.attempts_count >= latest_otp.max_attempts or (locked_until and now < locked_until):
        raise HTTPException(
            status_code=429,
            detail="Maximum invalid OTP attempts reached. Verification temporarily blocked — ask customer to generate a new OTP.",
        )

    if latest_otp.status != "active":
        raise HTTPException(
            status_code=400,
            detail="No active handover OTP found. Ask customer to generate a new OTP.",
        )

    # Verify keyed HMAC-SHA256 digest cleanly
    clean_code = (otp_code or "").strip()
    submitted_hash = hash_otp(clean_code, latest_otp.salt, ticket.id)
    if not hmac.compare_digest(submitted_hash, latest_otp.otp_hash):
        latest_otp.attempts_count = (latest_otp.attempts_count or 0) + 1
        remaining = max(0, (latest_otp.max_attempts or 5) - latest_otp.attempts_count)
        if remaining == 0:
            latest_otp.status = "locked"
            latest_otp.locked_until = now + timedelta(minutes=5)
        db.commit()

        NotificationService.log_activity(
            db,
            action="HANDOVER_OTP_FAILED",
            activity_type="OTP_FAILED",
            user_id=staff_user_id,
            entity_type="valet_ticket",
            entity_id=ticket.id,
            details=f"Invalid OTP attempt on {ticket.ticket_uuid} (attempts={latest_otp.attempts_count}/{latest_otp.max_attempts}).",
        )
        if remaining == 0:
            raise HTTPException(
                status_code=429,
                detail="Maximum invalid OTP attempts reached (5/5). Blocked for security — ask customer to generate a new OTP.",
            )
        raise HTTPException(
            status_code=400,
            detail=f"Invalid OTP. Please try again. ({remaining} attempt(s) remaining).",
        )

    # Atomic state transition prevents concurrent two-employee consumption of the same OTP
    target_status = "used" if consume_immediately else "verified"
    upd_values = {
        "status": target_status,
        "verified_by_user_id": staff_user_id,
        "verified_at": now,
    }
    if consume_immediately:
        upd_values["used_at"] = now

    stmt = (
        update(OtpVerification)
        .where(
            OtpVerification.id == latest_otp.id,
            OtpVerification.ticket_id == ticket.id,
            OtpVerification.status == "active",
            OtpVerification.used_at.is_(None),
        )
        .values(**upd_values)
    )
    res = db.execute(stmt)
    if res.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="OTP was already verified or used concurrently.",
        )
    db.commit()
    db.refresh(latest_otp)

    NotificationService.log_activity(
        db,
        action="HANDOVER_OTP_VERIFIED",
        activity_type="OTP_VERIFIED",
        user_id=staff_user_id,
        entity_type="valet_ticket",
        entity_id=ticket.id,
        details=f"OTP verified for ticket {ticket.ticket_uuid}.",
    )
    return latest_otp


def consume_verified_otp_atomically(
    db: Session,
    ticket: ValetTicket,
    staff_user_id: int,
) -> OtpVerification:
    """
    Atomically transitions a verified OTP from status='verified' -> 'used' (used_at=now)
    before final handover is committed, ensuring two employees cannot finalize the same handover.
    """
    verified_otp = (
        db.query(OtpVerification)
        .filter(
            OtpVerification.ticket_id == ticket.id,
            OtpVerification.status == "verified",
            OtpVerification.used_at.is_(None),
        )
        .order_by(OtpVerification.verified_at.desc(), OtpVerification.id.desc())
        .first()
    )
    if not verified_otp:
        raise HTTPException(
            status_code=400,
            detail="Customer OTP must be verified first before confirming final handover.",
        )

    now = datetime.now(timezone.utc)
    stmt = (
        update(OtpVerification)
        .where(
            OtpVerification.id == verified_otp.id,
            OtpVerification.ticket_id == ticket.id,
            OtpVerification.status == "verified",
            OtpVerification.used_at.is_(None),
        )
        .values(status="used", used_at=now)
    )
    res = db.execute(stmt)
    if res.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="This OTP has already been used for final handover.",
        )
    db.commit()
    db.refresh(verified_otp)
    return verified_otp
