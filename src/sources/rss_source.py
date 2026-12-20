from __future__ import annotations

import hashlib
import html
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any

from ..affiliate import USER_AGENT, extract_asin
from ..models import Deal

PRICE_RE = re.compile(r"(\d{1,4}(?:\.\d{3})*(?:[.,]\d{1,2})?)\s*€")
DISCOUNT_RE = re.compile(r"-\s*(\d{1,2})\s*%")
TEMP_PREFIX_RE = re.compile(r"^\s*(-?\d+)\s*°\s*[-–—:]\s*")
IMG_SRC_RE = re.compile(r'<img[^>]+src=["\']([^"\']+)["\']', re.IGNORECASE)
TAG_RE = re.compile(r"<[^>]+>")
CAMEL_TITLE_RE = re.compile(
    r"^(.*?)\s+down\s+([\d.,]+%)\s+to\s+€?([\d.,]+)\s+from\s+€?([\d.,]+)",
    re.IGNORECASE,
)


def parse_eur(raw: str) -> float | None:
    if not raw:
        return None
    cleaned = raw.strip().replace("€", "").replace("EUR", "").strip()
    # Formato español: 1.299,99 -> 1299.99
    if "." in cleaned and "," in cleaned:
        cleaned = cleaned.replace(".", "").replace(",", ".")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")
    try:
        val = float(cleaned)
        return round(val, 2) if val > 0 else None
    except ValueError:
        return None


def strip_html(text: str) -> str:
    if not text:
        return ""
    unescaped = html.unescape(text)
    return re.sub(r"\s+", " ", TAG_RE.sub(" ", unescaped)).strip()


def _find_text(elem: ET.Element, tags: tuple[str, ...]) -> str:
    for tag in tags:
        child = elem.find(tag)
        if child is not None and child.text:
            return child.text.strip()
    return ""


def _extract_image(item: ET.Element, raw_description: str) -> str:
    # 1. media:content / media:thumbnail / enclosure
    for child in item:
        local = child.tag.split("}")[-1].lower()
        if local in ("content", "thumbnail", "enclosure"):
            url = child.attrib.get("url", "").strip()
            if url.startswith(("http://", "https://")):
                return url
    # 2. <img src="..."> dentro de la descripción HTML
    match = IMG_SRC_RE.search(raw_description or "")
    if match:
        return html.unescape(match.group(1).strip())
    return ""


def _extract_merchant_attrs(item: ET.Element) -> tuple[str, float | None, float | None, str]:
    """Lee etiquetas personalizadas tipo pepper:merchant (Chollometro RSS)."""
    merchant = ""
    price = None
    old_price = None
    merchant_url = ""
    for child in item:
        local = child.tag.split("}")[-1].lower()
        if local == "merchant":
            merchant = child.attrib.get("name", "").strip() or (child.text or "").strip()
            price = parse_eur(child.attrib.get("price", "")) or price
            old_price = parse_eur(child.attrib.get("nextBestPrice", "")) or old_price
            merchant_url = child.attrib.get("link", "").strip() or merchant_url
        elif local == "price" and child.text:
            price = parse_eur(child.text) or price
    return merchant, price, old_price, merchant_url


def _make_deal_id(source_name: str, guid: str, link: str, title: str) -> str:
    base = guid or link or title
    digest = hashlib.sha1(f"{source_name}:{base}".encode("utf-8")).hexdigest()[:14]
    return f"{source_name}_{digest}"


def parse_rss_xml(
    xml_bytes: bytes,
    feed_cfg: dict[str, Any],
) -> list[Deal]:
    """Parsea un XML RSS de Chollometro, CamelCamelCamel ES o genérico."""
    deals: list[Deal] = []
    source_name = str(feed_cfg.get("name", "rss"))
    feed_type = str(feed_cfg.get("type", "generic")).lower()

    root = ET.fromstring(xml_bytes)
    items = root.findall(".//item")

    for item in items:
        raw_title = html.unescape(_find_text(item, ("title",)))
        link = _find_text(item, ("link",))
        guid = _find_text(item, ("guid",))
        raw_desc = _find_text(item, ("description",))
        clean_desc = strip_html(raw_desc)
        image_url = _extract_image(item, raw_desc)

        if not raw_title or not link:
            continue

        merchant, price, old_price, merchant_url = _extract_merchant_attrs(item)
        target_url = merchant_url or link
        title = raw_title
        community_temp: int | None = None
        temp_match = TEMP_PREFIX_RE.match(title)
        if temp_match:
            try:
                community_temp = int(temp_match.group(1))
            except ValueError:
                community_temp = None
            title = TEMP_PREFIX_RE.sub("", title).strip()
        discount_pct: int | None = None
        asin = extract_asin(target_url) or extract_asin(raw_desc)

        # Caso especial: CamelCamelCamel España
        if feed_type == "camel" or "camelcamelcamel.com" in link:
            merchant = "Amazon"
            camel_match = CAMEL_TITLE_RE.search(raw_title)
            if camel_match:
                title = camel_match.group(1).strip()
                price = parse_eur(camel_match.group(3)) or price
                old_price = parse_eur(camel_match.group(4)) or old_price
            # Camel incluye el ASIN en la URL /product/B0XXXXXXXX
            if not asin:
                asin = extract_asin(link)
            if asin:
                target_url = f"https://www.amazon.es/dp/{asin}"

        # Extracción de precios desde el título / descripción si faltan
        if price is None or old_price is None:
            found_prices = [
                p for p in (parse_eur(m.group(1)) for m in PRICE_RE.finditer(f"{raw_title} {clean_desc}"))
                if p is not None
            ]
            if found_prices:
                if price is None:
                    price = found_prices[0]
                if old_price is None and len(found_prices) >= 2:
                    higher = [p for p in found_prices[1:] if p > price]
                    if higher:
                        old_price = max(higher)

        # Descuento explícito en texto (ej. "-42%")
        disc_match = DISCOUNT_RE.search(f"{raw_title} {clean_desc}")
        if disc_match:
            val = int(disc_match.group(1))
            if 1 <= val <= 95:
                discount_pct = val

        # Si el título trae "en Amazon"
        if not merchant:
            lower_all = f"{title} {clean_desc}".lower()
            if "amazon" in lower_all or asin:
                merchant = "Amazon"
            elif "pccomponentes" in lower_all:
                merchant = "PcComponentes"
            elif "mediamarkt" in lower_all:
                merchant = "MediaMarkt"
            elif "el corte inglés" in lower_all or "el corte ingles" in lower_all:
                merchant = "El Corte Inglés"
            else:
                merchant = "Tienda"

        deal = Deal(
            deal_id=_make_deal_id(source_name, guid, target_url, title),
            title=title.strip(),
            source_name=source_name,
            original_url=target_url,
            merchant=merchant,
            asin=asin,
            price=price,
            old_price=old_price,
            discount_pct=discount_pct,
            image_url=image_url,
            description=clean_desc[:320],
            community_temp=community_temp,
        )
        deal.compute_discount()
        deals.append(deal)

    return deals


def fetch_rss_feed(feed_cfg: dict[str, Any], timeout: int = 12) -> list[Deal]:
    """Descarga y parsea un feed RSS con manejo seguro de errores."""
    url = str(feed_cfg.get("url", "")).strip()
    if not url:
        return []
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
            "Accept-Language": "es-ES,es;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            xml_bytes = resp.read()
        return parse_rss_xml(xml_bytes, feed_cfg)
    except (urllib.error.URLError, TimeoutError, ET.ParseError, OSError) as exc:
        print(f"[WARN] No se pudo leer el feed '{feed_cfg.get('name')}': {exc}")
        return []
