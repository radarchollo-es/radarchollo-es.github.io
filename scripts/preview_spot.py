#!/usr/bin/env python3
"""Renderiza un vídeo-spot de muestra en local (output/preview_spot.mp4) sin subir nada a YouTube."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import OUTPUT_DIR, load_settings
from src.media.video_generator import _find_ffmpeg, generate_short_video
from src.models import Deal
from src.storage import DealStorage


def main() -> int:
    settings = load_settings()
    storage = DealStorage()
    published = storage.get_published_deals()

    # Usar un chollo real reciente (ej. Reloj Invicta Pro Diver) con precio anterior realista para lucir el efecto completo
    deal = next((d for d in published if "invicta" in d.title.lower()), None)
    if deal is None and published:
        deal = published[0]
    if deal is None:
        deal = Deal(
            deal_id="preview_demo",
            title="Reloj Invicta Pro Diver Cuarzo Japonés Acero Inoxidable",
            source_name="preview",
            original_url="https://www.amazon.es/dp/B009VLRX1S",
            affiliate_url="https://www.amazon.es/dp/B009VLRX1S?tag=radarchollo07-21",
            merchant="Amazon",
            asin="B009VLRX1S",
            price=57.11,
            old_price=99.90,
            image_url="https://static.chollometro.com/threads/raw/3mkpI/2118963_1/re/1024x1024/qt/90/2118963_1.jpg",
            category="otros_top",
            category_label="Relojes y Accesorios",
        )
    else:
        deal.deal_id = "preview_spot_v2"
        if deal.price:
            # Muestra con bajada >= 60% para probar el gancho "¿Error de precio?" y recorte 3D flotante
            deal.old_price = round(deal.price / 0.38, 2)
            deal.compute_discount()
        if deal.category == "otros_top" and "reloj" in deal.title.lower():
            deal.category_label = "Relojes y Estilo"

    import socket
    try:
        socket.getaddrinfo("speech.platform.bing.com", 443)
    except OSError:
        print("❌ Sin acceso de red para voz neuronal edge-tts / imagen HD.")
        return 1

    print(f"▶ Renderizando vídeo-spot V2 PRO para: {deal.title} ({deal.price}€ / antes {deal.old_price}€ / -{deal.discount_pct}%)")
    video_path, _, meta = generate_short_video(deal, settings, OUTPUT_DIR)
    if not video_path or not video_path.exists():
        print("❌ No se pudo generar el vídeo-spot.")
        return 1

    size_mb = video_path.stat().st_size / (1024 * 1024)
    from src.media.video_generator import _probe_audio_duration
    ffmpeg = _find_ffmpeg()
    real_dur = _probe_audio_duration(ffmpeg, video_path) if ffmpeg else 0.0
    print(f"✅ Vídeo-spot V2 PRO generado: {video_path} ({size_mb:.2f} MB | duración real={real_dur:.2f}s)")
    print(f"   Guion voz: {meta['voiceover']}")

    # Extraer 3 fotogramas clave (Gancho, Precio 3D, Cierre Menciona/Comparte)
    if ffmpeg and real_dur > 4:
        t1 = "1.3"
        t2 = f"{real_dur * 0.48:.2f}"
        t3 = f"{max(1.0, real_dur - 1.8):.2f}"
        for name, ts in (("frame_v2_s1.jpg", t1), ("frame_v2_s2.jpg", t2), ("frame_v2_s3.jpg", t3)):
            out_img = OUTPUT_DIR / name
            subprocess.run(
                [ffmpeg, "-y", "-ss", ts, "-i", str(video_path), "-frames:v", "1", "-q:v", "3", str(out_img)],
                capture_output=True,
            )
        print("📸 Fotogramas clave extraídos en output/frame_v2_s1.jpg, frame_v2_s2.jpg, frame_v2_s3.jpg")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
