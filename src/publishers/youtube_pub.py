from __future__ import annotations

from pathlib import Path

from ..config import Settings
from ..copywriter import build_short_script
from ..models import Deal


def upload_youtube_short(
    video_path: Path,
    deal: Deal,
    settings: Settings,
    dry_run: bool = False,
) -> str | None:
    """Sube un MP4 vertical 9:16 a YouTube Shorts mediante YouTube Data API v3."""
    meta = build_short_script(deal, settings)
    if dry_run or not settings.has_youtube:
        status = "DRY-RUN" if dry_run else "SIN CONFIGURAR"
        print(f"[YouTube Shorts:{status}] {meta['youtube_title']} ({video_path.name})")
        return None

    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
    except ImportError:
        print(
            "[WARN YouTube] Faltan google-api-python-client / google-auth. "
            "Instala requirements.txt para subir YouTube Shorts."
        )
        return None

    try:
        creds = Credentials(
            token=None,
            refresh_token=settings.youtube_refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=settings.youtube_client_id,
            client_secret=settings.youtube_client_secret,
            scopes=["https://www.googleapis.com/auth/youtube.upload"],
        )
        youtube = build("youtube", "v3", credentials=creds)
        body = {
            "snippet": {
                "title": meta["youtube_title"],
                "description": meta["youtube_description"],
                "tags": meta.get("youtube_tags") or ["chollos", "ofertas", "amazon", "descuentos", "ahorro", "shorts"],
                "categoryId": "22",  # People & Blogs / Shopping
                "defaultLanguage": "es",
            },
            "status": {
                "privacyStatus": "public",
                "selfDeclaredMadeForKids": False,
            },
        }
        media = MediaFileUpload(str(video_path), mimetype="video/mp4", resumable=True)
        request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
        response = request.execute()
        video_id = response.get("id")
        print(f"[OK YouTube Short] Subido: https://youtube.com/shorts/{video_id}")
        return video_id
    except Exception as exc:
        print(f"[ERROR YouTube] No se pudo subir Short para '{deal.title}': {exc}")
        return None
