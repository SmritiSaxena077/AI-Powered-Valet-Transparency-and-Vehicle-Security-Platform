import os
import tempfile
from pathlib import Path
from typing import Optional, Tuple
import requests

from app.core.config import settings


class StorageService:
    """
    Uploads vehicle inspection photos to Supabase Storage when configured
    (SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY), falling back cleanly to local disk.
    """

    @staticmethod
    def is_supabase_storage_configured() -> bool:
        return bool(settings.RESOLVED_SUPABASE_URL and settings.SUPABASE_SERVICE_ROLE_KEY)

    @staticmethod
    def save_vehicle_photo(local_path: Path, filename: str) -> Tuple[str, str]:
        """
        Saves already-written local file (needed for OpenCV inspection) and mirrors it
        to Supabase Storage if service role credentials are present.
        Returns (file_url_or_path, storage_backend).
        """
        static_path = f"/{settings.UPLOAD_DIR}/{filename}"
        if not StorageService.is_supabase_storage_configured():
            return static_path, "local"

        bucket = settings.SUPABASE_STORAGE_BUCKET
        upload_url = f"{settings.RESOLVED_SUPABASE_URL}/storage/v1/object/{bucket}/{filename}"
        headers = {
            "Authorization": f"Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}",
            "apikey": settings.SUPABASE_SERVICE_ROLE_KEY,
            "Content-Type": "image/jpeg",
            "x-upsert": "true",
        }
        try:
            with open(local_path, "rb") as fp:
                resp = requests.post(upload_url, headers=headers, data=fp.read(), timeout=15)
            if 200 <= resp.status_code < 300:
                public_url = f"{settings.RESOLVED_SUPABASE_URL}/storage/v1/object/public/{bucket}/{filename}"
                return public_url, "supabase_storage"
        except Exception as exc:
            print(f"[STORAGE] Supabase upload warning (using local path fallback): {exc}")

        return static_path, "local"

    @staticmethod
    def ensure_local_image_path(stored_path_or_url: str) -> Optional[str]:
        """
        Resolves an uploaded image reference (local static path or Supabase Storage URL)
        to a readable local file path for OpenCV inspection/comparison.
        """
        if not stored_path_or_url:
            return None
        raw = str(stored_path_or_url).strip()
        if not raw.startswith("http://") and not raw.startswith("https://"):
            rel = Path(raw.lstrip("/"))
            if rel.exists():
                return str(rel)
            filename = rel.name
            candidate = Path(settings.UPLOAD_DIR) / filename
            if candidate.exists():
                return str(candidate)
            return None

        # Check local UPLOAD_DIR cache first by filename
        filename = Path(raw.split("?")[0]).name
        local_candidate = Path(settings.UPLOAD_DIR) / filename
        if local_candidate.exists():
            return str(local_candidate)

        try:
            resp = requests.get(raw, timeout=15)
            if 200 <= resp.status_code < 300:
                cache_dir = Path(tempfile.gettempdir()) / "ai_valet_img_cache"
                cache_dir.mkdir(parents=True, exist_ok=True)
                cached = cache_dir / filename
                cached.write_bytes(resp.content)
                return str(cached)
        except Exception as exc:
            print(f"[STORAGE] Unable to fetch remote photo {raw}: {exc}")
        return None
