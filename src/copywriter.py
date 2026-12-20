from __future__ import annotations

import html
import re

from .config import Settings
from .models import Deal

LEADING_CLICKBAIT_RE = re.compile(
    r"^\s*(?:¡?\s*(?:ofert[oó]n|preciazo|chollazo|chollo|descuento|rebaja|bajada|m[ií]nimo(?:\s+hist[oó]rico)?)(?:\s+(?:en\s+)?amazon)?\s*[!¡:\-–—]+)+\s*",
    re.IGNORECASE,
)

NOISE_PATTERNS = [
    re.compile(r"\([^)]*\)"),
    re.compile(r"\[[^\]]*\]"),
    re.compile(r"\b(?:edici[oó]n\s+f[ií]sica|collector'?s\s+edition|oferta\s+flash|m[ií]nimo\s+hist[oó]rico)\b", re.IGNORECASE),
    re.compile(r"\b[A-Z]{2,4}\d{3,}[A-Z0-9-]*\b"),  # códigos de modelo tipo YL0225
]


def format_eur(amount: float | None) -> str:
    if amount is None:
        return ""
    if amount.is_integer():
        return f"{int(amount)}€"
    return f"{amount:.2f}".replace(".", ",") + "€"


def speak_eur(amount: float | None) -> str:
    """Convierte un precio a español natural para locución comercial."""
    if amount is None:
        return "precio mínimo"
    euros = int(amount)
    cents = int(round((amount - euros) * 100))
    if cents == 0:
        return f"{euros} euros"
    if cents >= 95:
        return f"{euros} con {cents}"
    return f"{euros} con {cents:02d}"


def humanize_product_title(title: str, max_chars: int = 44) -> str:
    """Limpia títulos largos de Amazon para que suenen naturales en un anuncio corto."""
    cleaned = LEADING_CLICKBAIT_RE.sub("", title.strip())
    for pat in NOISE_PATTERNS:
        cleaned = pat.sub(" ", cleaned)

    # Quedarse con el núcleo antes de listados largos tras separadores
    for sep in (" | ", " – ", " — ", " - ", " con ", " para "):
        if sep in cleaned:
            head = cleaned.split(sep, 1)[0].strip()
            if len(head) >= 14:
                cleaned = head
                break

    cleaned = re.sub(r"[,:;/]+$", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    if len(cleaned) > max_chars:
        words = cleaned.split()
        out: list[str] = []
        for w in words:
            if len(" ".join(out + [w])) > max_chars:
                break
            out.append(w)
        cleaned = " ".join(out) or cleaned[:max_chars].strip()

    # Eliminar preposiciones o conjunciones colgadas al final ("... cuarzo japones y")
    dangling = {"y", "e", "o", "u", "de", "del", "con", "para", "en", "a", "el", "la", "los", "las", "por", "sin", "-"}
    parts = cleaned.split()
    while len(parts) > 2 and parts[-1].lower().strip(",:;-") in dangling:
        parts.pop()
    cleaned = " ".join(parts).rstrip(",:;- ")

    return cleaned


def _headline_badge(deal: Deal) -> str:
    if deal.discount_pct and deal.discount_pct >= 45:
        return "🚨 CHOLLAZO HISTÓRICO"
    if deal.discount_pct and deal.discount_pct >= 30:
        return "🔥 BAJADA FUERTE"
    return "💥 OFERTA DETECTADA"


def build_telegram_html(deal: Deal, settings: Settings) -> str:
    """Mensaje HTML limpio y de alta conversión para Telegram."""
    badge = _headline_badge(deal)
    title = html.escape(deal.title)
    merchant = html.escape(deal.merchant)
    lines = [
        f"<b>{badge} · {deal.category_emoji} {html.escape(deal.category_label)}</b>",
        "",
        f"<b>{title}</b>",
        "",
    ]

    if deal.price is not None and deal.old_price is not None and deal.old_price > deal.price:
        pct_txt = f" (<b>-{deal.discount_pct}%</b>)" if deal.discount_pct else ""
        lines.append(
            f"💶 <b>{format_eur(deal.price)}</b>  <s>{format_eur(deal.old_price)}</s>{pct_txt}"
        )
        if deal.savings_eur and deal.savings_eur >= 5:
            lines.append(f"✨ Te ahorras <b>{format_eur(deal.savings_eur)}</b>")
    elif deal.price is not None:
        lines.append(f"💶 <b>{format_eur(deal.price)}</b>")

    lines.append(f"🏪 Tienda: <b>{merchant}</b>")
    lines.append("")
    lines.append(f'👉 <a href="{html.escape(deal.target_url)}">Ver oferta ahora</a>')

    if settings.site_url and "TU-USUARIO" not in settings.site_url:
        lines.append(
            f'🌐 <a href="{html.escape(settings.site_url)}">Más chollos hoy en {html.escape(settings.brand_name)}</a>'
        )

    lines.append("")
    lines.append(f"<i>#{deal.category} #chollos #{settings.brand_name.lower()}</i>")
    return "\n".join(lines)


def build_x_post(deal: Deal, settings: Settings) -> str:
    """Post optimizado para X/Twitter (<= 280 caracteres) y Bluesky."""
    badge = _headline_badge(deal)
    price_part = ""
    if deal.price is not None and deal.old_price is not None and deal.old_price > deal.price:
        pct = f" (-{deal.discount_pct}%)" if deal.discount_pct else ""
        price_part = f"\n💶 {format_eur(deal.price)} (antes {format_eur(deal.old_price)}){pct}"
    elif deal.price is not None:
        price_part = f"\n💶 {format_eur(deal.price)}"

    url = deal.target_url
    tags = "#chollos #ofertas #amazon" if deal.merchant.lower() == "amazon" else "#chollos #ofertas"
    prefix = f"{badge}\n"
    suffix = f"{price_part}\n🛒 {url}\n{tags}"

    max_title = max(45, 220 - len(prefix) - len(price_part) - len(tags))
    short_title = deal.title if len(deal.title) <= max_title else deal.title[: max_title - 1] + "…"
    return f"{prefix}{short_title}{suffix}"


def build_short_script(deal: Deal, settings: Settings) -> dict[str, str]:
    """Guion viral de alta retención (gancho de curiosidad + caída de precio + CTA menciona/comparte)."""
    short_name = humanize_product_title(deal.title)
    price_now_spoken = speak_eur(deal.price)
    price_old_spoken = speak_eur(deal.old_price) if deal.old_price else ""
    price_now_fmt = format_eur(deal.price) if deal.price is not None else "precio mínimo"
    price_old_fmt = format_eur(deal.old_price) if deal.old_price is not None else ""
    savings_val = round(deal.savings_eur) if deal.savings_eur else 0

    # Ganchos de retención psicológicos (curiosidad / error de precio / aversión a la pérdida)
    if deal.discount_pct and deal.discount_pct >= 60:
        hook_voice = (
            f"¿Error de precio en {deal.merchant}? "
            f"Acaba de desplomarse un {deal.discount_pct} por ciento y casi nadie lo ha visto."
        )
        hook_eyebrow = "¿ERROR DE PRECIO?"
        hook_headline = "SE DESPLOMA HOY"
    elif savings_val >= 35 and price_old_spoken:
        hook_voice = (
            f"No pagues {price_old_spoken} por esto… "
            f"porque hoy en {deal.merchant} te ahorras {savings_val} euros de golpe."
        )
        hook_eyebrow = f"AHORRAS {savings_val}€"
        hook_headline = "NO PAGUES DE MÁS"
    elif deal.discount_pct and deal.discount_pct >= 40:
        hook_voice = (
            f"Frena ahora mismo si buscabas esto. "
            f"Acaba de hundirse un {deal.discount_pct} por ciento en {deal.merchant}."
        )
        hook_eyebrow = "MÍNIMO HISTÓRICO"
        hook_headline = "BAJADA BRUTAL"
    else:
        hook_voice = (
            f"Mira lo que acaba de caer a mínimo en {deal.merchant}… esto vuela hoy."
        )
        hook_eyebrow = "ALERTA RADARCHOLLO"
        hook_headline = "PRECIO MÍNIMO"

    if deal.old_price and deal.price and deal.old_price > deal.price:
        savings_phrase = (
            f" Te ahorras {savings_val} euros."
            if savings_val >= 8
            else ""
        )
        body_voice = (
            f"{short_name}, cae de {price_old_spoken} a solo {price_now_spoken}.{savings_phrase}"
        )
    else:
        body_voice = f"{short_name}, ahora por solo {price_now_spoken}."

    tg_spoken = "RadarChollo guion bajo es"
    cta_voice = (
        f"Guárdalo antes de que suba, menciona a quien lo necesite, compártelo y síguenos para más chollos. "
        f"Tienes el enlace en la descripción y en Telegram arroba {tg_spoken}."
    )
    voiceover = f"{hook_voice} {body_voice} {cta_voice}"

    pct_tag = f"-{deal.discount_pct}% " if deal.discount_pct else ""
    yt_title = f"🚨 {pct_tag}{short_name} por {price_now_fmt}" if deal.price else f"🚨 {pct_tag}{short_name}"
    if len(yt_title) > 92:
        yt_title = yt_title[:89] + "..."
    yt_title = f"{yt_title} #Shorts"

    desc_lines = [
        f"🛒 Enlace directo en {deal.merchant}: {deal.target_url}",
        "",
    ]
    if deal.price is not None:
        old_str = f" (antes {price_old_fmt})" if price_old_fmt else ""
        desc_lines.append(f"💶 Precio detectado: {price_now_fmt}{old_str}")
    if settings.telegram_channel_url and "TU_CANAL" not in settings.telegram_channel_url:
        desc_lines.append(f"📲 Alertas al instante en Telegram: {settings.telegram_channel_url}")
    if settings.site_url and "TU-USUARIO" not in settings.site_url:
        desc_lines.append(f"🌐 Todos los chollos de hoy: {settings.site_url}")
    desc_lines.extend(
        [
            "",
            "👇 Comenta qué chollo quieres que busquemos mañana, menciona a quien lo necesite y comparte antes de que suba.",
            "Los precios pueden variar en cualquier momento.",
            "En calidad de Afiliado de Amazon, obtengo ingresos por las compras adscritas que cumplen los requisitos aplicables.",
            "",
            "#chollos #ofertas #amazon #descuentos #ahorro #shorts",
        ]
    )

    return {
        "short_name": short_name,
        "hook_eyebrow": hook_eyebrow,
        "hook_headline": hook_headline,
        "hook_voice": hook_voice,
        "body_voice": body_voice,
        "cta_voice": cta_voice,
        "voiceover": voiceover,
        "youtube_title": yt_title,
        "youtube_description": "\n".join(desc_lines),
        "pinterest_title": f"{pct_tag}{short_name}"[:98],
        "pinterest_description": (
            f"Oferta detectada en {deal.merchant}: {short_name}. "
            f"Precio: {price_now_fmt}" + (f" (antes {price_old_fmt})" if price_old_fmt else "") + "."
        ),
    }
