import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.database.session import ACTIVE_DIALECT
from app.database.init_db import init_db

# Import all routers
from app.routes.auth_routes import router as auth_router
from app.routes.vehicle_routes import router as vehicle_router
from app.routes.ticket_routes import router as ticket_router
from app.routes.parking_routes import router as parking_router
from app.routes.inspection_routes import router as inspection_router
from app.routes.tracking_routes import router as tracking_router
from app.routes.security_routes import router as security_router
from app.routes.retrieval_routes import router as retrieval_router
from app.routes.prediction_routes import router as prediction_router
from app.routes.admin_routes import router as admin_router
from app.routes.notification_routes import router as notification_router
from app.routes.public_ticket_routes import router as public_ticket_router
from app.routes.payment_routes import router as payment_router
from app.services.supabase_auth_service import SupabaseAuthService

# Initialize FastAPI application
app = FastAPI(
    title="AI-Powered Valet Transparency and Vehicle Security Platform",
    description=(
        "Next-generation digital valet management platform powered by Artificial Intelligence, "
        "Computer Vision, GPS Geofencing, Joyride Anomaly Detection, and Predictive Vehicle Retrieval."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# CORS Configuration (wildcard origins must not enable credentials simultaneously)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static file serving (uploads, inspection comparisons, generated QR codes)
static_dir = Path("static")
static_dir.mkdir(parents=True, exist_ok=True)
(static_dir / "uploads").mkdir(parents=True, exist_ok=True)
(static_dir / "inspections").mkdir(parents=True, exist_ok=True)
(static_dir / "tickets").mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")

# Register API Routers
app.include_router(auth_router)
app.include_router(vehicle_router)
app.include_router(ticket_router)
app.include_router(parking_router)
app.include_router(inspection_router)
app.include_router(tracking_router)
app.include_router(security_router)
app.include_router(retrieval_router)
app.include_router(prediction_router)
app.include_router(admin_router)
app.include_router(notification_router)
app.include_router(public_ticket_router)
app.include_router(payment_router)

@app.on_event("startup")
def on_startup():
    """Verify tables and seed demo data on application boot."""
    init_db()

@app.get("/")
def root_status():
    return {
        "platform": "AI-Powered Valet Transparency and Vehicle Security Platform",
        "version": "1.0.0",
        "status": "online",
        "database_dialect": ACTIVE_DIALECT.upper(),
        "api_documentation": "/docs"
    }

@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "database_dialect": ACTIVE_DIALECT.upper(),
        "supabase_auth": "configured" if SupabaseAuthService.is_configured() else "postgres_jwt",
        "ai_modules": {
            "damage_detection": "active (YOLOv8 & OpenCV)",
            "geospatial_joyride": "active (Haversine & Ray-casting)",
            "predictive_retrieval": "active (Random Forest Regressor)"
        }
    }
