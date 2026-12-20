from __future__ import annotations

import json
import urllib.error
import urllib.request

from ..config import Settings
from ..copywriter import build_short_script, format_eur
from ..models import Deal


def publish_to_tiktok(
    public_video_url: str,
    deal: Deal,
    settings: Settings,
    dry_run: bool = False,
) -> str | None:
    """Envía el vídeo-spot a TikTok vía Content Posting API oficial (borrador o directo)."""
    if dry_run or not settings.has_tiktok or not public_video_url:
        status = "DRY-RUN" if dry_run else "SIN CONFIGURAR"
        print(f"[TikTok:{status}] {deal.title[:55]}...")
        return None

    meta = build_short_script(deal, settings)
    price_now = format_eur(deal.price) or "OFERTA"
    pct = f"-{deal.discount_pct}% " if deal.discount_pct else ""
    title = f"🚨 {pct}{meta['short_name']} por {price_now} · Enlace en bio / Telegram @RadarChollo_es #chollos #ofertas #amazon"

    # Modo inbox (bandeja de borradores: funciona sin auditoría previa de TikTok)
    # o directo si la app ya está auditada (TIKTOK_DIRECT_PUBLISH=true)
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
            "source_info": {
                "source": "PULL_FROM_URL",
                "video_url": public_video_url,
            },
        }
    else:
        endpoint = "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/"
        payload = {
            "source_info": {
                "source": "PULL_FROM_URL",
                "video_url": public_video_url,
            }
        }

    try:
        req = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {settings.tiktok_access_token}",
                "Content-Type": "application/json; charset=UTF-8",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            res = json.loads(resp.read().decode("utf-8"))
        publish_id = res.get("data", {}).get("publish_id")
        mode_lbl = "público" if settings.tiktok_direct_publish else "borrador en app TikTok"
        print(f"[OK TikTok] Enviado ({mode_lbl}, publish_id={publish_id})")
        return publish_id
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")
        print(f"[ERROR TikTok] HTTP {exc.code}: {body[:300]}")
        return None
    except Exception as exc:
        print(f"[ERROR TikTok] {exc}")
        return None
