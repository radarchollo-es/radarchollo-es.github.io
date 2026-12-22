from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from ..config import Settings
from ..copywriter import build_short_script
from ..models import Deal


def _refresh_google_access_token(settings: Settings) -> str:
    data = urllib.parse.urlencode(
        {
            "client_id": settings.youtube_client_id,
            "client_secret": settings.youtube_client_secret,
            "refresh_token": settings.youtube_refresh_token,
            "grant_type": "refresh_token",
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://oauth2.googleapis.com/token",
        data=data,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    return str(res.get("access_token") or "")


def _upload_youtube_via_urllib(video_path: Path, body: dict, settings: Settings) -> str | None:
    """Subida multipart directa a YouTube Data API v3 sin dependencias externas."""
    access_token = _refresh_google_access_token(settings)
    if not access_token:
        print("[ERROR YouTube] No se pudo refrescar access_token de Google.")
        return None

    boundary = f"radarchollo_{uuid.uuid4().hex}"
    meta_bytes = json.dumps(body, ensure_ascii=False).encode("utf-8")
    video_bytes = video_path.read_bytes()

    payload = (
        f"--{boundary}\r\n"
        f"Content-Type: application/json; charset=UTF-8\r\n\r\n"
    ).encode("utf-8") + meta_bytes + (
        f"\r\n--{boundary}\r\n"
        f"Content-Type: video/mp4\r\n\r\n"
    ).encode("utf-8") + video_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

    req = urllib.request.Request(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=multipart&part=snippet,status",
        data=payload,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": f"multipart/related; boundary={boundary}",
            "Content-Length": str(len(payload)),
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    video_id = res.get("id")
    if video_id:
        print(f"[OK YouTube Short] Subido: https://youtube.com/shorts/{video_id}")
        return str(video_id)
    print(f"[ERROR YouTube] Respuesta sin id: {res}")
    return None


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

    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload

        creds = Credentials(
            token=None,
            refresh_token=settings.youtube_refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=settings.youtube_client_id,
            client_secret=settings.youtube_client_secret,
            scopes=["https://www.googleapis.com/auth/youtube.upload"],
        )
        youtube = build("youtube", "v3", credentials=creds)
        media = MediaFileUpload(str(video_path), mimetype="video/mp4", resumable=True)
        request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
        response = request.execute()
        video_id = response.get("id")
        print(f"[OK YouTube Short] Subido: https://youtube.com/shorts/{video_id}")
        return video_id
    except ImportError:
        try:
            return _upload_youtube_via_urllib(video_path, body, settings)
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="ignore")
            print(f"[ERROR YouTube] HTTP {exc.code}: {err_body[:300]}")
            return None
        except Exception as exc:
            print(f"[ERROR YouTube] No se pudo subir Short para '{deal.title}': {exc}")
            return None
    except Exception as exc:
        print(f"[ERROR YouTube] No se pudo subir Short para '{deal.title}': {exc}")
        return None
