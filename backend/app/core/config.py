import os
from typing import List
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

load_dotenv()

class Settings(BaseSettings):
    APP_NAME: str = os.getenv("APP_NAME", "AI-Powered Valet Platform")
    APP_ENV: str = os.getenv("APP_ENV", "development")
    PORT: int = int(os.getenv("PORT", 8000))
    HOST: str = os.getenv("HOST", "0.0.0.0")
    DEBUG: bool = os.getenv("DEBUG", "True").lower() in ("true", "1")

    # Security & JWT
    SECRET_KEY: str = os.getenv("SECRET_KEY", "supersecret_jwt_valet_key_ai_transparency_secure_2026")
    ALGORITHM: str = os.getenv("ALGORITHM", "HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", 1440))

    # Database & Supabase
    DB_DIALECT: str = os.getenv("DB_DIALECT", "sqlite")
    DATABASE_URL: str = os.getenv("DATABASE_URL", "")
    SUPABASE_DB_URL: str = os.getenv("SUPABASE_DB_URL", "")
    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
    SUPABASE_KEY: str = os.getenv("SUPABASE_KEY", os.getenv("SUPABASE_ANON_KEY", ""))
    SUPABASE_SERVICE_ROLE_KEY: str = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    SUPABASE_JWT_SECRET: str = os.getenv("SUPABASE_JWT_SECRET", "")
    MYSQL_HOST: str = os.getenv("MYSQL_HOST", "localhost")
    MYSQL_PORT: int = int(os.getenv("MYSQL_PORT", 3306))
    MYSQL_USER: str = os.getenv("MYSQL_USER", "root")
    MYSQL_PASSWORD: str = os.getenv("MYSQL_PASSWORD", "password")
    MYSQL_DATABASE: str = os.getenv("MYSQL_DATABASE", "ai_valet_db")
    SQLITE_DB_PATH: str = os.getenv("SQLITE_DB_PATH", "ai_valet.db")

    @property
    def RESOLVED_SUPABASE_URL(self) -> str:
        if self.SUPABASE_URL.strip():
            return self.SUPABASE_URL.strip().rstrip("/")
        # Auto-derive https://<ref>.supabase.co from Supabase pooler URL if available
        db_url = self.DATABASE_URL or self.SUPABASE_DB_URL
        if "postgres." in db_url and "supabase" in db_url:
            try:
                after_proto = db_url.split("postgres.", 1)[1]
                project_ref = after_proto.split(":", 1)[0].split("@", 1)[0].strip()
                if project_ref:
                    return f"https://{project_ref}.supabase.co"
            except Exception:
                pass
        return ""

    @property
    def POSTGRES_URL(self) -> str:
        url = self.DATABASE_URL or self.SUPABASE_DB_URL
        if not url:
            return ""
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+psycopg2://", 1)
        elif url.startswith("postgresql://") and not url.startswith("postgresql+"):
            url = url.replace("postgresql://", "postgresql+psycopg2://", 1)
        return url

    @property
    def MYSQL_URL(self) -> str:
        return f"mysql+pymysql://{self.MYSQL_USER}:{self.MYSQL_PASSWORD}@{self.MYSQL_HOST}:{self.MYSQL_PORT}/{self.MYSQL_DATABASE}"

    @property
    def SQLITE_URL(self) -> str:
        return f"sqlite:///./{self.SQLITE_DB_PATH}"

    # Storage paths
    UPLOAD_DIR: str = os.getenv("UPLOAD_DIR", "static/uploads")
    INSPECTION_DIR: str = os.getenv("INSPECTION_DIR", "static/inspections")

    # Geofence & Telemetry
    GOOGLE_MAPS_API_KEY: str = os.getenv("GOOGLE_MAPS_API_KEY", "")
    GEOFENCE_CENTER_LAT: float = float(os.getenv("GEOFENCE_CENTER_LAT", 37.7749))
    GEOFENCE_CENTER_LNG: float = float(os.getenv("GEOFENCE_CENTER_LNG", -122.4194))
    GEOFENCE_RADIUS_METERS: float = float(os.getenv("GEOFENCE_RADIUS_METERS", 400.0))
    SPEED_LIMIT_KMH: float = float(os.getenv("SPEED_LIMIT_KMH", 35.0))

    # Public Digital Ticket & Messaging (SMS / WhatsApp)
    PUBLIC_BASE_URL: str = os.getenv("PUBLIC_BASE_URL", "https://ai-powered-valet-transparency-and.onrender.com")
    SMS_PROVIDER: str = os.getenv("SMS_PROVIDER", "auto")  # auto, twilio, dev_fallback
    TWILIO_ACCOUNT_SID: str = os.getenv("TWILIO_ACCOUNT_SID", "")
    TWILIO_AUTH_TOKEN: str = os.getenv("TWILIO_AUTH_TOKEN", "")
    TWILIO_SMS_FROM: str = os.getenv("TWILIO_SMS_FROM", "")
    TWILIO_WHATSAPP_FROM: str = os.getenv("TWILIO_WHATSAPP_FROM", "")
    TICKET_MESSAGE_TEMPLATE: str = os.getenv(
        "TICKET_MESSAGE_TEMPLATE",
        "AI Valet Digital Ticket for {plate} ({brand_model}). Slot: {slot}. Pickup PIN: {pin}. Open your live ticket & request your car anytime: {ticket_url}"
    )

    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000",
        "*"
    ]

    class Config:
        case_sensitive = True

settings = Settings()
