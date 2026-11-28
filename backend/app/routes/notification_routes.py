from typing import List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.core.security import require_roles
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])

@router.get("")
def get_user_notifications(
    current_user: dict = Depends(require_roles(["customer", "valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Fetches user-specific real-time notifications, status updates, and security alerts."""
    user_id = int(current_user["sub"])
    notifications = NotificationService.get_user_notifications(db, user_id)
    return {
        "unread_count": len([n for n in notifications if n.get("type") in ["danger", "warning"]]),
        "notifications": notifications
    }
