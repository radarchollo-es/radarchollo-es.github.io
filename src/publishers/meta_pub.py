from __future__ import annotations

import json
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from ..config import Settings
from ..copywriter import (
    build_facebook_photo_caption,
    build_short_script,
    build_smart_hashtags,
    format_eur,
    format_hashtags,
)
from ..models import Deal

GRAPH_FB_API = "https://graph.facebook.com/v21.0"
GRAPH_FB_VIDEO_API = "https://graph-video.facebook.com/v21.0"
GRAPH_IG_API = "https://graph.instagram.com/v21.0"


def _graph_request(path: str, params: dict[str, str], method: str = "POST", base_url: str = GRAPH_FB_API) -> dict:
    url = f"{base_url}/{path.lstrip('/')}"
    if method == "GET":
        qs = urllib.parse.urlencode(params)
        req = urllib.request.Request(f"{url}?{qs}", method="GET")
    else:
        data = urllib.parse.urlencode(params).encode("utf-8")
        req = urllib.request.Request(url, data=data, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _build_social_caption(deal: Deal, settings: Settings, platform: str = "instagram") -> str:
    meta = build_short_script(deal, settings)
    price_now = format_eur(deal.price) or "OFERTA"
    price_old = format_eur(deal.old_price)
    pct = f"-{deal.discount_pct}% " if deal.discount_pct else ""
    old_txt = f" (antes {price_old})" if price_old else ""
    tg = settings.telegram_channel_id or "@RadarChollo_es"
    site = (settings.site_url or "https://radarchollo-es.github.io").replace("https://", "")
    hashtags = format_hashtags(build_smart_hashtags(deal, settings, platform=platform))

    return (
        f"🚨 {pct}{meta['short_name']} por {price_now}{old_txt} en {deal.merchant}\n\n"
        f"👇 Guarda este chollo, menciona a quien lo necesite y comparte antes de que suba.\n"
        f"📲 Enlace directo en nuestro Telegram ({tg}) y en la bio ({site})\n\n"
        f"{hashtags}"
    )


def _resolve_page_token(page_id: str, token: str) -> str:
    """Si el token es un System User Token permanente, obtiene el Page Access Token al vuelo."""
    try:
        res = _graph_request(
            page_id,
            {"fields": "access_token", "access_token": token},
            method="GET",
            base_url=GRAPH_FB_API,
        )
        return str(res.get("access_token") or token)
    except Exception:
        return token


def publish_to_facebook_reel(
    video_path: Path | None,
    public_video_url: str,
    deal: Deal,
    settings: Settings,
    dry_run: bool = False,
) -> str | None:
    """Publica el vídeo-spot MP4 en la Página de Facebook (subida binaria directa a graph-video.facebook.com)."""
    if dry_run or not settings.has_facebook or (not video_path and not public_video_url):
        status = "DRY-RUN" if dry_run else "SIN CONFIGURAR"
        print(f"[Facebook:{status}] {deal.title[:55]}...")
        return None

    page_token = _resolve_page_token(settings.fb_page_id, settings.meta_access_token)
    caption = _build_social_caption(deal, settings, platform="facebook") + f"\n\n🛒 {deal.target_url}"
    title = build_short_script(deal, settings)["pinterest_title"]

    # Preferir subida directa binaria multipart (100% fiable, sin redirecciones de URL)
    if video_path and video_path.exists():
        url = f"{GRAPH_FB_VIDEO_API}/{settings.fb_page_id}/videos"
        try:
            import requests

            with video_path.open("rb") as fh:
                resp = requests.post(
                    url,
                    data={
                        "title": title,
                        "description": caption,
                        "access_token": page_token,
                    },
                    files={"source": (video_path.name, fh, "video/mp4")},
                    timeout=120,
                )
            if resp.status_code in (200, 201):
                vid_id = resp.json().get("id")
                print(f"[OK Facebook] Vídeo publicado en Página RadarChollo: https://www.facebook.com/{vid_id}")
                return vid_id
            print(f"[ERROR Facebook] HTTP {resp.status_code}: {resp.text[:300]}")
            return None
        except ImportError:
            try:
                boundary = f"fbpart_{uuid.uuid4().hex}"
                parts: list[bytes] = []
                for k, v in (
                    ("title", title),
                    ("description", caption),
                    ("access_token", page_token),
                ):
                    parts.append(
                        f"--{boundary}\r\n"
                        f'Content-Disposition: form-data; name="{k}"\r\n\r\n'
                        f"{v}\r\n".encode("utf-8")
                    )
                parts.append(
                    f"--{boundary}\r\n"
                    f'Content-Disposition: form-data; name="source"; filename="{video_path.name}"\r\n'
                    f"Content-Type: video/mp4\r\n\r\n".encode("utf-8")
                    + video_path.read_bytes()
                    + f"\r\n--{boundary}--\r\n".encode("utf-8")
                )
                body_bytes = b"".join(parts)
                req = urllib.request.Request(
                    url,
                    data=body_bytes,
                    headers={
                        "Content-Type": f"multipart/form-data; boundary={boundary}",
                        "Content-Length": str(len(body_bytes)),
                    },
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=180) as r:
                    res_json = json.loads(r.read().decode("utf-8"))
                vid_id = res_json.get("id")
                print(f"[OK Facebook] Vídeo publicado en Página RadarChollo: https://www.facebook.com/{vid_id}")
                return str(vid_id) if vid_id else None
            except urllib.error.HTTPError as exc:
                err_body = exc.read().decode("utf-8", errors="ignore")
                print(f"[ERROR Facebook] HTTP {exc.code}: {err_body[:300]}")
                return None
            except Exception as exc:
                print(f"[ERROR Facebook] {exc}")
                return None
        except Exception as exc:
            print(f"[ERROR Facebook] {exc}")
            return None

    try:
        res = _graph_request(
            f"{settings.fb_page_id}/videos",
            {
                "file_url": public_video_url,
                "description": caption,
                "access_token": page_token,
            },
            method="POST",
        )
        vid_id = res.get("id")
        print(f"[OK Facebook] Vídeo publicado en Página RadarChollo (id={vid_id})")
        return vid_id
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")
        print(f"[ERROR Facebook] HTTP {exc.code}: {body[:300]}")
        return None
    except Exception as exc:
        print(f"[ERROR Facebook] {exc}")
        return None


def publish_to_instagram_reel(
    public_video_url: str,
    deal: Deal,
    settings: Settings,
    dry_run: bool = False,
) -> str | None:
    """Publica el vídeo-spot MP4 como Instagram Reel vía API oficial (Instagram Login o Graph FB)."""
    if dry_run or not settings.has_instagram or not public_video_url:
        status = "DRY-RUN" if dry_run else "SIN CONFIGURAR"
        print(f"[Instagram Reels:{status}] {deal.title[:55]}...")
        return None

    # Preferir Instagram API con Instagram Login (graph.instagram.com) si existe IG_ACCESS_TOKEN
    use_ig_login = bool(settings.ig_access_token)
    token = settings.ig_access_token if use_ig_login else settings.meta_access_token
    base_url = GRAPH_IG_API if use_ig_login else GRAPH_FB_API
    ig_target = settings.ig_user_id or "me"

    caption = _build_social_caption(deal, settings, platform="instagram")
    try:
        # 1. Crear contenedor de Reel
        container = _graph_request(
            f"{ig_target}/media",
            {
                "media_type": "REELS",
                "video_url": public_video_url,
                "caption": caption,
                "share_to_feed": "true",
                "access_token": token,
            },
            method="POST",
            base_url=base_url,
        )
        creation_id = container.get("id")
        if not creation_id:
            print(f"[ERROR Instagram] Sin creation_id: {container}")
            return None

        # 2. Esperar a que Meta procese el vídeo (máx ~90s)
        for _ in range(18):
            time.sleep(5)
            status_res = _graph_request(
                creation_id,
                {"fields": "status_code", "access_token": token},
                method="GET",
                base_url=base_url,
            )
            code = status_res.get("status_code", "")
            if code == "FINISHED":
                break
            if code == "ERROR":
                print(f"[ERROR Instagram] Fallo procesando vídeo: {status_res}")
                return None

        # 3. Publicar Reel en el feed y pestaña Reels
        pub = _graph_request(
            f"{ig_target}/media_publish",
            {
                "creation_id": creation_id,
                "access_token": token,
            },
            method="POST",
            base_url=base_url,
        )
        media_id = pub.get("id")
        print(f"[OK Instagram Reel] Publicado (media_id={media_id})")
        return media_id
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")
        print(f"[ERROR Instagram] HTTP {exc.code}: {body[:300]}")
        return None
    except Exception as exc:
        print(f"[ERROR Instagram] {exc}")
        return None


def publish_deal_photo_to_facebook(
    deal: Deal,
    settings: Settings,
    dry_run: bool = False,
) -> str | None:
    """Publica un chollo con foto HD + enlace directo de afiliado y hashtags en la Página de Facebook."""
    if dry_run or not settings.has_facebook:
        status = "DRY-RUN" if dry_run else "SIN CONFIGURAR"
        print(f"[Facebook Photo:{status}] {deal.title[:55]}...")
        return None

    page_token = _resolve_page_token(settings.fb_page_id, settings.meta_access_token)
    caption = build_facebook_photo_caption(deal, settings)

    # 1. Publicar como foto nativa si el producto tiene imagen (mayor alcance orgánico en Facebook)
    if deal.image_url:
        try:
            res = _graph_request(
                f"{settings.fb_page_id}/photos",
                {
                    "url": deal.image_url,
                    "caption": caption,
                    "access_token": page_token,
                },
                method="POST",
                base_url=GRAPH_FB_API,
            )
            post_id = res.get("post_id") or res.get("id")
            print(f"[OK Facebook Photo] Publicado chollo con foto (id={post_id})")
            return str(post_id) if post_id else None
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="ignore")
            print(f"[WARN Facebook Photo] HTTP {exc.code}: {body[:200]} -> reintentando como enlace")
        except Exception as exc:
            print(f"[WARN Facebook Photo] {exc} -> reintentando como enlace")

    # 2. Fallback a publicación de enlace directo en /feed
    try:
        res = _graph_request(
            f"{settings.fb_page_id}/feed",
            {
                "message": caption,
                "link": deal.target_url,
                "access_token": page_token,
            },
            method="POST",
            base_url=GRAPH_FB_API,
        )
        post_id = res.get("id")
        print(f"[OK Facebook Feed] Publicado chollo con enlace (id={post_id})")
        return str(post_id) if post_id else None
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")
        print(f"[ERROR Facebook Feed] HTTP {exc.code}: {body[:300]}")
        return None
    except Exception as exc:
        print(f"[ERROR Facebook Feed] {exc}")
        return None
