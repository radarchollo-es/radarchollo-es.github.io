from __future__ import annotations

import html

from .config import Settings
from .models import Deal


def format_eur(amount: float | None) -> str:
    if amount is None:
        return ""
    if amount.is_integer():
        return f"{int(amount)}€"
    return f"{amount:.2f}".replace(".", ",") + "€"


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

    # Ajustar título para no superar 275 caracteres (X cuenta URL como 23 chars)
    max_title = max(45, 220 - len(prefix) - len(price_part) - len(tags))
    short_title = deal.title if len(deal.title) <= max_title else deal.title[: max_title - 1] + "…"
    return f"{prefix}{short_title}{suffix}"


def build_short_script(deal: Deal, settings: Settings) -> dict[str, str]:
    """Guion de voz en español + metadatos SEO para YouTube Shorts / Reels / Pinterest."""
    price_now = format_eur(deal.price) if deal.price is not None else "precio mínimo"
    price_old = format_eur(deal.old_price) if deal.old_price is not None else ""
    pct_phrase = f"un {deal.discount_pct} por ciento de descuento" if deal.discount_pct else "una bajada brutal"

    if price_old:
        voiceover = (
            f"¡Ojo a este chollo en {deal.merchant}! "
            f"{deal.title}. "
            f"Acaba de bajar de {price_old} a solo {price_now}, {pct_phrase}. "
            f"Si lo necesitas, corre antes de que suba. "
            f"Tienes el enlace directo en la descripción y en nuestro canal de Telegram {settings.brand_name}."
        )
    else:
        voiceover = (
            f"¡Atención a esta oferta en {deal.merchant}! "
            f"{deal.title}, ahora por {price_now}. "
            f"Tienes el enlace directo en la descripción y en nuestro Telegram {settings.brand_name}."
        )

    pct_tag = f"-{deal.discount_pct}% " if deal.discount_pct else ""
    yt_title = f"🔥 {pct_tag}{deal.title}"
    if len(yt_title) > 95:
        yt_title = yt_title[:92] + "..."
    yt_title = f"{yt_title} #Shorts"

    desc_lines = [
        f"🛒 Enlace al chollo en {deal.merchant}: {deal.target_url}",
        "",
    ]
    if deal.price is not None:
        old_str = f" (antes {price_old})" if price_old else ""
        desc_lines.append(f"💶 Precio detectado: {price_now}{old_str}")
    if settings.telegram_channel_url and "TU_CANAL" not in settings.telegram_channel_url:
        desc_lines.append(f"📲 Canal de Telegram con alertas al instante: {settings.telegram_channel_url}")
    if settings.site_url and "TU-USUARIO" not in settings.site_url:
        desc_lines.append(f"🌐 Todos los chollos de hoy: {settings.site_url}")
    desc_lines.extend(
        [
            "",
            "Los precios pueden variar en cualquier momento.",
            "En calidad de Afiliado de Amazon, obtengo ingresos por las compras adscritas que cumplen los requisitos aplicables.",
            "",
            "#chollos #ofertas #amazon #descuentos #ahorro #shorts",
        ]
    )

    return {
        "voiceover": voiceover,
        "youtube_title": yt_title,
        "youtube_description": "\n".join(desc_lines),
        "pinterest_title": f"{pct_tag}{deal.title}"[:98],
        "pinterest_description": (
            f"Oferta detectada en {deal.merchant}: {deal.title}. "
            f"Precio: {price_now}" + (f" (antes {price_old})" if price_old else "") + "."
        ),
    }
