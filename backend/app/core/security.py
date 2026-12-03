from datetime import datetime, timedelta, timezone
from typing import Optional, List
import jwt
import bcrypt
from fastapi import HTTPException, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import get_db
from app.models.models import User, ValetStaff
from app.services.supabase_auth_service import SupabaseAuthService

security = HTTPBearer(auto_error=False)


def get_password_hash(password: str) -> str:
    """Hash password using bcrypt."""
    pwd_bytes = password.encode("utf-8")
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(pwd_bytes, salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify raw password against bcrypt hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False


def is_authorized_super_admin(user: Optional[User]) -> bool:
    """Strictly enforces ONLY the single authorized Super Admin account."""
    if not user or not user.is_active:
        return False
    if (user.account_status or "active").lower() != "active":
        return False
    expected_email = settings.SUPER_ADMIN_EMAIL.strip().lower()
    if user.email.strip().lower() != expected_email:
        return False
    return user.role in ("super_admin", "admin") and bool(user.is_super_admin)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create a signed JWT access token."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire, "iat": datetime.now(timezone.utc)})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_token(token: str, db: Optional[Session] = None) -> dict:
    """
    Decode and validate either a backend-issued JWT or a Supabase Auth JWT.
    Resolves real local User identity and prevents unauthorized Super Admin escalation.
    """
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError:
        sb_user = SupabaseAuthService.verify_supabase_token(token)
        if sb_user and sb_user.get("email") and db is not None:
            email = sb_user["email"].lower().strip()
            meta = sb_user.get("user_metadata") or {}
            local_user = db.query(User).filter(User.email == email).first()
            if not local_user:
                assigned_role = "super_admin" if email == settings.SUPER_ADMIN_EMAIL.strip().lower() else "valet_staff"
                is_sa = assigned_role == "super_admin"
                acct_status = "active" if is_sa else ("pending" if settings.STAFF_APPROVAL_REQUIRED else "active")
                local_user = User(
                    email=email,
                    hashed_password=get_password_hash(token[-16:] + "SbAuth!26"),
                    full_name=meta.get("full_name") or email.split("@")[0].title(),
                    phone=meta.get("phone"),
                    role=assigned_role,
                    is_super_admin=is_sa,
                    account_status=acct_status,
                    is_active=(acct_status == "active"),
                )
                db.add(local_user)
                db.commit()
                db.refresh(local_user)
                if assigned_role == "valet_staff":
                    emp_code = (meta.get("employee_id") or f"EMP-{local_user.id:03d}").strip().upper()
                    db.add(ValetStaff(
                        user_id=local_user.id,
                        employee_code=emp_code,
                        phone_number=meta.get("phone"),
                        account_status=acct_status,
                        shift_status="active",
                        total_retrievals=0,
                        rating=5.0,
                    ))
                    db.commit()

            if local_user.account_status == "pending":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Account pending Super Admin approval. Please wait for Management verification.",
                )
            if not local_user.is_active or local_user.account_status == "deactivated":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Your account has been deactivated by Management.",
                )
            return {
                "sub": str(local_user.id),
                "email": local_user.email,
                "role": local_user.role,
                "full_name": local_user.full_name,
                "auth_provider": "supabase",
            }

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired credentials token. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def require_roles(allowed_roles: List[str]):
    """
    FastAPI dependency to enforce active status, strict single Super Admin verification,
    and role-based access control (RBAC).
    """
    normalized_allowed = set(allowed_roles)
    if "admin" in normalized_allowed:
        normalized_allowed.add("super_admin")
    if "super_admin" in normalized_allowed:
        normalized_allowed.add("admin")

    def role_checker(
        credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
        db: Session = Depends(get_db),
    ):
        if not credentials or not credentials.credentials:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required. Please sign in.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        payload = decode_token(credentials.credentials, db=db)

        user_id = payload.get("sub")
        if not user_id or str(user_id) == "0":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user identity in token.")

        db_user = db.query(User).filter(User.id == int(user_id)).first()
        if not db_user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account no longer exists.")

        acct_st = (db_user.account_status or ("active" if db_user.is_active else "deactivated")).lower()
        if acct_st == "pending":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account pending approval from Super Admin (Smriti Saxena).",
            )
        if not db_user.is_active or acct_st == "deactivated":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your account has been deactivated by Management.",
            )

        # Enforce single Super Admin check whenever admin/super_admin role is held or required
        if db_user.role in ("super_admin", "admin"):
            if not is_authorized_super_admin(db_user):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Unauthorized Management access blocked. Only the single Super Admin is permitted.",
                )
        elif db_user.role not in normalized_allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied. Valet Staff cannot access Management Portal resources.",
            )

        if db_user.role not in normalized_allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied. Insufficient privileges for this resource.",
            )

        # Track live employee last_active_at timestamp silently
        db_user.last_active_at = datetime.now(timezone.utc)
        db.commit()

        payload["role"] = "super_admin" if db_user.role in ("super_admin", "admin") else db_user.role
        payload["full_name"] = db_user.full_name
        payload["email"] = db_user.email
        return payload

    return role_checker


def require_super_admin():
    """Strict dependency permitting ONLY the single Super Admin account (Smriti Saxena)."""
    return require_roles(["super_admin"])
