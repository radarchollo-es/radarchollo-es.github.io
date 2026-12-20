from __future__ import annotations

import html
import io
import textwrap
import urllib.request
from pathlib import Path

from ..affiliate import USER_AGENT
from ..config import OUTPUT_DIR, Settings
from ..copywriter import format_eur
from ..models import Deal

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
]


def _load_font(size: int):
    from PIL import ImageFont

    for path in FONT_CANDIDATES:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _download_image(url: str) -> bytes | None:
    if not url or not url.startswith(("http://", "https://")):
        return None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.read()
    except Exception:
        return None


def generate_vertical_card_svg(deal: Deal, settings: Settings, out_path: Path) -> Path:
    """Fallback SVG 1080x1920 si Pillow no está instalado en local."""
    title_lines = textwrap.wrap(deal.title, width=28)[:3]
    price_now = format_eur(deal.price) or "OFERTA"
    price_old = format_eur(deal.old_price)
    badge = f"-{deal.discount_pct}% HOY" if deal.discount_pct else "CHOLLO TOP"

    title_svg = "\n".join(
        f'<text x="540" y="{1040 + i * 64}" text-anchor="middle" fill="#F8FAFC" '
        f'font-family="Arial, sans-serif" font-size="48" font-weight="700">{html.escape(line)}</text>'
        for i, line in enumerate(title_lines)
    )
    old_svg = (
        f'<text x="540" y="1430" text-anchor="middle" fill="#94A3B8" '
        f'font-family="Arial, sans-serif" font-size="52" text-decoration="line-through">'
        f'Antes {html.escape(price_old)}</text>'
        if price_old
        else ""
    )

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1920" viewBox="0 0 1080 1920">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#0F172A"/>
      <stop offset="100%" stop-color="#1E1B4B"/>
    </linearGradient>
  </defs>
  <rect width="1080" height="1920" fill="url(#bg)"/>
  <rect x="290" y="130" width="500" height="96" rx="48" fill="#EF4444"/>
  <text x="540" y="195" text-anchor="middle" fill="#FFFFFF" font-family="Arial, sans-serif" font-size="48" font-weight="800">{html.escape(badge)}</text>
  <rect x="115" y="280" width="850" height="650" rx="44" fill="#FFFFFF"/>
  <text x="540" y="615" text-anchor="middle" fill="#334155" font-family="Arial, sans-serif" font-size="42" font-weight="700">{html.escape(deal.merchant.upper())}</text>
  <text x="540" y="680" text-anchor="middle" fill="#64748B" font-family="Arial, sans-serif" font-size="30">{html.escape(deal.category_label)}</text>
  {title_svg}
  <text x="540" y="1350" text-anchor="middle" fill="#22C55E" font-family="Arial, sans-serif" font-size="128" font-weight="900">{html.escape(price_now)}</text>
  {old_svg}
  <rect x="130" y="1560" width="820" height="120" rx="60" fill="#FACC15"/>
  <text x="540" y="1635" text-anchor="middle" fill="#0F172A" font-family="Arial, sans-serif" font-size="40" font-weight="800">ENLACE EN DESCRIPCIÓN · {html.escape(settings.brand_name.upper())}</text>
</svg>"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(svg, encoding="utf-8")
    return out_path


def generate_vertical_card(
    deal: Deal,
    settings: Settings,
    output_dir: Path | None = None,
) -> Path:
    """Genera una tarjeta vertical 1080x1920 lista para YouTube Shorts, Reels o Pinterest."""
    dest_dir = output_dir or OUTPUT_DIR
    dest_dir.mkdir(parents=True, exist_ok=True)

    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return generate_vertical_card_svg(deal, settings, dest_dir / f"{deal.deal_id}.svg")

    W, H = 1080, 1920
    img = Image.new("RGB", (W, H), (15, 23, 42))
    draw = ImageDraw.Draw(img)

    # Fondo degradado oscuro moderno
    for y in range(H):
        ratio = y / H
        r = int(15 + (30 - 15) * ratio)
        g = int(23 + (27 - 23) * ratio)
        b = int(42 + (75 - 42) * ratio)
        draw.line([(0, y), (W, y)], fill=(r, g, b))

    # Pastilla superior de descuento
    badge_text = f"-{deal.discount_pct}% CHOLLO" if deal.discount_pct else "OFERTA TOP"
    draw.rounded_rectangle([240, 110, 840, 215], radius=52, fill=(239, 68, 68))
    f_badge = _load_font(50)
    draw.text((W // 2, 162), badge_text, fill=(255, 255, 255), font=f_badge, anchor="mm")

    # Tarjeta blanca de imagen de producto
    card_box = [110, 270, 970, 930]
    draw.rounded_rectangle(card_box, radius=42, fill=(255, 255, 255))

    img_bytes = _download_image(deal.image_url)
    if img_bytes:
        try:
            prod = Image.open(io.BytesIO(img_bytes)).convert("RGBA")
            prod.thumbnail((780, 580))
            px = (W - prod.width) // 2
            py = 270 + (660 - prod.height) // 2
            bg_white = Image.new("RGB", prod.size, (255, 255, 255))
            bg_white.paste(prod, mask=prod.split()[3] if prod.mode == "RGBA" else None)
            img.paste(bg_white, (px, py))
        except Exception:
            img_bytes = None

    if not img_bytes:
        f_store = _load_font(54)
        f_cat = _load_font(34)
        draw.text((W // 2, 570), deal.merchant.upper(), fill=(15, 23, 42), font=f_store, anchor="mm")
        draw.text((W // 2, 645), deal.category_label, fill=(100, 116, 139), font=f_cat, anchor="mm")

    # Título envuelto
    f_title = _load_font(46)
    lines = textwrap.wrap(deal.title, width=30)[:3]
    y_cursor = 1020
    for line in lines:
        draw.text((W // 2, y_cursor), line, fill=(248, 250, 252), font=f_title, anchor="mm")
        y_cursor += 64

    # Precio actual enorme + anterior tachado
    price_now = format_eur(deal.price) or "VER PRECIO"
    f_price = _load_font(126)
    draw.text((W // 2, 1320), price_now, fill=(34, 197, 94), font=f_price, anchor="mm")

    if deal.old_price is not None and deal.price is not None and deal.old_price > deal.price:
        old_txt = f"Antes {format_eur(deal.old_price)}"
        f_old = _load_font(48)
        draw.text((W // 2, 1435), old_txt, fill=(148, 163, 184), font=f_old, anchor="mm")
        bbox = draw.textbbox((W // 2, 1435), old_txt, font=f_old, anchor="mm")
        mid_y = (bbox[1] + bbox[3]) // 2
        draw.line([(bbox[0] - 10, mid_y), (bbox[2] + 10, mid_y)], fill=(239, 68, 68), width=5)

    # CTA inferior
    draw.rounded_rectangle([110, 1555, 970, 1685], radius=64, fill=(250, 204, 21))
    f_cta = _load_font(38)
    draw.text(
        (W // 2, 1620),
        f"LINK EN DESCRIPCIÓN · {settings.brand_name.upper()}",
        fill=(15, 23, 42),
        font=f_cta,
        anchor="mm",
    )

    # Pie de marca
    f_foot = _load_font(30)
    draw.text(
        (W // 2, 1760),
        f"Tienda: {deal.merchant} · Síguenos para más chollos diarios",
        fill=(203, 213, 225),
        font=f_foot,
        anchor="mm",
    )

    out_path = dest_dir / f"{deal.deal_id}.png"
    img.save(out_path, format="PNG", optimize=True)
    return out_path
