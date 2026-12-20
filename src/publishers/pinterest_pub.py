from __future__ import annotations

import json
import urllib.request

from ..config import Settings
from ..copywriter import build_short_script
from ..models import Deal


def publish_to_pinterest(deal: Deal, settings: Settings, dry_run: bool = False) -> bool:
    """Publica un Pin orgánico en Pinterest API v5 (ideal para Hogar, Cocina y Gadgets)."""
    if dry_run or not settings.has_pinterest:
        status = "DRY-RUN" if dry_run else "SIN CONFIGURAR"
        print(f"[Pinterest:{status}] {deal.title[:60]}...")
        return False

    if not deal.image_url:
        return False

    meta = build_short_script(deal, settings)
    link = deal.target_url
    payload = {
        "board_id": settings.pinterest_board_id,
        "title": meta["pinterest_title"],
        "description": meta["pinterest_description"],
        "link": link,
        "media_source": {
            "source_type": "image_url",
            "url": deal.image_url,
        },
    }
    try:
        req = urllib.request.Request(
            "https://api.pinterest.com/v5/pins",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {settings.pinterest_access_token}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status in (200, 201)
    except Exception as exc:
        print(f"[ERROR Pinterest] No se pudo publicar '{deal.title}': {exc}")
        return False
