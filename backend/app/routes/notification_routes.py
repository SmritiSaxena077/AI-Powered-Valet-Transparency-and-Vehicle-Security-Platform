from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.core.security import require_roles
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


@router.get("")
def get_user_notifications(
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Fetches real-time pickup request alerts and security notifications for staff & management."""
    user_id = int(current_user["sub"])
    notifications = NotificationService.get_user_notifications(db, user_id)
    return {
        "unread_count": len([n for n in notifications if n.get("type") in ["pickup", "danger", "warning"]]),
        "notifications": notifications
    }
