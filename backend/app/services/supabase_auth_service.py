from typing import Optional, Dict, Any
import requests
import jwt
from app.core.config import settings


class SupabaseAuthService:
    """
    Integrates FastAPI authentication with Supabase Auth (GoTrue).
    Supports:
    - Password login via /auth/v1/token?grant_type=password
    - JWT verification via SUPABASE_JWT_SECRET or /auth/v1/user
    - Staff provisioning in Supabase Auth when SUPABASE_KEY / SERVICE_ROLE_KEY is configured
    """

    @staticmethod
    def is_configured() -> bool:
        return bool(settings.RESOLVED_SUPABASE_URL and (settings.SUPABASE_KEY or settings.SUPABASE_SERVICE_ROLE_KEY))

    @staticmethod
    def _api_key() -> str:
        return settings.SUPABASE_KEY or settings.SUPABASE_SERVICE_ROLE_KEY

    @staticmethod
    def sign_in_with_password(email: str, password: str) -> Optional[Dict[str, Any]]:
        """
        Authenticates against Supabase Auth GoTrue.
        Returns {"access_token": ..., "user": {...}} on success, or None if rejected.
        """
        if not SupabaseAuthService.is_configured():
            return None

        url = f"{settings.RESOLVED_SUPABASE_URL}/auth/v1/token?grant_type=password"
        headers = {
            "apikey": SupabaseAuthService._api_key(),
            "Content-Type": "application/json",
        }
        try:
            resp = requests.post(
                url,
                headers=headers,
                json={"email": email.strip().lower(), "password": password},
                timeout=12,
            )
            if 200 <= resp.status_code < 300:
                return resp.json()
            return None
        except Exception:
            return None

    @staticmethod
    def verify_supabase_token(token: str) -> Optional[Dict[str, Any]]:
        """
        Validates a Supabase Auth JWT either locally (using SUPABASE_JWT_SECRET)
        or via Supabase's /auth/v1/user endpoint.
        """
        if settings.SUPABASE_JWT_SECRET:
            try:
                decoded = jwt.decode(
                    token,
                    settings.SUPABASE_JWT_SECRET,
                    algorithms=["HS256"],
                    audience="authenticated",
                )
                return {
                    "supabase_uid": decoded.get("sub"),
                    "email": decoded.get("email"),
                    "user_metadata": decoded.get("user_metadata", {}),
                }
            except Exception:
                pass

        if SupabaseAuthService.is_configured():
            url = f"{settings.RESOLVED_SUPABASE_URL}/auth/v1/user"
            headers = {
                "apikey": SupabaseAuthService._api_key(),
                "Authorization": f"Bearer {token}",
            }
            try:
                resp = requests.get(url, headers=headers, timeout=10)
                if 200 <= resp.status_code < 300:
                    data = resp.json()
                    return {
                        "supabase_uid": data.get("id"),
                        "email": data.get("email"),
                        "user_metadata": data.get("user_metadata", {}),
                    }
            except Exception:
                pass

        return None

    @staticmethod
    def provision_supabase_user(
        email: str,
        password: str,
        full_name: str,
        phone: Optional[str],
        role: str,
    ) -> Optional[Dict[str, Any]]:
        """Creates a user in Supabase Auth when onboarding staff via Management."""
        if not settings.RESOLVED_SUPABASE_URL:
            return None

        metadata = {"full_name": full_name, "phone": phone, "role": role}

        if settings.SUPABASE_SERVICE_ROLE_KEY:
            url = f"{settings.RESOLVED_SUPABASE_URL}/auth/v1/admin/users"
            headers = {
                "apikey": settings.SUPABASE_SERVICE_ROLE_KEY,
                "Authorization": f"Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}",
                "Content-Type": "application/json",
            }
            try:
                resp = requests.post(
                    url,
                    headers=headers,
                    json={
                        "email": email.strip().lower(),
                        "password": password,
                        "email_confirm": True,
                        "user_metadata": metadata,
                    },
                    timeout=12,
                )
                if 200 <= resp.status_code < 300:
                    return resp.json()
            except Exception:
                return None

        if settings.SUPABASE_KEY:
            url = f"{settings.RESOLVED_SUPABASE_URL}/auth/v1/signup"
            headers = {
                "apikey": settings.SUPABASE_KEY,
                "Content-Type": "application/json",
            }
            try:
                resp = requests.post(
                    url,
                    headers=headers,
                    json={
                        "email": email.strip().lower(),
                        "password": password,
                        "data": metadata,
                    },
                    timeout=12,
                )
                if 200 <= resp.status_code < 300:
                    return resp.json()
            except Exception:
                return None

        return None
