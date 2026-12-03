from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    get_password_hash, verify_password, create_access_token,
    require_roles, is_authorized_super_admin
)
from app.database.session import get_db
from app.models.models import User, ValetStaff, SecuritySetting
from app.schemas.schemas import (
    RegisterRequest, StaffSelfRegisterRequest, LoginRequest, TokenResponse, UserOut
)
from app.services.notification_service import NotificationService
from app.services.supabase_auth_service import SupabaseAuthService

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _is_approval_required(db: Session) -> bool:
    cfg = db.query(SecuritySetting).first()
    if cfg and cfg.require_staff_approval is not None:
        return bool(cfg.require_staff_approval)
    return settings.STAFF_APPROVAL_REQUIRED


def _sync_user_from_supabase(
    db: Session,
    email: str,
    raw_password: str,
    sb_user_obj: dict,
) -> User:
    """Ensures a Supabase Auth user has a corresponding PostgreSQL profile without allowing unauthorized Super Admin escalation."""
    clean_email = email.lower().strip()
    meta = sb_user_obj.get("user_metadata") or {}
    user = db.query(User).filter(func.lower(User.email) == clean_email).first()
    super_email = settings.SUPER_ADMIN_EMAIL.strip().lower()

    if not user:
        is_sa = clean_email == super_email
        role = "super_admin" if is_sa else "valet_staff"
        acct_status = "active" if is_sa else ("pending" if _is_approval_required(db) else "active")
        full_name = settings.SUPER_ADMIN_NAME if is_sa else (meta.get("full_name") or clean_email.split("@")[0].title())
        phone = meta.get("phone")
        user = User(
            email=clean_email,
            hashed_password=get_password_hash(raw_password),
            full_name=full_name,
            phone=phone,
            role=role,
            is_super_admin=is_sa,
            account_status=acct_status,
            is_active=(acct_status == "active"),
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        if role == "valet_staff":
            emp_code = (meta.get("employee_id") or f"EMP-{user.id:03d}").strip().upper()
            if db.query(ValetStaff).filter(func.lower(ValetStaff.employee_code) == emp_code.lower()).first():
                emp_code = f"EMP-{user.id:04d}"
            staff_profile = ValetStaff(
                user_id=user.id,
                employee_code=emp_code,
                phone_number=phone,
                account_status=acct_status,
                shift_status="active",
            )
            db.add(staff_profile)
            db.commit()

    return user


@router.post("/register-staff")
def register_valet_staff(
    payload: StaffSelfRegisterRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Individual Valet Staff self-registration:
    - Validates matching passwords and rejects duplicate emails or Employee IDs.
    - Blocks any attempt to register the Super Admin email or elevate roles.
    - Creates account in Supabase Auth (if configured) and centralized employee database.
    """
    clean_email = payload.email.lower().strip()
    clean_emp_id = payload.employee_id.strip().upper()
    super_email = settings.SUPER_ADMIN_EMAIL.strip().lower()

    if clean_email == super_email:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This email belongs to the Super Admin account and cannot register as Valet Staff.",
        )
    if payload.password != payload.confirm_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password and Confirm Password do not match.",
        )
    if db.query(User).filter(func.lower(User.email) == clean_email).first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An employee account with this email already exists.",
        )
    if db.query(ValetStaff).filter(func.lower(ValetStaff.employee_code) == clean_emp_id.lower()).first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Employee ID '{clean_emp_id}' is already registered.",
        )

    approval_req = _is_approval_required(db)
    acct_status = "pending" if approval_req else "active"

    SupabaseAuthService.provision_supabase_user(
        email=clean_email,
        password=payload.password,
        full_name=payload.full_name.strip(),
        phone=payload.phone.strip(),
        role="valet_staff",
    )

    now = datetime.now(timezone.utc)
    new_user = User(
        email=clean_email,
        hashed_password=get_password_hash(payload.password),
        full_name=payload.full_name.strip(),
        phone=payload.phone.strip(),
        role="valet_staff",
        is_super_admin=False,
        account_status=acct_status,
        is_active=(acct_status == "active"),
        created_at=now,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    staff_profile = ValetStaff(
        user_id=new_user.id,
        employee_code=clean_emp_id,
        phone_number=payload.phone.strip(),
        account_status=acct_status,
        shift_status="active",
        total_retrievals=0,
        rating=5.0,
        created_at=now,
    )
    db.add(staff_profile)
    db.commit()
    db.refresh(staff_profile)

    client_ip = request.client.host if request.client else None
    NotificationService.log_activity(
        db,
        action="STAFF_REGISTERED",
        activity_type="REGISTRATION",
        user_id=new_user.id,
        employee_id=staff_profile.id,
        entity_type="valet_staff",
        entity_id=staff_profile.id,
        ip_address=client_ip,
        details=f"Registered Valet Staff {new_user.full_name} ({clean_emp_id}) [status={acct_status}].",
    )

    access_token = None
    if acct_status == "active":
        access_token = create_access_token({
            "sub": str(new_user.id),
            "email": new_user.email,
            "role": "valet_staff",
            "full_name": new_user.full_name,
        })

    return {
        "message": (
            f"Registration successful! Employee {clean_emp_id} is pending Management approval from {settings.SUPER_ADMIN_NAME}."
            if acct_status == "pending"
            else f"Registration successful! Welcome aboard, {new_user.full_name} ({clean_emp_id})."
        ),
        "account_status": acct_status,
        "requires_approval": acct_status == "pending",
        "employee_id": clean_emp_id,
        "user_id": new_user.id,
        "full_name": new_user.full_name,
        "email": new_user.email,
        "role": "valet_staff",
        "access_token": access_token,
    }


@router.post("/register", response_model=TokenResponse)
def register_user(
    payload: RegisterRequest,
    current_user: dict = Depends(require_roles(["super_admin"])),
    db: Session = Depends(get_db)
):
    """Super Admin-only staff creation helper (cannot create a second Super Admin)."""
    clean_email = payload.email.lower().strip()
    if db.query(User).filter(func.lower(User.email) == clean_email).first():
        raise HTTPException(status_code=400, detail="An account with this email already exists.")

    if payload.role and payload.role.lower().strip() in ("admin", "super_admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only one Super Admin (Smriti Saxena) is permitted.",
        )

    SupabaseAuthService.provision_supabase_user(
        email=clean_email,
        password=payload.password,
        full_name=payload.full_name,
        phone=payload.phone,
        role="valet_staff",
    )

    new_user = User(
        email=clean_email,
        hashed_password=get_password_hash(payload.password),
        full_name=payload.full_name,
        phone=payload.phone,
        role="valet_staff",
        is_super_admin=False,
        account_status="active",
        is_active=True,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    emp_code = f"EMP-{new_user.id:03d}"
    staff_profile = ValetStaff(
        user_id=new_user.id,
        employee_code=emp_code,
        phone_number=payload.phone,
        account_status="active",
        shift_status="active",
    )
    db.add(staff_profile)
    db.commit()

    access_token = create_access_token({
        "sub": str(new_user.id),
        "email": new_user.email,
        "role": "valet_staff",
        "full_name": new_user.full_name,
    })

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        role="valet_staff",
        user_id=new_user.id,
        full_name=new_user.full_name,
        email=new_user.email,
        account_status="active",
        employee_id=emp_code,
    )


@router.post("/login", response_model=TokenResponse)
def login_user(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """
    Role-verified sign-in for Valet Staff and the single Super Admin (Smriti Saxena).
    """
    clean_email = payload.email.lower().strip()
    portal = (payload.portal or "").strip().lower()
    super_email = settings.SUPER_ADMIN_EMAIL.strip().lower()
    user = None

    if SupabaseAuthService.is_configured():
        sb_res = SupabaseAuthService.sign_in_with_password(clean_email, payload.password)
        if sb_res and sb_res.get("user"):
            user = _sync_user_from_supabase(db, clean_email, payload.password, sb_res["user"])

    if user is None:
        db_user = db.query(User).filter(func.lower(User.email) == clean_email).first()
        if db_user and verify_password(payload.password, db_user.hashed_password):
            user = db_user

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password. Please check your credentials.",
        )

    # Ensure single Super Admin authority check
    if portal in ("super_admin", "admin", "management"):
        if not is_authorized_super_admin(user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access restricted: Only authorized Super Admin Smriti Saxena can access Management.",
            )

    if user.role in ("super_admin", "admin"):
        if clean_email != super_email or not is_authorized_super_admin(user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized admin privileges blocked.",
            )
        resolved_role = "super_admin"
    elif user.role == "valet_staff":
        if portal in ("super_admin", "admin", "management"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Valet Staff accounts cannot access Management Portal.",
            )
        acct_st = (user.account_status or ("active" if user.is_active else "deactivated")).lower()
        if acct_st == "pending":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Your Valet Staff account is pending approval from {settings.SUPER_ADMIN_NAME}.",
            )
        if acct_st == "deactivated" or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your Valet Staff account has been deactivated by Management.",
            )
        resolved_role = "valet_staff"
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No authorized Valet Staff or Super Admin role assigned. Please register under Valet Staff.",
        )

    now = datetime.now(timezone.utc)
    user.last_login = now
    user.last_active_at = now
    db.commit()

    staff_prof = db.query(ValetStaff).filter(ValetStaff.user_id == user.id).first()
    emp_code = staff_prof.employee_code if staff_prof else None
    client_ip = request.client.host if request.client else None

    NotificationService.log_activity(
        db,
        action="SUPER_ADMIN_LOGIN" if resolved_role == "super_admin" else "STAFF_LOGIN",
        activity_type="LOGIN",
        user_id=user.id,
        employee_id=staff_prof.id if staff_prof else None,
        entity_type="user",
        entity_id=user.id,
        ip_address=client_ip,
        details=f"{user.full_name} ({clean_email}) signed in as {resolved_role}.",
    )

    access_token = create_access_token({
        "sub": str(user.id),
        "email": user.email,
        "role": resolved_role,
        "full_name": user.full_name,
    })

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        role=resolved_role,
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        account_status=user.account_status or "active",
        employee_id=emp_code,
    )


@router.get("/me", response_model=UserOut)
def get_my_profile(current_user: dict = Depends(require_roles(["valet_staff", "super_admin"])), db: Session = Depends(get_db)):
    """Fetch currently authenticated Valet Staff or Super Admin profile."""
    user = db.query(User).filter(User.id == int(current_user["sub"])).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    return user
