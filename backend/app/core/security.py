from datetime import datetime, timedelta, timezone
from typing import Optional, List
import jwt
import bcrypt
from fastapi import HTTPException, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import get_db
from app.models.models import User
from app.services.supabase_auth_service import SupabaseAuthService

# Set auto_error=False so we can return a clean 401 message instead of generic 403 "Not authenticated"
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


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create a signed JWT access token."""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire, "iat": datetime.now(timezone.utc)})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_token(token: str, db: Optional[Session] = None) -> dict:
    """
    Decode and validate either a backend-issued JWT or a Supabase Auth JWT.
    Always resolves a real local User record instead of a synthetic placeholder.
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
                meta_role = str(meta.get("role", "valet_staff")).lower().strip()
                if meta_role == "customer":
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="This application is strictly for Valet Staff and Management.",
                    )
                from app.models.models import ValetStaff
                local_user = User(
                    email=email,
                    hashed_password=get_password_hash(token[-16:] + "SbAuth!26"),
                    full_name=meta.get("full_name") or email.split("@")[0].title(),
                    phone=meta.get("phone"),
                    role="valet_staff",
                    is_super_admin=False,
                    is_active=True,
                )
                db.add(local_user)
                db.commit()
                db.refresh(local_user)
                db.add(ValetStaff(
                    user_id=local_user.id,
                    employee_code=f"VALET-{local_user.id:03d}",
                    phone_number=meta.get("phone"),
                    shift_status="active",
                    total_retrievals=0,
                    rating=5.0,
                ))
                db.commit()

            if not local_user.is_active:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Account deactivated by Management.",
                )
            if local_user.role not in ("valet_staff", "admin"):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access restricted to Valet Staff and Management.",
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
    """FastAPI dependency to enforce active status and role-based access control (RBAC)."""
    def role_checker(
        credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
        db: Session = Depends(get_db),
    ):
        if not credentials or not credentials.credentials:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required. Please sign in as Valet Staff or Management.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        token = credentials.credentials
        payload = decode_token(token, db=db)

        user_id = payload.get("sub")
        if not user_id or str(user_id) == "0":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid user identity in token.",
            )

        db_user = db.query(User).filter(User.id == int(user_id)).first()
        if not db_user or not db_user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your account is inactive or no longer authorized.",
            )
        if db_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied. Insufficient privileges for this resource.",
            )

        payload["role"] = db_user.role
        payload["full_name"] = db_user.full_name
        return payload

    return role_checker
