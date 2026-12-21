#!/usr/bin/env python3
"""Intercambia un código OAuth de TikTok por TIKTOK_REFRESH_TOKEN (365 días) y lo guarda en .env."""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import load_settings

REDIRECT_URI = "https://radarchollo-es.github.io/callback"


def main() -> int:
    settings = load_settings()
    if not (settings.tiktok_client_key and settings.tiktok_client_secret):
        print("Faltan TIKTOK_CLIENT_KEY y TIKTOK_CLIENT_SECRET en .env")
        return 1

    if len(sys.argv) < 2:
        auth_url = (
            "https://www.tiktok.com/v2/auth/authorize/?"
            + urllib.parse.urlencode(
                {
                    "client_key": settings.tiktok_client_key,
                    "scope": "user.info.basic,video.upload",
                    "response_type": "code",
                    "redirect_uri": REDIRECT_URI,
                    "state": "radarchollo2026",
                }
            )
        )
        print("URL de autorización TikTok:\n")
        print(auth_url)
        return 0

    code = urllib.parse.unquote(sys.argv[1].strip())
    data = urllib.parse.urlencode(
        {
            "client_key": settings.tiktok_client_key,
            "client_secret": settings.tiktok_client_secret,
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": REDIRECT_URI,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://open.tiktokapis.com/v2/oauth/token/",
        data=data,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            tokens = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        print(f"Error HTTP {exc.code}: {exc.read().decode('utf-8', errors='ignore')}")
        return 1

    refresh_token = tokens.get("refresh_token", "")
    access_token = tokens.get("access_token", "")
    if not refresh_token:
        print("Respuesta sin refresh_token:", tokens)
        return 1

    env_path = ROOT / ".env"
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8").splitlines()
        out = []
        for line in lines:
            if line.startswith("TIKTOK_REFRESH_TOKEN="):
                out.append(f"TIKTOK_REFRESH_TOKEN={refresh_token}")
            elif line.startswith("TIKTOK_ACCESS_TOKEN="):
                out.append(f"TIKTOK_ACCESS_TOKEN={access_token}")
            else:
                out.append(line)
        env_path.write_text("\n".join(out) + "\n", encoding="utf-8")

    print("✅ TIKTOK_REFRESH_TOKEN (365 días) obtenido y guardado en .env.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
