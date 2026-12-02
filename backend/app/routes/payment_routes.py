import hmac
import hashlib
import uuid
import json
from datetime import datetime, timezone
from typing import Optional
import requests
from fastapi import APIRouter, Depends, HTTPException, Header, Request, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.models import Payment, ValetTicket, ValetStaff
from app.schemas.schemas import DeskSettlementRequest, GatewayVerifyRequest
from app.core.config import settings
from app.core.security import require_roles
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/api/payments", tags=["Payments & Digital Receipts"])


def ensure_ticket_payment_record(db: Session, ticket: ValetTicket) -> Payment:
    """Ensures every valet ticket has a real itemized INR Payment record."""
    existing = (
        db.query(Payment)
        .filter(Payment.ticket_id == ticket.id)
        .order_by(Payment.created_at.desc())
        .first()
    )
    if existing:
        return existing

    base = float(ticket.base_fee if ticket.base_fee is not None else settings.VALET_BASE_FEE_INR)
    tax = float(
        ticket.tax_amount
        if ticket.tax_amount is not None
        else round(base * (settings.VALET_TAX_RATE_PCT / 100.0), 2)
    )
    total = round(base + tax, 2)
    receipt_no = f"RCPT-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    p = Payment(
        ticket_id=ticket.id,
        receipt_number=receipt_no,
        amount=base,
        tax_amount=tax,
        total_amount=total,
        currency="INR",
        payment_method="pending",
        payment_status=ticket.payment_status if ticket.payment_status in ("pending", "paid", "failed", "refunded") else "pending",
        provider="razorpay" if settings.RAZORPAY_KEY_ID else ("stripe" if settings.STRIPE_SECRET_KEY else "unconfigured"),
        gateway_verified=False,
    )
    db.add(p)
    ticket.base_fee = base
    ticket.tax_amount = tax
    ticket.fee = total
    db.commit()
    db.refresh(p)
    return p


def _serialize_payment(p: Payment) -> dict:
    t = p.ticket
    v = t.vehicle if t else None
    return {
        "id": p.id,
        "ticket_id": p.ticket_id,
        "ticket_uuid": t.ticket_uuid if t else None,
        "receipt_number": p.receipt_number,
        "customer_name": t.customer_name if t else None,
        "license_plate": v.license_plate if v else None,
        "amount": p.amount,
        "tax_amount": p.tax_amount,
        "total_amount": p.total_amount,
        "currency": p.currency,
        "payment_method": p.payment_method,
        "payment_status": p.payment_status,
        "provider": p.provider,
        "provider_order_id": p.provider_order_id,
        "provider_payment_id": p.provider_payment_id,
        "gateway_verified": p.gateway_verified,
        "notes": p.notes,
        "paid_at": p.paid_at.isoformat() if p.paid_at else None,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "gateway_configured": bool((settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET) or settings.STRIPE_SECRET_KEY),
    }


@router.get("")
def list_all_payments(
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only: inspect all valet payment records and financial receipts."""
    rows = db.query(Payment).order_by(Payment.created_at.desc()).limit(250).all()
    return [_serialize_payment(p) for p in rows]


@router.get("/ticket/{ticket_id}")
def get_ticket_payment(
    ticket_id: int,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Staff & Management: fetch itemized payment slip status for a ticket."""
    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    p = ensure_ticket_payment_record(db, ticket)
    return _serialize_payment(p)


@router.post("/{ticket_id}/create-order")
def create_gateway_order(
    ticket_id: int,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Initiates a genuine Payment Gateway order (Razorpay if configured).
    Never marks payment as paid prematurely.
    """
    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    p = ensure_ticket_payment_record(db, ticket)
    if p.payment_status == "paid":
        raise HTTPException(status_code=400, detail="Payment is already marked Paid.")

    if settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET:
        amount_paise = int(round(p.total_amount * 100))
        resp = requests.post(
            "https://api.razorpay.com/v1/orders",
            auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET),
            json={
                "amount": amount_paise,
                "currency": "INR",
                "receipt": p.receipt_number,
                "notes": {"ticket_uuid": ticket.ticket_uuid},
            },
            timeout=15,
        )
        if not (200 <= resp.status_code < 300):
            raise HTTPException(status_code=502, detail=f"Razorpay order creation failed: {resp.text[:200]}")
        order_data = resp.json()
        p.provider = "razorpay"
        p.provider_order_id = order_data.get("id")
        p.payment_method = "razorpay"
        db.commit()
        return {
            "provider": "razorpay",
            "key_id": settings.RAZORPAY_KEY_ID,
            "order_id": p.provider_order_id,
            "amount_paise": amount_paise,
            "currency": "INR",
            "payment": _serialize_payment(p),
        }

    raise HTTPException(
        status_code=503,
        detail=(
            "Online payment gateway credentials (RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET or STRIPE_SECRET_KEY) "
            "are not configured on the backend. Payment remains 'pending' until verified."
        ),
    )


@router.post("/{ticket_id}/verify-gateway")
def verify_gateway_payment(
    ticket_id: int,
    payload: GatewayVerifyRequest,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Cryptographically verifies Razorpay HMAC-SHA256 signature before marking Paid."""
    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    p = ensure_ticket_payment_record(db, ticket)

    if payload.provider.lower().strip() == "razorpay":
        if not settings.RAZORPAY_KEY_SECRET:
            raise HTTPException(status_code=503, detail="RAZORPAY_KEY_SECRET not configured.")
        expected = hmac.new(
            settings.RAZORPAY_KEY_SECRET.encode("utf-8"),
            f"{payload.order_id}|{payload.payment_id}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected, payload.signature.strip()):
            p.payment_status = "failed"
            db.commit()
            raise HTTPException(status_code=400, detail="Payment signature verification failed! Marked Failed.")

        now = datetime.now(timezone.utc)
        p.payment_status = "paid"
        p.provider = "razorpay"
        p.payment_method = "razorpay"
        p.provider_order_id = payload.order_id
        p.provider_payment_id = payload.payment_id
        p.provider_signature = payload.signature
        p.gateway_verified = True
        p.paid_at = now
        ticket.payment_status = "paid"
        db.commit()
        db.refresh(p)

        NotificationService.log_activity(
            db,
            action="PAYMENT_GATEWAY_VERIFIED",
            user_id=int(current_user["sub"]),
            entity_type="payment",
            entity_id=p.id,
            details=f"Verified Razorpay payment {p.provider_payment_id} (INR {p.total_amount}) for {ticket.ticket_uuid}.",
        )
        return _serialize_payment(p)

    raise HTTPException(status_code=400, detail="Unsupported payment gateway provider for client signature verification.")


@router.post("/webhook/razorpay")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: Optional[str] = Header(None),
    db: Session = Depends(get_db),
):
    """Trusted server-to-server Razorpay webhook verification."""
    if not settings.RAZORPAY_WEBHOOK_SECRET:
        raise HTTPException(status_code=503, detail="RAZORPAY_WEBHOOK_SECRET not configured.")

    raw_body = await request.body()
    expected = hmac.new(
        settings.RAZORPAY_WEBHOOK_SECRET.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    if not x_razorpay_signature or not hmac.compare_digest(expected, x_razorpay_signature):
        raise HTTPException(status_code=400, detail="Invalid Razorpay webhook signature.")

    event = json.loads(raw_body.decode("utf-8"))
    entity = (((event.get("payload") or {}).get("payment") or {}).get("entity") or {})
    order_id = entity.get("order_id")
    payment_id = entity.get("id")
    event_name = event.get("event", "")

    p = db.query(Payment).filter(Payment.provider_order_id == order_id).first() if order_id else None
    if not p:
        return {"received": True, "matched": False}

    if event_name == "payment.captured":
        p.payment_status = "paid"
        p.provider_payment_id = payment_id
        p.gateway_verified = True
        p.paid_at = datetime.now(timezone.utc)
        if p.ticket:
            p.ticket.payment_status = "paid"
    elif event_name == "payment.failed":
        p.payment_status = "failed"
        p.provider_payment_id = payment_id
        if p.ticket:
            p.ticket.payment_status = "failed"
    elif event_name == "refund.processed":
        p.payment_status = "refunded"
        if p.ticket:
            p.ticket.payment_status = "refunded"

    db.commit()
    return {"received": True, "matched": True, "status": p.payment_status}


@router.post("/{ticket_id}/record-desk-settlement")
def record_desk_settlement(
    ticket_id: int,
    payload: DeskSettlementRequest,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Records verified physical cash or POS/UPI terminal settlement collected by valet staff,
    requiring a transaction reference for POS/UPI payments and recording staff accountability.
    """
    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    p = ensure_ticket_payment_record(db, ticket)
    if p.payment_status == "paid":
        raise HTTPException(status_code=400, detail="Payment already marked Paid.")

    method = payload.payment_method.lower().strip()
    if method not in ("cash_desk", "upi_terminal", "card_pos"):
        raise HTTPException(status_code=400, detail="Unsupported desk settlement method.")
    if method in ("upi_terminal", "card_pos") and not (payload.reference_id and payload.reference_id.strip()):
        raise HTTPException(status_code=400, detail="Terminal transaction reference ID is required for UPI/Card POS.")

    now = datetime.now(timezone.utc)
    p.payment_status = "paid"
    p.payment_method = method
    p.provider = "valet_desk_pos"
    p.provider_payment_id = payload.reference_id.strip() if payload.reference_id else f"CASH-{p.receipt_number}"
    p.gateway_verified = False
    p.verified_by_user_id = int(current_user["sub"])
    p.notes = payload.notes or f"Collected at desk via {method} by {current_user.get('full_name')}"
    p.paid_at = now
    ticket.payment_status = "paid"
    db.commit()
    db.refresh(p)

    NotificationService.log_activity(
        db,
        action="PAYMENT_DESK_SETTLED",
        user_id=int(current_user["sub"]),
        entity_type="payment",
        entity_id=p.id,
        details=f"Recorded {method} settlement INR {p.total_amount} (ref={p.provider_payment_id}) for {ticket.ticket_uuid}.",
    )
    return _serialize_payment(p)


@router.post("/{payment_id}/refund")
def refund_payment(
    payment_id: int,
    reason: Optional[str] = "Refunded by Management",
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only: mark a verified paid transaction as refunded."""
    p = db.query(Payment).filter(Payment.id == payment_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Payment record not found.")
    if p.payment_status != "paid":
        raise HTTPException(status_code=400, detail="Only paid transactions can be refunded.")

    p.payment_status = "refunded"
    p.notes = f"{p.notes or ''} [Refund: {reason}]".strip()
    if p.ticket:
        p.ticket.payment_status = "refunded"
    db.commit()
    db.refresh(p)

    NotificationService.log_activity(
        db,
        action="PAYMENT_REFUNDED",
        user_id=int(current_user["sub"]),
        entity_type="payment",
        entity_id=p.id,
        details=f"Refunded INR {p.total_amount} for receipt {p.receipt_number}. Reason: {reason}",
    )
    return _serialize_payment(p)
