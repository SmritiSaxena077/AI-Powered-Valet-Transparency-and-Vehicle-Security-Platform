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

    # Database
    DB_DIALECT: str = os.getenv("DB_DIALECT", "sqlite")
    DATABASE_URL: str = os.getenv("DATABASE_URL", "")
    SUPABASE_DB_URL: str = os.getenv("SUPABASE_DB_URL", "")
    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
    SUPABASE_KEY: str = os.getenv("SUPABASE_KEY", "")
    MYSQL_HOST: str = os.getenv("MYSQL_HOST", "localhost")
    MYSQL_PORT: int = int(os.getenv("MYSQL_PORT", 3306))
    MYSQL_USER: str = os.getenv("MYSQL_USER", "root")
    MYSQL_PASSWORD: str = os.getenv("MYSQL_PASSWORD", "password")
    MYSQL_DATABASE: str = os.getenv("MYSQL_DATABASE", "ai_valet_db")
    SQLITE_DB_PATH: str = os.getenv("SQLITE_DB_PATH", "ai_valet.db")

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
