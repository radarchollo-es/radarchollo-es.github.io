from __future__ import annotations

from ..config import Settings
from ..copywriter import build_x_post
from ..models import Deal


def publish_to_x(deal: Deal, settings: Settings, dry_run: bool = False) -> bool:
    """Publica un chollo en X (Twitter) usando la API oficial v2 (OAuth 1.0a)."""
    text = build_x_post(deal, settings)
    if dry_run or not settings.has_x:
        status = "DRY-RUN" if dry_run else "SIN CONFIGURAR"
        print(f"[X:{status}] {deal.title[:60]}...")
        return False

    try:
        from requests_oauthlib import OAuth1Session
    except ImportError:
        print("[WARN X] Falta requests-oauthlib. Instala requirements.txt para publicar en X.")
        return False

    try:
        oauth = OAuth1Session(
            settings.x_api_key,
            client_secret=settings.x_api_secret,
            resource_owner_key=settings.x_access_token,
            resource_owner_secret=settings.x_access_secret,
        )
        resp = oauth.post(
            "https://api.x.com/2/tweets",
            json={"text": text},
            timeout=15,
        )
        if resp.status_code in (200, 201):
            return True
        print(f"[ERROR X] HTTP {resp.status_code}: {resp.text[:250]}")
        return False
    except Exception as exc:
        print(f"[ERROR X] No se pudo publicar '{deal.title}': {exc}")
        return False
