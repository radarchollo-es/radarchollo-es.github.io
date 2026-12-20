#!/usr/bin/env python3
"""Asistente OAuth 2.0 (solo stdlib) para obtener YOUTUBE_REFRESH_TOKEN una única vez."""
from __future__ import annotations

import http.server
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import load_settings

REDIRECT_URI = "http://localhost:8765/callback"
SCOPE = "https://www.googleapis.com/auth/youtube.upload"


def main() -> int:
    settings = load_settings()
    client_id = settings.youtube_client_id
    client_secret = settings.youtube_client_secret
    if not client_id or not client_secret:
        print("Faltan YOUTUBE_CLIENT_ID y YOUTUBE_CLIENT_SECRET en .env")
        return 1

    auth_url = (
        "https://accounts.google.com/o/oauth2/v2/auth?"
        + urllib.parse.urlencode(
            {
                "client_id": client_id,
                "redirect_uri": REDIRECT_URI,
                "response_type": "code",
                "scope": SCOPE,
                "access_type": "offline",
                "prompt": "consent select_account",
            }
        )
    )
    print("\nAbre esta URL en tu navegador y elige el canal de marca 'RadarChollo':\n", flush=True)
    print(auth_url, flush=True)
    print("\nEsperando confirmación en http://localhost:8765/callback ...", flush=True)

    auth_code: dict[str, str] = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            if "code" in qs:
                auth_code["code"] = qs["code"][0]
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(
                    "<h1>¡Listo! YouTube conectado con RadarChollo.</h1><p>Puedes cerrar esta pestaña.</p>".encode("utf-8")
                )
            else:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b"Falta el parametro code.")

        def log_message(self, format: str, *args) -> None:
            return

    server = http.server.HTTPServer(("127.0.0.1", 8765), Handler)
    server.handle_request()
    code = auth_code.get("code", "")
    if not code:
        print("No se recibió código de autorización.")
        return 1

    data = urllib.parse.urlencode(
        {
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": REDIRECT_URI,
            "grant_type": "authorization_code",
        }
    ).encode("utf-8")
    req = urllib.request.Request("https://oauth2.googleapis.com/token", data=data, method="POST")
    with urllib.request.urlopen(req, timeout=15) as resp:
        tokens = json.loads(resp.read().decode("utf-8"))

    refresh_token = tokens.get("refresh_token", "")
    if not refresh_token:
        print("Respuesta sin refresh_token:", tokens)
        return 1

    env_path = ROOT / ".env"
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8").splitlines()
        updated = []
        replaced = False
        for line in lines:
            if line.startswith("YOUTUBE_REFRESH_TOKEN="):
                updated.append(f"YOUTUBE_REFRESH_TOKEN={refresh_token}")
                replaced = True
            else:
                updated.append(line)
        if not replaced:
            updated.append(f"YOUTUBE_REFRESH_TOKEN={refresh_token}")
        env_path.write_text("\n".join(updated) + "\n", encoding="utf-8")

    print("\n✅ YOUTUBE_REFRESH_TOKEN obtenido y guardado en .env correctamente.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
