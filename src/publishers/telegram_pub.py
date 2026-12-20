from __future__ import annotations

import json
import urllib.error
import urllib.request

from ..config import Settings
from ..copywriter import build_telegram_html
from ..models import Deal


def _telegram_api_call(bot_token: str, method: str, payload: dict) -> dict:
    url = f"https://api.telegram.org/bot{bot_token}/{method}"
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def publish_to_telegram(deal: Deal, settings: Settings, dry_run: bool = False) -> bool:
    """Publica un chollo en el canal de Telegram con botón inline directo."""
    caption = build_telegram_html(deal, settings)
    button_text = f"🛒 Ver oferta en {deal.merchant}"
    reply_markup = {
        "inline_keyboard": [[{"text": button_text, "url": deal.target_url}]]
    }

    if dry_run or not settings.has_telegram:
        status = "DRY-RUN" if dry_run else "SIN CONFIGURAR"
        print(f"[Telegram:{status}] {deal.title} -> {deal.target_url}")
        return False

    try:
        if deal.image_url:
            try:
                _telegram_api_call(
                    settings.telegram_bot_token,
                    "sendPhoto",
                    {
                        "chat_id": settings.telegram_channel_id,
                        "photo": deal.image_url,
                        "caption": caption[:1024],
                        "parse_mode": "HTML",
                        "reply_markup": reply_markup,
                    },
                )
                return True
            except urllib.error.URLError:
                # Fallback a mensaje de texto si la imagen falla en Telegram
                pass

        _telegram_api_call(
            settings.telegram_bot_token,
            "sendMessage",
            {
                "chat_id": settings.telegram_channel_id,
                "text": caption,
                "parse_mode": "HTML",
                "disable_web_page_preview": False,
                "reply_markup": reply_markup,
            },
        )
        return True
    except Exception as exc:
        print(f"[ERROR Telegram] No se pudo publicar '{deal.title}': {exc}")
        return False


def notify_admin(message: str, settings: Settings) -> None:
    """Envía un aviso opcional al chat privado del propietario."""
    if not (settings.telegram_bot_token and settings.telegram_admin_chat_id):
        return
    try:
        _telegram_api_call(
            settings.telegram_bot_token,
            "sendMessage",
            {
                "chat_id": settings.telegram_admin_chat_id,
                "text": message,
                "parse_mode": "HTML",
            },
        )
    except Exception:
        pass
