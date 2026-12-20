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


def _draw_gradient(img, top_rgb: tuple[int, int, int], bot_rgb: tuple[int, int, int]) -> None:
    from PIL import ImageDraw

    draw = ImageDraw.Draw(img)
    w, h = img.size
    for y in range(h):
        ratio = y / max(h - 1, 1)
        r = int(top_rgb[0] + (bot_rgb[0] - top_rgb[0]) * ratio)
        g = int(top_rgb[1] + (bot_rgb[1] - top_rgb[1]) * ratio)
        b = int(top_rgb[2] + (bot_rgb[2] - top_rgb[2]) * ratio)
        draw.line([(0, y), (w, y)], fill=(r, g, b))


def _paste_product(img, img_bytes: bytes | None, box: tuple[int, int, int, int], deal: Deal) -> None:
    from PIL import Image, ImageDraw

    draw = ImageDraw.Draw(img)
    x1, y1, x2, y2 = box
    draw.rounded_rectangle([x1, y1, x2, y2], radius=44, fill=(255, 255, 255))
    bw, bh = x2 - x1, y2 - y1

    if img_bytes:
        try:
            prod = Image.open(io.BytesIO(img_bytes)).convert("RGBA")
            prod.thumbnail((bw - 80, bh - 80))
            px = x1 + (bw - prod.width) // 2
            py = y1 + (bh - prod.height) // 2
            bg_white = Image.new("RGB", prod.size, (255, 255, 255))
            bg_white.paste(prod, mask=prod.split()[3] if prod.mode == "RGBA" else None)
            img.paste(bg_white, (px, py))
            return
        except Exception:
            pass

    f_store = _load_font(56)
    f_cat = _load_font(34)
    cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
    draw.text((cx, cy - 30), deal.merchant.upper(), fill=(15, 23, 42), font=f_store, anchor="mm")
    draw.text((cx, cy + 40), deal.category_label, fill=(100, 116, 139), font=f_cat, anchor="mm")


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


def generate_spot_frames(
    deal: Deal,
    settings: Settings,
    output_dir: Path | None = None,
) -> list[Path]:
    """Genera 3 escenas 1080x1920 estilo vídeo-spot comercial (Gancho, Producto+Precio, CTA)."""
    dest_dir = output_dir or OUTPUT_DIR
    dest_dir.mkdir(parents=True, exist_ok=True)

    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return [generate_vertical_card_svg(deal, settings, dest_dir / f"{deal.deal_id}.svg")]

    W, H = 1080, 1920
    img_bytes = _download_image(deal.image_url)
    price_now = format_eur(deal.price) or "VER PRECIO"
    badge_text = f"-{deal.discount_pct}% HOY" if deal.discount_pct else "CHOLLO FLASH"

    # --- ESCENA 1: GANCHO VIRAL DE IMPACTO (PALETA OASSIUM: ANTRACITA + NARANJA + BLANCO) ---
    s1 = Image.new("RGB", (W, H), (18, 18, 18))
    _draw_gradient(s1, (48, 22, 12), (18, 18, 18))
    d1 = ImageDraw.Draw(s1)

    d1.rounded_rectangle([140, 150, 940, 275], radius=62, fill=(234, 114, 61))
    d1.text((W // 2, 212), "ALERTA DE CHOLLO EN AMAZON", fill=(255, 255, 255), font=_load_font(44), anchor="mm")

    d1.text((W // 2, 410), badge_text, fill=(255, 255, 255), font=_load_font(128), anchor="mm")
    _paste_product(s1, img_bytes, (120, 540, 960, 1280), deal)

    hook_lines = textwrap.wrap(deal.title, width=26)[:2]
    y_h = 1410
    for line in hook_lines:
        d1.text((W // 2, y_h), line, fill=(255, 255, 255), font=_load_font(50), anchor="mm")
        y_h += 68

    d1.rounded_rectangle([240, 1620, 840, 1720], radius=50, fill=(255, 255, 255))
    d1.text((W // 2, 1670), "MIRA ESTE PRECIO 👇", fill=(26, 26, 26), font=_load_font(42), anchor="mm")

    p1 = dest_dir / f"{deal.deal_id}_scene1.png"
    s1.save(p1, format="PNG", optimize=True)

    # --- ESCENA 2: PRODUCTO + PRECIO TACHADO + AHORRO ---
    s2 = Image.new("RGB", (W, H), (18, 18, 18))
    _draw_gradient(s2, (26, 26, 26), (14, 14, 14))
    d2 = ImageDraw.Draw(s2)

    d2.rounded_rectangle([240, 110, 840, 210], radius=50, fill=(234, 88, 25))
    d2.text((W // 2, 160), f"{badge_text} · {deal.merchant.upper()}", fill=(255, 255, 255), font=_load_font(44), anchor="mm")

    _paste_product(s2, img_bytes, (110, 265, 970, 910), deal)

    f_title = _load_font(44)
    lines = textwrap.wrap(deal.title, width=30)[:3]
    y_cursor = 1005
    for line in lines:
        d2.text((W // 2, y_cursor), line, fill=(255, 255, 255), font=f_title, anchor="mm")
        y_cursor += 60

    # Bloque de precio destacado
    d2.rounded_rectangle([120, 1215, 960, 1525], radius=40, fill=(34, 34, 34), outline=(234, 114, 61), width=4)
    d2.text((W // 2, 1325), price_now, fill=(234, 114, 61), font=_load_font(132), anchor="mm")

    if deal.old_price is not None and deal.price is not None and deal.old_price > deal.price:
        old_txt = f"Antes {format_eur(deal.old_price)}"
        f_old = _load_font(48)
        d2.text((W // 2, 1455), old_txt, fill=(163, 163, 163), font=f_old, anchor="mm")
        bbox = d2.textbbox((W // 2, 1455), old_txt, font=f_old, anchor="mm")
        mid_y = (bbox[1] + bbox[3]) // 2
        d2.line([(bbox[0] - 12, mid_y), (bbox[2] + 12, mid_y)], fill=(234, 88, 25), width=6)

    if deal.savings_eur and deal.savings_eur >= 3:
        d2.rounded_rectangle([230, 1575, 850, 1675], radius=50, fill=(255, 255, 255))
        d2.text(
            (W // 2, 1625),
            f"TE AHORRAS {format_eur(deal.savings_eur)}",
            fill=(26, 26, 26),
            font=_load_font(46),
            anchor="mm",
        )

    d2.text((W // 2, 1770), settings.brand_name.upper(), fill=(163, 163, 163), font=_load_font(34), anchor="mm")

    p2 = dest_dir / f"{deal.deal_id}_scene2.png"
    s2.save(p2, format="PNG", optimize=True)

    # --- ESCENA 3: CIERRE COMERCIAL / CTA ---
    s3 = Image.new("RGB", (W, H), (18, 18, 18))
    _draw_gradient(s3, (18, 18, 18), (54, 24, 12))
    d3 = ImageDraw.Draw(s3)

    d3.text((W // 2, 340), f"⚡ {settings.brand_name.upper()}", fill=(234, 114, 61), font=_load_font(78), anchor="mm")
    d3.text((W // 2, 460), "CORRE ANTES DE QUE SUBA", fill=(255, 255, 255), font=_load_font(48), anchor="mm")

    d3.rounded_rectangle([110, 620, 970, 810], radius=42, fill=(234, 114, 61))
    d3.text((W // 2, 685), "ENLACE DIRECTO AL CHOLLO", fill=(255, 255, 255), font=_load_font(44), anchor="mm")
    d3.text((W // 2, 750), "EN LA DESCRIPCIÓN 👆", fill=(255, 255, 255), font=_load_font(42), anchor="mm")

    tg_handle = settings.telegram_channel_id or "@RadarChollo_es"
    d3.rounded_rectangle([110, 880, 970, 1110], radius=42, fill=(255, 255, 255))
    d3.text((W // 2, 955), "ALERTAS AL INSTANTE EN TELEGRAM", fill=(26, 26, 26), font=_load_font(40), anchor="mm")
    d3.text((W // 2, 1035), tg_handle, fill=(234, 88, 25), font=_load_font(56), anchor="mm")

    site_clean = (settings.site_url or "radarchollo-es.github.io").replace("https://", "")
    d3.rounded_rectangle([110, 1180, 970, 1340], radius=42, fill=(34, 34, 34), outline=(234, 114, 61), width=3)
    d3.text((W // 2, 1260), f"🌐 {site_clean}", fill=(255, 255, 255), font=_load_font(40), anchor="mm")

    d3.text((W // 2, 1560), "SUSCRÍBETE PARA NO PERDERTE", fill=(212, 212, 212), font=_load_font(38), anchor="mm")
    d3.text((W // 2, 1625), "LOS CHOLLOS DIARIOS 🔥", fill=(234, 114, 61), font=_load_font(44), anchor="mm")

    p3 = dest_dir / f"{deal.deal_id}_scene3.png"
    s3.save(p3, format="PNG", optimize=True)

    return [p1, p2, p3]


def generate_vertical_card(
    deal: Deal,
    settings: Settings,
    output_dir: Path | None = None,
) -> Path:
    """Genera la tarjeta principal 1080x1920 (escena de producto+precio)."""
    frames = generate_spot_frames(deal, settings, output_dir)
    return frames[1] if len(frames) >= 2 else frames[0]
