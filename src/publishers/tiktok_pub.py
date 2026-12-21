from __future__ import annotations

import json
from pathlib import Path
import urllib.error
import urllib.parse
import urllib.request

from ..config import Settings
from ..copywriter import build_short_script, build_smart_hashtags, format_eur, format_hashtags
from ..models import Deal


def _refresh_tiktok_access_token(settings: Settings) -> str:
    """Obtiene un access_token fresco (24h) a partir del TIKTOK_REFRESH_TOKEN (365 días)."""
    if settings.tiktok_client_key and settings.tiktok_client_secret and settings.tiktok_refresh_token:
        data = urllib.parse.urlencode(
            {
                "client_key": settings.tiktok_client_key,
                "client_secret": settings.tiktok_client_secret,
                "grant_type": "refresh_token",
                "refresh_token": settings.tiktok_refresh_token,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            "https://open.tiktokapis.com/v2/oauth/token/",
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            res = json.loads(resp.read().decode("utf-8"))
        token = str(res.get("access_token") or "")
        if token:
            return token
    return settings.tiktok_access_token


def publish_to_tiktok(
    video_path: Path | None,
    deal: Deal,
    settings: Settings,
    dry_run: bool = False,
) -> str | None:
    """Sube el vídeo-spot MP4 binario directo a TikTok vía Content Posting API (FILE_UPLOAD)."""
    if dry_run or not settings.has_tiktok or not video_path or not video_path.exists():
        status = "DRY-RUN" if dry_run else "SIN CONFIGURAR"
        print(f"[TikTok:{status}] {deal.title[:55]}...")
        return None

    try:
        access_token = _refresh_tiktok_access_token(settings)
        if not access_token:
            print("[ERROR TikTok] No se pudo obtener access_token válido.")
            return None

        video_bytes = video_path.read_bytes()
        video_size = len(video_bytes)

        meta = build_short_script(deal, settings)
        price_now = format_eur(deal.price) or "OFERTA"
        pct = f"-{deal.discount_pct}% " if deal.discount_pct else ""
        tags = format_hashtags(build_smart_hashtags(deal, settings, platform="tiktok"))
        title = (
            f"🚨 {pct}{meta['short_name']} por {price_now} · "
            f"Enlace en bio / Telegram @RadarChollo_es {tags}"
        )

        source_info = {
            "source": "FILE_UPLOAD",
            "video_size": video_size,
            "chunk_size": video_size,
            "total_chunk_count": 1,
        }

        if settings.tiktok_direct_publish:
            endpoint = "https://open.tiktokapis.com/v2/post/publish/video/init/"
            payload = {
                "post_info": {
                    "title": title[:150],
                    "privacy_level": "PUBLIC_TO_EVERYONE",
                    "disable_duet": False,
                    "disable_comment": False,
                    "disable_stitch": False,
                },
                "source_info": source_info,
            }
        else:
            endpoint = "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/"
            payload = {"source_info": source_info}

        # 1. Inicializar subida binaria directa
        init_req = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json; charset=UTF-8",
            },
            method="POST",
        )
        with urllib.request.urlopen(init_req, timeout=30) as resp:
            init_res = json.loads(resp.read().decode("utf-8"))

        data_obj = init_res.get("data", {})
        upload_url = data_obj.get("upload_url")
        publish_id = data_obj.get("publish_id")
        if not upload_url:
            print(f"[ERROR TikTok] Sin upload_url en respuesta: {init_res}")
            return None

        # 2. Subir binario MP4 con PUT Content-Range
        put_req = urllib.request.Request(
            upload_url,
            data=video_bytes,
            headers={
                "Content-Type": "video/mp4",
                "Content-Length": str(video_size),
                "Content-Range": f"bytes 0-{video_size - 1}/{video_size}",
            },
            method="PUT",
        )
        with urllib.request.urlopen(put_req, timeout=120) as put_resp:
            if put_resp.status not in (200, 201, 204):
                print(f"[ERROR TikTok PUT] HTTP {put_resp.status}")
                return None

        mode_lbl = "público" if settings.tiktok_direct_publish else "borrador en bandeja TikTok"
        print(f"[OK TikTok] Subido ({mode_lbl}, publish_id={publish_id})")
        return publish_id
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")
        print(f"[ERROR TikTok] HTTP {exc.code}: {body[:300]}")
        return None
    except Exception as exc:
        print(f"[ERROR TikTok] {exc}")
        return None
