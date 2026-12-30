#!/usr/bin/env python3
"""Orquestador principal de RadarChollo (100% automático).

Modos de uso:
  python3 scripts/run_pipeline.py --mode demo --dry-run
  python3 scripts/run_pipeline.py --mode deals
  python3 scripts/run_pipeline.py --mode short
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.affiliate import monetize_deal
from src.config import Settings, load_settings
from src.copywriter import build_telegram_html, build_x_post
from src.filter_engine import classify_and_score
from src.media.video_generator import generate_short_video
from src.models import Deal
from src.publishers.bluesky_pub import publish_to_bluesky
from src.publishers.meta_pub import (
    publish_deal_photo_to_facebook,
    publish_to_facebook_reel,
    publish_to_instagram_reel,
)
from src.publishers.pinterest_pub import publish_to_pinterest
from src.publishers.telegram_pub import publish_to_telegram
from src.publishers.tiktok_pub import publish_to_tiktok
from src.publishers.x_pub import publish_to_x
from src.publishers.youtube_pub import upload_youtube_short
from src.site_generator import generate_site
from src.sources.rss_source import fetch_rss_feed
from src.sources.sample_source import get_sample_deals
from src.storage import DealStorage


def run_deals_pipeline(
    settings: Settings,
    storage: DealStorage,
    demo: bool = False,
    dry_run: bool = False,
) -> int:
    candidates: list[tuple[Deal, int]] = []

    if demo:
        print("▶ Modo DEMO: cargando chollos de ejemplo...")
        for deal in get_sample_deals():
            candidates.append((deal, 15))
    else:
        feeds = [f for f in settings.brand.get("feeds", []) if f.get("enabled", True)]
        print(f"▶ Rastreo en vivo: consultando {len(feeds)} fuentes RSS...")
        for feed_cfg in feeds:
            fetched = fetch_rss_feed(feed_cfg)
            weight = int(feed_cfg.get("weight", 10))
            print(f"  · {feed_cfg.get('name')}: {len(fetched)} items leídos")
            for deal in fetched:
                candidates.append((deal, weight))

    # Pre-filtro rápido antes de resolver redirecciones HTTP
    brand = settings.brand
    min_price = float(brand.get("min_price_eur", 8.0))
    max_price = float(brand.get("max_price_eur", 1500.0))
    blocked = [b.lower() for b in brand.get("blocked_keywords", [])]

    to_resolve: list[tuple[Deal, int]] = []
    seen_initial_ids: set[str] = set()
    for deal, weight in candidates:
        if deal.deal_id in seen_initial_ids:
            continue
        seen_initial_ids.add(deal.deal_id)
        if not demo and storage.is_seen(deal):
            continue
        text = f"{deal.title} {deal.description}".lower()
        if any(b in text for b in blocked):
            continue
        if deal.price is not None and (deal.price < min_price or deal.price > max_price):
            continue
        to_resolve.append((deal, weight))

    # Resolver tienda real y afiliado en paralelo (mucho más rápido)
    if to_resolve:
        def _resolve_one(item: tuple[Deal, int]) -> tuple[Deal, int]:
            d, w = item
            monetize_deal(d, settings, resolve_redirects=not demo)
            return d, w

        if demo:
            resolved_items = [_resolve_one(it) for it in to_resolve]
        else:
            with ThreadPoolExecutor(max_workers=8) as pool:
                resolved_items = list(pool.map(_resolve_one, to_resolve))
    else:
        resolved_items = []

    approved: list[Deal] = []
    seen_batch_keys: set[str] = set()

    for deal, weight in resolved_items:
        dedup_key = deal.asin or deal.deal_id
        if dedup_key in seen_batch_keys:
            continue
        seen_batch_keys.add(dedup_key)

        ok, reason = classify_and_score(deal, settings, source_weight=weight)
        if not ok:
            if dry_run:
                print(f"  [DESCARTADO] {deal.title[:55]} -> {reason}")
            if not dry_run and not demo:
                storage.mark_seen(deal)
            continue

        approved.append(deal)

    # Ordenar por mejor combinación: monetizado + imagen real + score + (superventas o mega-descuento)
    approved.sort(
        key=lambda d: (
            d.is_monetized,
            bool(d.image_url),
            d.old_price is not None and d.price is not None,
            d.score,
            max(d.discount_pct or 0, min(95, (d.community_temp or 0) // 6)),
        ),
        reverse=True,
    )
    max_per_run = int(settings.brand.get("max_deals_per_run", 1))
    max_per_day = int(settings.brand.get("max_deals_per_day", 3))
    if demo:
        selected = approved
    else:
        remaining_today = storage.remaining_deals_quota_today(max_daily=max_per_day)
        limit_now = min(max_per_run, remaining_today)
        if limit_now <= 0:
            print(f"▶ Cupo diario de chollos TOP alcanzado ({max_per_day}/día). No se publica relleno.")
        selected = approved[:limit_now]

    print(f"▶ Chollos aprobados: {len(approved)} | Seleccionados para publicar: {len(selected)}")

    max_fb_photos = int(settings.brand.get("max_fb_photo_posts_per_run", 1))
    fb_min_interval = int(settings.brand.get("fb_photo_min_interval_minutes", 45))
    fb_photos_sent = 0

    for deal in selected:
        posted: list[str] = []
        if publish_to_telegram(deal, settings, dry_run=dry_run or demo):
            posted.append("telegram")
        if (
            fb_photos_sent < max_fb_photos
            and deal.is_monetized
            and (demo or dry_run or storage.can_post_fb_photo(fb_min_interval))
        ):
            if publish_deal_photo_to_facebook(deal, settings, dry_run=dry_run or demo):
                posted.append("facebook_photo")
                fb_photos_sent += 1
                if not dry_run and not demo:
                    storage.mark_fb_photo_posted()
        if publish_to_x(deal, settings, dry_run=dry_run or demo):
            posted.append("x")
        if publish_to_bluesky(deal, settings, dry_run=dry_run or demo):
            posted.append("bluesky")
        if publish_to_pinterest(deal, settings, dry_run=dry_run or demo):
            posted.append("pinterest")

        deal.channels_posted = posted
        if not dry_run and not demo:
            storage.record_published(
                deal,
                max_deals_on_site=int(settings.brand.get("max_deals_on_site", 60)),
            )
            storage.record_deal_published_today()

        print(
            f"  ✅ [Score {deal.score}] {deal.title[:65]} | "
            f"{deal.price}€ (-{deal.discount_pct}%) | {deal.merchant} | "
            f"Afiliado={'SI' if deal.is_monetized else 'NO'}"
        )

    if demo:
        site_deals = selected
        print("\n--- Ejemplo de post en Telegram ---")
        if selected:
            print(build_telegram_html(selected[0], settings))
        print("\n--- Ejemplo de post en X / Bluesky ---")
        if selected:
            print(build_x_post(selected[0], settings))
    else:
        if not dry_run:
            storage.save()
            site_deals = storage.get_published_deals()
        else:
            site_deals = selected or storage.get_published_deals()

    index_path = generate_site(site_deals, settings)
    print(f"\n🌐 Mini-web actualizada en: {index_path}")

    if demo and selected:
        video_path, card_path, _ = generate_short_video(selected[0], settings)
        print(f"🎬 Creatividad vertical 9:16 generada en: {card_path}")
        if video_path:
            print(f"🎥 Vídeo Short MP4 generado en: {video_path}")

    return len(selected)


def _host_mp4_for_social_apis(video_path: Path) -> str:
    """Sube el MP4 como asset público temporal en un Release fijo de GitHub (0€) para IG/FB/TikTok."""
    repo = os.getenv("GITHUB_REPOSITORY", "").strip()
    token = os.getenv("GITHUB_TOKEN", "").strip()
    if not (repo and token):
        return ""
    tag = "latest-spot"
    asset_name = "spot.mp4"
    env = {**os.environ, "GH_TOKEN": token}
    # Crear release si no existe y reemplazar spot.mp4
    subprocess.run(
        ["gh", "release", "create", tag, "--repo", repo, "--title", "Último vídeo-spot", "--notes", "Asset temporal para Instagram/Facebook/TikTok"],
        env=env,
        capture_output=True,
    )
    res = subprocess.run(
        ["gh", "release", "upload", tag, f"{video_path}#{asset_name}", "--repo", repo, "--clobber"],
        env=env,
        capture_output=True,
        text=True,
    )
    if res.returncode == 0:
        return f"https://github.com/{repo}/releases/download/{tag}/{asset_name}"
    print(f"[WARN Release Asset] {res.stderr[:200]}")
    return ""


def run_short_pipeline(
    settings: Settings,
    storage: DealStorage,
    dry_run: bool = False,
) -> int:
    pref_min = int(settings.brand.get("short_preferred_min_discount", 60))
    deal = storage.pick_best_deal_for_short(preferred_min_discount=pref_min)
    if deal is None:
        print("▶ No hay chollos pendientes para generar vídeo-spot.")
        return 0

    print(f"▶ Generando Short automático para: {deal.title} (Score {deal.score})")
    video_path, card_path, _ = generate_short_video(deal, settings)
    print(f"  · Tarjeta generada: {card_path}")

    if video_path:
        published_any = False

        # 1. YouTube Shorts (máx 6/día para respetar cuota gratuita de 10.000 unidades/día)
        max_yt_daily = int(settings.brand.get("max_youtube_shorts_per_day", 6))
        if dry_run or storage.can_upload_youtube_today(max_daily=max_yt_daily):
            video_id = upload_youtube_short(video_path, deal, settings, dry_run=dry_run)
            if video_id:
                published_any = True
                if not dry_run:
                    storage.record_youtube_upload_today()
        else:
            print(f"[YouTube Shorts:CUOTA] Límite diario alcanzado ({max_yt_daily}/día) -> continuando con Facebook/IG/TikTok.")

        # 2. Facebook Page + TikTok (subida binaria directa) + Instagram Reels (URL pública)
        if publish_to_facebook_reel(video_path, "", deal, settings, dry_run=dry_run):
            published_any = True
        if publish_to_tiktok(video_path, deal, settings, dry_run=dry_run):
            published_any = True

        needs_public_url = not dry_run and settings.has_instagram
        public_video_url = _host_mp4_for_social_apis(video_path) if needs_public_url else ""

        if publish_to_instagram_reel(public_video_url, deal, settings, dry_run=dry_run):
            published_any = True

        if published_any and not dry_run:
            storage.mark_short_generated(deal.deal_id)
            storage.save()
            return 1
        if dry_run:
            print(f"  · Vídeo generado en modo dry-run: {video_path}")
            return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="RadarChollo — Pipeline 100% automático")
    parser.add_argument(
        "--mode",
        choices=("deals", "short", "demo"),
        default="deals",
        help="Modo de ejecución: deals (chollos+web+redes), short (YouTube Short), demo (prueba offline)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simula la ejecución sin publicar en redes ni modificar data/state.json",
    )
    args = parser.parse_args()

    settings = load_settings()
    storage = DealStorage()

    if args.mode == "demo":
        run_deals_pipeline(settings, storage, demo=True, dry_run=True)
    elif args.mode == "deals":
        run_deals_pipeline(settings, storage, demo=False, dry_run=args.dry_run)
    elif args.mode == "short":
        run_short_pipeline(settings, storage, dry_run=args.dry_run)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
