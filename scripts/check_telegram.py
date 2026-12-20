#!/usr/bin/env python3
"""Verifica conexión con el bot de Telegram y publica un mensaje de bienvenida en el canal."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import load_settings
from src.publishers.telegram_pub import _telegram_api_call


def main() -> int:
    settings = load_settings()
    if not settings.has_telegram:
        print("Faltan TELEGRAM_BOT_TOKEN o TELEGRAM_CHANNEL_ID en .env")
        return 1

    me = _telegram_api_call(settings.telegram_bot_token, "getMe", {})
    print(f"Bot verificado: @{me['result']['username']}")

    text = (
        f"⚡ <b>¡Bienvenido a {settings.brand_name}!</b>\n\n"
        "Aquí publicaremos automáticamente los <b>mejores chollos, bajadas de precio y mínimos históricos</b> "
        "de Hogar, Cocina, Tecnología y Deporte en España.\n\n"
        "🔔 Activa las notificaciones del canal para no llegar tarde a los descuentos más fuertes."
    )
    try:
        resp = _telegram_api_call(
            settings.telegram_bot_token,
            "sendMessage",
            {
                "chat_id": settings.telegram_channel_id,
                "text": text,
                "parse_mode": "HTML",
            },
        )
    except Exception as exc:
        body = ""
        if hasattr(exc, "read"):
            body = exc.read().decode("utf-8", errors="ignore")
        print(f"Error al publicar en {settings.telegram_channel_id}: {exc} {body}")
        return 1
    msg_id = resp["result"]["message_id"]
    print(f"Mensaje de bienvenida publicado correctamente en {settings.telegram_channel_id} (message_id={msg_id})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
