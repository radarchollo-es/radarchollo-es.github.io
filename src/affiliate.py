from __future__ import annotations

import re
import urllib.error
import urllib.parse
import urllib.request

from .config import Settings
from .models import Deal

ASIN_PATTERNS = [
    re.compile(r"/dp/([A-Z0-9]{10})(?:[/?#]|$)", re.IGNORECASE),
    re.compile(r"/gp/product/([A-Z0-9]{10})(?:[/?#]|$)", re.IGNORECASE),
    re.compile(r"/gp/aw/d/([A-Z0-9]{10})(?:[/?#]|$)", re.IGNORECASE),
    re.compile(r"/product/([A-Z0-9]{10})(?:[/?#]|$)", re.IGNORECASE),
    re.compile(r"/o/ASIN/([A-Z0-9]{10})(?:[/?#]|$)", re.IGNORECASE),
    re.compile(r"[?&]asin=([A-Z0-9]{10})(?:&|$)", re.IGNORECASE),
]

# Merchant IDs conocidos de Awin en España (solo se usan si configuras AWIN_AFF_ID)
AWIN_MERCHANTS: dict[str, tuple[str, str]] = {
    "pccomponentes.com": ("20982", "PcComponentes"),
    "elcorteingles.es": ("13075", "El Corte Inglés"),
    "mediamarkt.es": ("15971", "MediaMarkt"),
    "nike.com": ("16327", "Nike"),
    "fnac.es": ("12665", "Fnac"),
}

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


def extract_asin(url: str) -> str:
    """Extrae el ASIN de 10 caracteres de cualquier URL de Amazon."""
    for pattern in ASIN_PATTERNS:
        match = pattern.search(url)
        if match:
            return match.group(1).upper()
    return ""


def is_amazon_es(url: str) -> bool:
    host = urllib.parse.urlparse(url).netloc.lower()
    return any(
        domain in host
        for domain in ("amazon.es", "amzn.to", "amzn.eu", "a.co")
    )


CHOLLOMETRO_THREAD_RE = re.compile(r"chollometro\.com/ofertas/[^/?#]+-(\d+)(?:[/?#]|$)", re.IGNORECASE)


def chollometro_visit_url(url: str) -> str:
    """Convierte una ficha de Chollometro (/ofertas/...-ID) en su enlace de salto a la tienda."""
    match = CHOLLOMETRO_THREAD_RE.search(url)
    if match:
        return f"https://www.chollometro.com/visit/threadmain/{match.group(1)}"
    return url


def resolve_final_url(url: str, timeout: int = 6) -> str:
    """Sigue redirecciones HTTP (p.ej. enlaces /visit/ de Chollometro o amzn.to)."""
    if not url or not url.startswith(("http://", "https://")):
        return url
    target = chollometro_visit_url(url)
    req = urllib.request.Request(
        target,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
            "Accept-Language": "es-ES,es;q=0.9",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            final_url = resp.geturl() or target
            # Si aún apunta a un redirector intermedio o contiene URL de Amazon en el HTML, extraer ASIN
            if "chollometro.com" in final_url and target == url:
                return final_url
            return final_url
    except urllib.error.HTTPError as exc:
        # Algunos comercios (p.ej. Amazon sin cookies) devuelven 403/503 tras redirigir:
        # la URL destino ya está en exc.geturl()!
        final_url = exc.geturl() if hasattr(exc, "geturl") else ""
        if final_url and "chollometro.com" not in final_url:
            return final_url
        return url
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return url


def build_amazon_affiliate_url(asin: str, amazon_tag: str) -> str:
    base = f"https://www.amazon.es/dp/{asin}"
    if amazon_tag:
        params = urllib.parse.urlencode(
            {"tag": amazon_tag, "linkCode": "ogi", "th": "1", "psc": "1"}
        )
        return f"{base}?{params}"
    return base


def build_awin_url(target_url: str, merchant_id: str, awin_aff_id: str) -> str:
    encoded = urllib.parse.quote(target_url, safe="")
    return (
        f"https://www.awin1.com/cread.php?awinmid={merchant_id}"
        f"&awinaffid={awin_aff_id}&ued={encoded}"
    )


def clean_url_tracking(url: str) -> str:
    """Elimina parámetros de afiliado o tracking de terceros y repara ? codificados (%3F)."""
    parsed = urllib.parse.urlparse(url)
    # Reparar URLs de redirección que llegan con '%3F' dentro del path (p.ej. /s%3Fk%3D...)
    if "%3f" in parsed.path.lower():
        repaired_path = urllib.parse.unquote(parsed.path)
        if "?" in repaired_path:
            new_path, extra_q = repaired_path.split("?", 1)
            combined_q = f"{extra_q}&{parsed.query}" if parsed.query else extra_q
            parsed = parsed._replace(path=new_path, query=combined_q)
        else:
            parsed = parsed._replace(path=repaired_path)
    query = urllib.parse.parse_qsl(parsed.query, keep_blank_values=False)
    blocked_prefixes = ("utm_", "tag", "ascsubtag", "ref", "fbclid", "gclid", "aff")
    kept = [
        (k, v)
        for k, v in query
        if not k.lower().startswith(blocked_prefixes)
    ]
    return urllib.parse.urlunparse(
        parsed._replace(query=urllib.parse.urlencode(kept))
    )


def monetize_deal(
    deal: Deal,
    settings: Settings,
    resolve_redirects: bool = True,
) -> Deal:
    """Resuelve la tienda real del chollo y genera su enlace de afiliado limpio."""
    url = deal.original_url

    # Resolver si es enlace acortado o de agregador (chollometro, camel, amzn.to)
    host = urllib.parse.urlparse(url).netloc.lower()
    needs_resolve = any(
        d in host
        for d in ("chollometro.com", "camelcamelcamel.com", "amzn.to", "amzn.eu")
    )
    if resolve_redirects and needs_resolve:
        resolved = resolve_final_url(url)
        if resolved:
            url = resolved

    host = urllib.parse.urlparse(url).netloc.lower()

    # 1. Amazon España (máxima prioridad y conversión)
    asin = deal.asin or extract_asin(url)
    if asin and ("amazon.es" in host or is_amazon_es(url) or deal.merchant.lower() == "amazon"):
        deal.asin = asin
        deal.merchant = "Amazon"
        deal.affiliate_url = build_amazon_affiliate_url(asin, settings.amazon_tag)
        deal.is_monetized = bool(settings.amazon_tag)
        return deal

    if "amazon.es" in host:
        deal.merchant = "Amazon"
        cleaned = clean_url_tracking(url)
        asin_retry = extract_asin(cleaned)
        if asin_retry:
            deal.asin = asin_retry
            deal.affiliate_url = build_amazon_affiliate_url(asin_retry, settings.amazon_tag)
            deal.is_monetized = bool(settings.amazon_tag)
            return deal
        if settings.amazon_tag:
            sep = "&" if "?" in cleaned else "?"
            deal.affiliate_url = f"{cleaned}{sep}tag={urllib.parse.quote(settings.amazon_tag)}"
            deal.is_monetized = True
        else:
            deal.affiliate_url = cleaned
            deal.is_monetized = False
        return deal

    # 2. Tiendas compatibles con Awin España
    for domain, (mid, label) in AWIN_MERCHANTS.items():
        if domain in host:
            deal.merchant = label
            cleaned = clean_url_tracking(url)
            if settings.awin_aff_id:
                deal.affiliate_url = build_awin_url(cleaned, mid, settings.awin_aff_id)
                deal.is_monetized = True
            else:
                deal.affiliate_url = cleaned
                deal.is_monetized = False
            return deal

    # 3. Otras tiendas: limpiar tracking ajeno
    if host:
        deal.merchant = deal.merchant if deal.merchant != "Tienda" else host.replace("www.", "")
    deal.affiliate_url = clean_url_tracking(url)
    deal.is_monetized = False
    return deal
