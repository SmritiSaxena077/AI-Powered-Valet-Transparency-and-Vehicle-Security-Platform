from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.models import User, ValetStaff
from app.schemas.schemas import RegisterRequest, LoginRequest, TokenResponse, UserOut
from app.core.security import get_password_hash, verify_password, create_access_token, require_roles
from app.services.supabase_auth_service import SupabaseAuthService

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _sync_user_from_supabase(
    db: Session,
    email: str,
    raw_password: str,
    sb_user_obj: dict,
) -> User:
    """Ensures a Supabase Auth user has a corresponding staff/management record in PostgreSQL."""
    clean_email = email.lower().strip()
    meta = sb_user_obj.get("user_metadata") or {}
    user = db.query(User).filter(User.email == clean_email).first()

    if not user:
        role = meta.get("role", "valet_staff")
        if role == "customer":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This application is strictly for Valet Staff and Management. Customers use their SMS/WhatsApp digital ticket link.",
            )
        if role not in ("valet_staff", "admin"):
            role = "valet_staff"

        full_name = meta.get("full_name") or clean_email.split("@")[0].title()
        phone = meta.get("phone")
        user = User(
            email=clean_email,
            hashed_password=get_password_hash(raw_password),
            full_name=full_name,
            phone=phone,
            role=role,
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        if user.role == "valet_staff":
            staff_profile = ValetStaff(
                user_id=user.id,
                employee_code=f"VALET-{user.id:03d}",
                phone_number=phone,
                shift_status="active",
            )
            db.add(staff_profile)
            db.commit()

    return user


@router.post("/register", response_model=TokenResponse)
def register_user(
    payload: RegisterRequest,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only: register a new Valet Staff or Management account (synced with Supabase Auth if configured)."""
    clean_email = payload.email.lower().strip()
    existing_user = db.query(User).filter(User.email == clean_email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email already exists.",
        )

    assigned_role = "valet_staff"
    if payload.role and payload.role.lower().strip() == "admin":
        existing_admin = db.query(User).filter(User.role == "admin").first()
        if existing_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only one authorized Super Admin account is permitted for the Management Portal.",
            )
        assigned_role = "admin"

    # Provision in Supabase Auth if configured
    SupabaseAuthService.provision_supabase_user(
        email=clean_email,
        password=payload.password,
        full_name=payload.full_name,
        phone=payload.phone,
        role=assigned_role,
    )

    new_user = User(
        email=clean_email,
        hashed_password=get_password_hash(payload.password),
        full_name=payload.full_name,
        phone=payload.phone,
        role=assigned_role,
        is_active=True,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    if assigned_role == "valet_staff":
        staff_profile = ValetStaff(
            user_id=new_user.id,
            employee_code=f"VALET-{new_user.id:03d}",
            phone_number=payload.phone,
            shift_status="active",
        )
        db.add(staff_profile)
        db.commit()

    token_data = {
        "sub": str(new_user.id),
        "email": new_user.email,
        "role": new_user.role,
        "full_name": new_user.full_name,
    }
    access_token = create_access_token(token_data)

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        role=new_user.role,
        user_id=new_user.id,
        full_name=new_user.full_name,
        email=new_user.email,
    )


@router.post("/login", response_model=TokenResponse)
def login_user(payload: LoginRequest, db: Session = Depends(get_db)):
    """
    Authenticate Valet Staff or Management using Supabase Auth (when SUPABASE_KEY is configured)
    with seamless fallback to PostgreSQL/SQLite staff & management credentials.
    """
    clean_email = payload.email.lower().strip()
    user = None

    # 1. Authenticate via Supabase Auth first when configured
    if SupabaseAuthService.is_configured():
        sb_res = SupabaseAuthService.sign_in_with_password(clean_email, payload.password)
        if sb_res and sb_res.get("user"):
            user = _sync_user_from_supabase(db, clean_email, payload.password, sb_res["user"])

    # 2. Fallback / verify against PostgreSQL users table (supports seeded ops accounts)
    if user is None:
        db_user = db.query(User).filter(User.email == clean_email).first()
        if db_user and verify_password(payload.password, db_user.hashed_password):
            user = db_user

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password. Please check your staff or management credentials.",
        )

    if user.role not in ("valet_staff", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This application is strictly for Valet Staff and Management. Customers use their SMS/WhatsApp digital ticket link.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been deactivated. Contact management.",
        )

    token_data = {
        "sub": str(user.id),
        "email": user.email,
        "role": user.role,
        "full_name": user.full_name,
    }
    access_token = create_access_token(token_data)

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        role=user.role,
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
    )


@router.get("/me", response_model=UserOut)
def get_current_user_profile(
    current_user_token: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Retrieve authenticated staff or management user's profile."""
    user_id = int(current_user_token["sub"])
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    return user
