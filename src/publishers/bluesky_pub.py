from __future__ import annotations

import json
import urllib.request
from datetime import datetime, timezone

from ..config import Settings
from ..copywriter import build_x_post
from ..models import Deal


def _json_post(url: str, payload: dict, bearer: str | None = None) -> dict:
    headers = {"Content-Type": "application/json"}
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def publish_to_bluesky(deal: Deal, settings: Settings, dry_run: bool = False) -> bool:
    """Publica un chollo en Bluesky vía API oficial ATProto (100% gratis)."""
    text = build_x_post(deal, settings)[:295]
    if dry_run or not settings.has_bluesky:
        status = "DRY-RUN" if dry_run else "SIN CONFIGURAR"
        print(f"[Bluesky:{status}] {deal.title[:60]}...")
        return False

    try:
        session = _json_post(
            "https://bsky.social/xrpc/com.atproto.server.createSession",
            {
                "identifier": settings.bluesky_handle,
                "password": settings.bluesky_app_password,
            },
        )
        access_jwt = session["accessJwt"]
        did = session["did"]

        # Facet clicable para el enlace de afiliado
        facets = []
        url = deal.target_url
        idx = text.find(url)
        if idx != -1:
            byte_start = len(text[:idx].encode("utf-8"))
            byte_end = byte_start + len(url.encode("utf-8"))
            facets.append(
                {
                    "index": {"byteStart": byte_start, "byteEnd": byte_end},
                    "features": [{"$type": "app.bsky.richtext.facet#link", "uri": url}],
                }
            )

        record = {
            "$type": "app.bsky.feed.post",
            "text": text,
            "createdAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }
        if facets:
            record["facets"] = facets

        _json_post(
            "https://bsky.social/xrpc/com.atproto.repo.createRecord",
            {
                "repo": did,
                "collection": "app.bsky.feed.post",
                "record": record,
            },
            bearer=access_jwt,
        )
        return True
    except Exception as exc:
        print(f"[ERROR Bluesky] No se pudo publicar '{deal.title}': {exc}")
        return False
