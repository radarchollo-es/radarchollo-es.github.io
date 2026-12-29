from __future__ import annotations

import html
import re
import unicodedata

from .config import Settings
from .models import Deal

BRAND_HASHTAG_MAP: dict[str, str] = {
    "apple": "apple",
    "iphone": "iphone",
    "ipad": "ipad",
    "macbook": "macbook",
    "airpods": "airpods",
    "samsung": "samsung",
    "galaxy": "samsunggalaxy",
    "sony": "sony",
    "lg": "lg",
    "xiaomi": "xiaomi",
    "redmi": "xiaomi",
    "poco": "xiaomi",
    "cosori": "cosori",
    "cecofry": "cecofry",
    "cecotec": "cecotec",
    "dyson": "dyson",
    "roomba": "roomba",
    "roborock": "roborock",
    "dreame": "dreame",
    "nespresso": "nespresso",
    "delonghi": "delonghi",
    "de'longhi": "delonghi",
    "krups": "krups",
    "moulinex": "moulinex",
    "ninja": "ninja",
    "shark": "shark",
    "philips": "philips",
    "braun": "braun",
    "oral-b": "oralb",
    "bosch": "bosch",
    "makita": "makita",
    "dewalt": "dewalt",
    "logitech": "logitech",
    "razer": "razer",
    "corsair": "corsair",
    "hyperx": "hyperx",
    "steelseries": "steelseries",
    "nike": "nike",
    "adidas": "adidas",
    "asics": "asics",
    "new balance": "newbalance",
    "puma": "puma",
    "salomon": "salomon",
    "skechers": "skechers",
    "vans": "vans",
    "converse": "converse",
    "levi's": "levis",
    "levis": "levis",
    "under armour": "underarmour",
    "columbia": "columbia",
    "north face": "thenorthface",
    "lego": "lego",
    "nintendo": "nintendo",
    "switch": "nintendoswitch",
    "playstation": "playstation",
    "ps5": "ps5",
    "xbox": "xbox",
    "garmin": "garmin",
    "amazfit": "amazfit",
    "jbl": "jbl",
    "bose": "bose",
    "sennheiser": "sennheiser",
    "anker": "anker",
    "soundcore": "soundcore",
    "ugreen": "ugreen",
    "sandisk": "sandisk",
    "crucial": "crucial",
    "kingston": "kingston",
    "lenovo": "lenovo",
    "asus": "asus",
    "msi": "msi",
    "hp": "hp",
    "acer": "acer",
    "tapo": "tapo",
    "tp-link": "tplink",
    "kindle": "kindle",
    "echo": "alexa",
    "alexa": "alexa",
    "fire tv": "firetv",
    "stanley": "stanley",
    "tefal": "tefal",
    "bra": "cocina",
    "ghd": "ghd",
    "hisense": "hisense",
    "tcl": "tcl",
    "pixel": "googlepixel",
    "oneplus": "oneplus",
    "realme": "realme",
    "gopro": "gopro",
    "dji": "dji",
    "insta360": "insta360",
}

PRODUCT_TYPE_HASHTAGS: list[tuple[tuple[str, ...], list[str]]] = [
    (("freidora", "airfryer", "air fryer"), ["freidoradeaire", "airfryer"]),
    (("auriculares", "earbuds", "cascos", "in-ear"), ["auriculares", "sonido"]),
    (("robot aspirador", "aspirador", "aspiradora"), ["robotaspirador", "limpieza"]),
    (("cafetera", "espresso", "cápsulas", "capsulas"), ["cafetera", "cafe"]),
    (("zapatillas", "sneakers", "deportivas"), ["zapatillas", "modadeportiva"]),
    (("portátil", "portatil", "laptop", "ultrabook"), ["portatil", "informatica"]),
    (("monitor", "pantalla gaming"), ["monitor", "setupgaming"]),
    (("televisor", "smart tv", "oled", "qled"), ["smarttv", "television"]),
    (("smartwatch", "reloj inteligente", "pulsera de actividad"), ["smartwatch", "wearables"]),
    (("teclado",), ["tecladogaming", "setup"]),
    (("ratón", "raton", "mouse"), ["ratongaming", "setup"]),
    (("sartén", "sarten", "olla", "batería de cocina", "cacerola"), ["menaje", "cocina"]),
    (("taladro", "destornillador", "atornillador", "sierra", "amoladora"), ["bricolaje", "herramientas"]),
    (("cargador", "powerbank", "batería externa", "gan"), ["cargador", "gadgets"]),
    (("ssd", "nvme", "microsd", "disco duro", "pendrive"), ["almacenamiento", "pcgaming"]),
    (("mando", "consola", "videojuego", "juego ps5", "juego switch"), ["videojuegos", "gaming"]),
    (("cepillo eléctrico", "afeitadora", "recortadora", "depiladora", "secador"), ["cuidadopersonal", "belleza"]),
    (("colchón", "colchon", "almohada", "edredón"), ["descanso", "hogar"]),
    (("mochila", "maleta", "trolley"), ["viajes", "accesorios"]),
    (("altavoz", "barra de sonido", "bluetooth"), ["altavoz", "audio"]),
    (("cámara", "camara", "vigilancia", "timbre"), ["seguridadhogar", "domotica"]),
    (("tablet", "ebook", "lector"), ["tablet", "lectura"]),
    (("chaqueta", "sudadera", "camiseta", "pantalón", "vaqueros"), ["moda", "ropa"]),
]

CATEGORY_HASHTAGS: dict[str, list[str]] = {
    "hogar_cocina": ["hogar", "cocina", "hogarinteligente", "amazonfinds", "casa"],
    "tecnologia_gaming": ["tecnologia", "gadgets", "tech", "gamingespana", "setup"],
    "deporte_salud": ["deporte", "fitness", "running", "cuidadopersonal", "salud"],
    "otros_top": ["compras", "recomendados", "topventas", "ideasregalo"],
}

PLATFORM_TAG_LIMITS: dict[str, int] = {
    "telegram": 5,
    "x": 4,
    "tiktok": 7,
    "facebook": 8,
    "instagram": 10,
    "youtube_desc": 10,
    "youtube_api": 15,
}


def _slug_tag(raw: str) -> str:
    norm = unicodedata.normalize("NFKD", raw).encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "", norm).lower()
    return cleaned[:28]


def build_smart_hashtags(
    deal: Deal,
    settings: Settings,
    platform: str = "youtube_desc",
) -> list[str]:
    """Genera hashtags SEO dinámicos por marca, producto, categoría e intención de compra."""
    text = f" {deal.title} {deal.description} ".lower()
    tags: list[str] = []

    def _add(tag: str) -> None:
        clean = _slug_tag(tag)
        if clean and len(clean) >= 2 and clean not in tags:
            tags.append(clean)

    # 1. Alta intención compradora principal
    _add("chollos")
    if deal.merchant.lower() == "amazon":
        _add("cholloamazon")
        _add("amazon")
        if platform in ("tiktok", "instagram", "youtube_desc", "youtube_api", "facebook"):
            _add("amazonfinds")
    else:
        _add(deal.merchant)
        _add("ofertas")

    # 2. Marca detectada en el título (máx 2)
    brand_hits = 0
    for kw, tag in BRAND_HASHTAG_MAP.items():
        if re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", text):
            _add(tag)
            brand_hits += 1
            if brand_hits >= 2:
                break

    # 3. Tipo de producto específico (máx 2)
    prod_hits = 0
    for keywords, prod_tags in PRODUCT_TYPE_HASHTAGS:
        if any(k in text for k in keywords):
            for pt in prod_tags:
                _add(pt)
            prod_hits += 1
            if prod_hits >= 2:
                break

    # 4. Etiquetas de descuento fuerte / urgencia
    if deal.discount_pct and deal.discount_pct >= 50:
        _add("minimohistorico")
        _add("descuentazo")
    elif deal.discount_pct and deal.discount_pct >= 30:
        _add("ofertasdeldia")

    # 5. Hashtags de categoría
    for cat_tag in CATEGORY_HASHTAGS.get(deal.category, CATEGORY_HASHTAGS["otros_top"]):
        _add(cat_tag)

    # 6. Relleno viral España + plataforma
    base_viral = [
        "chollosespana",
        "ofertas",
        "descuentos",
        "ahorro",
        "ofertashoy",
        "amazonespana",
        settings.brand_name.lower(),
    ]
    if platform in ("youtube_desc", "youtube_api"):
        base_viral.insert(0, "shorts")
    elif platform == "tiktok":
        base_viral.insert(0, "parati")
    elif platform == "instagram":
        base_viral.insert(0, "reelsespana")

    for t in base_viral:
        _add(t)

    limit = PLATFORM_TAG_LIMITS.get(platform, 8)
    result = tags[:limit]
    if platform == "youtube_desc" and "shorts" not in result and result:
        result[-1] = "shorts"
    return result


def format_hashtags(tags: list[str]) -> str:
    return " ".join(f"#{t}" for t in tags if t)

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
    tg_tags = format_hashtags(build_smart_hashtags(deal, settings, platform="telegram"))
    lines.append(f"<i>{tg_tags}</i>")
    return "\n".join(lines)


def build_facebook_photo_caption(deal: Deal, settings: Settings) -> str:
    """Copy de alta conversión para publicaciones con foto + enlace directo de afiliado en Facebook."""
    badge = _headline_badge(deal)
    short_name = humanize_product_title(deal.title, max_chars=72)
    price_now = format_eur(deal.price) or "OFERTA"
    price_old = format_eur(deal.old_price)
    pct = f" (-{deal.discount_pct}%)" if deal.discount_pct else ""
    lines = [
        f"{badge} · {deal.category_emoji} {deal.category_label}",
        "",
        f"🔥 {short_name}",
    ]
    if deal.price is not None and deal.old_price is not None and deal.old_price > deal.price:
        lines.append(f"💶 AHORA: {price_now} (antes {price_old}){pct}")
        if deal.savings_eur and deal.savings_eur >= 5:
            lines.append(f"✨ Te ahorras {format_eur(deal.savings_eur)} hoy")
    elif deal.price is not None:
        lines.append(f"💶 Precio hoy: {price_now}")

    lines.extend(
        [
            "",
            f"🛒 Enlace directo en {deal.merchant}: {deal.target_url}",
            "",
            "👇 Guarda este chollo, menciona a quien lo necesite y comparte antes de que suba de precio.",
        ]
    )
    if settings.telegram_channel_url and "TU_CANAL" not in settings.telegram_channel_url:
        lines.append(f"📲 Alertas al minuto en Telegram: {settings.telegram_channel_url}")
    if settings.site_url and "TU-USUARIO" not in settings.site_url:
        lines.append(f"🌐 Catálogo completo hoy: {settings.site_url}")
    lines.append("")
    lines.append(format_hashtags(build_smart_hashtags(deal, settings, platform="facebook")))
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
    tags = format_hashtags(build_smart_hashtags(deal, settings, platform="x"))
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
    variant_idx = sum(ord(ch) for ch in deal.deal_id) % 4
    if deal.price:
        if variant_idx == 0:
            yt_title = f"{short_name} a {price_now_fmt} ({pct_tag.strip() or 'mínimo'})"
        elif variant_idx == 1:
            yt_title = f"¿Error de precio? {short_name} por {price_now_fmt}"
        elif variant_idx == 2:
            yt_title = f"Bajada histórica: {short_name} ({price_now_fmt})"
        else:
            yt_title = f"{pct_tag}{short_name} hoy por {price_now_fmt}"
    else:
        yt_title = f"{pct_tag}{short_name}"
    if len(yt_title) > 90:
        yt_title = yt_title[:87] + "..."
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
    yt_desc_tags = format_hashtags(build_smart_hashtags(deal, settings, platform="youtube_desc"))
    yt_api_tags = build_smart_hashtags(deal, settings, platform="youtube_api")
    desc_lines.extend(
        [
            "",
            "👇 Comenta qué chollo quieres que busquemos mañana, menciona a quien lo necesite y comparte antes de que suba.",
            "Los precios pueden variar en cualquier momento.",
            "En calidad de Afiliado de Amazon, obtengo ingresos por las compras adscritas que cumplen los requisitos aplicables.",
            "",
            yt_desc_tags,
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
        "youtube_tags": yt_api_tags,
        "pinterest_title": f"{pct_tag}{short_name}"[:98],
        "pinterest_description": (
            f"Oferta detectada en {deal.merchant}: {short_name}. "
            f"Precio: {price_now_fmt}" + (f" (antes {price_old_fmt})" if price_old_fmt else "") + "."
        ),
    }
