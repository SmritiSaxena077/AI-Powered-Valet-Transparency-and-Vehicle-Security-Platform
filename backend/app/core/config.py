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
        if os.path.isabs(self.SQLITE_DB_PATH):
            return f"sqlite:///{self.SQLITE_DB_PATH}"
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
    PARKED_DRIFT_THRESHOLD_METERS: float = float(os.getenv("PARKED_DRIFT_THRESHOLD_METERS", 35.0))
    MAX_EXCURSION_METERS: float = float(os.getenv("MAX_EXCURSION_METERS", 800.0))
    GPS_DISCONNECT_TIMEOUT_SECONDS: int = int(os.getenv("GPS_DISCONNECT_TIMEOUT_SECONDS", 180))
    GPS_MAX_ACCEPTABLE_ACCURACY_METERS: float = float(os.getenv("GPS_MAX_ACCEPTABLE_ACCURACY_METERS", 40.0))

    # Governance, Localization & Billing
    SUPER_ADMIN_EMAIL: str = os.getenv("SUPER_ADMIN_EMAIL", "smritisaxena2007@gmail.com")
    SUPER_ADMIN_NAME: str = os.getenv("SUPER_ADMIN_NAME", "Smriti Saxena")
    STAFF_APPROVAL_REQUIRED: bool = os.getenv("STAFF_APPROVAL_REQUIRED", "true").lower() in ("true", "1", "yes")
    COMPANY_NAME: str = os.getenv("COMPANY_NAME", "AI Valet Pro")
    VALET_SUPPORT_PHONE: str = os.getenv("VALET_SUPPORT_PHONE", "+91 98765 00000")
    FACILITY_TZ_OFFSET_MINUTES: int = int(os.getenv("FACILITY_TZ_OFFSET_MINUTES", 330))
    VALET_BASE_FEE_INR: float = float(os.getenv("VALET_BASE_FEE_INR", 100.0))
    VALET_TAX_RATE_PCT: float = float(os.getenv("VALET_TAX_RATE_PCT", 18.0))

    # OTP Verification
    OTP_EXPIRY_MINUTES: int = int(os.getenv("OTP_EXPIRY_MINUTES", 5))
    OTP_MAX_ATTEMPTS: int = int(os.getenv("OTP_MAX_ATTEMPTS", 5))

    # Payment Gateways (optional; verified via signature/webhook)
    RAZORPAY_KEY_ID: str = os.getenv("RAZORPAY_KEY_ID", "")
    RAZORPAY_KEY_SECRET: str = os.getenv("RAZORPAY_KEY_SECRET", "")
    RAZORPAY_WEBHOOK_SECRET: str = os.getenv("RAZORPAY_WEBHOOK_SECRET", "")
    STRIPE_SECRET_KEY: str = os.getenv("STRIPE_SECRET_KEY", "")
    STRIPE_WEBHOOK_SECRET: str = os.getenv("STRIPE_WEBHOOK_SECRET", "")

    # Supabase Storage
    SUPABASE_STORAGE_BUCKET: str = os.getenv("SUPABASE_STORAGE_BUCKET", "vehicle-photos")

    # AI Vehicle Damage Detection (Roboflow Vision API & Local Trained Verifier)
    ROBOFLOW_API_KEY: str = os.getenv("ROBOFLOW_API_KEY", "")
    ROBOFLOW_MODEL_ID: str = os.getenv("ROBOFLOW_MODEL_ID", "")
    ROBOFLOW_API_URL: str = os.getenv("ROBOFLOW_API_URL", "https://serverless.roboflow.com")
    ROBOFLOW_CONFIDENCE: int = int(os.getenv("ROBOFLOW_CONFIDENCE", 45))
    DAMAGE_VERIFIER_MODEL_PATH: str = os.getenv(
        "DAMAGE_VERIFIER_MODEL_PATH",
        "ai_models/damage_detection/damage_verifier.joblib",
    )

    # Public Digital Ticket & Messaging (SMS / WhatsApp)
    PUBLIC_BASE_URL: str = os.getenv("PUBLIC_BASE_URL", "https://ai-powered-valet-transparency-and.onrender.com")
    SMS_PROVIDER: str = os.getenv("SMS_PROVIDER", "auto")  # auto, twilio, dev_fallback
    TWILIO_ACCOUNT_SID: str = os.getenv("TWILIO_ACCOUNT_SID", "")
    TWILIO_AUTH_TOKEN: str = os.getenv("TWILIO_AUTH_TOKEN", "")
    TWILIO_SMS_FROM: str = os.getenv("TWILIO_SMS_FROM", "")
    TWILIO_WHATSAPP_FROM: str = os.getenv("TWILIO_WHATSAPP_FROM", "")
    TICKET_MESSAGE_TEMPLATE: str = os.getenv(
        "TICKET_MESSAGE_TEMPLATE",
        "AI Valet Pro Ticket for {plate} ({brand_model}). Slot: {slot}. Open your live digital ticket & track/request your car anytime: {ticket_url}"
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
