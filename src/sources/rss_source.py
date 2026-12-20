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
DISCOUNT_PATTERNS = [
    re.compile(r"-\s*(\d{2})\s*%"),
    re.compile(r"(\d{2})\s*%\s*(?:de\s+)?(?:descuento|dto\.?|rebaja|menos|off)", re.IGNORECASE),
    re.compile(r"(?:ahorra|descuento|rebaja|baja)\s+(?:un\s+|del\s+)?(\d{2})\s*%", re.IGNORECASE),
]
AMAZON_LINK_RE = re.compile(
    r"https?://(?:www\.)?(?:amazon\.es|amzn\.to|amzn\.eu)/[^\s\"'<>]+",
    re.IGNORECASE,
)
TEMP_PREFIX_RE = re.compile(r"^\s*(-?\d+)\s*°\s*[-–—:]\s*")
IMG_SRC_RE = re.compile(r'<img[^>]+src=["\']([^"\']+)["\']', re.IGNORECASE)
CHOLLOMETRO_THUMB_RE = re.compile(r"/re/\d+x\d+/qt/\d+/")
TAG_RE = re.compile(r"<[^>]+>")


def upgrade_image_url(url: str) -> str:
    """Convierte miniaturas 150x150 de Chollometro a imágenes HD 1024x1024."""
    if not url:
        return ""
    if "static.chollometro.com" in url:
        return CHOLLOMETRO_THUMB_RE.sub("/re/1024x1024/qt/90/", url)
    return url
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
                return upgrade_image_url(url)
    # 2. <img src="..."> dentro de la descripción HTML
    match = IMG_SRC_RE.search(raw_description or "")
    if match:
        return upgrade_image_url(html.unescape(match.group(1).strip()))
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


def _find_content_encoded(item: ET.Element) -> str:
    for child in item:
        if child.tag.split("}")[-1].lower() == "encoded" and child.text:
            return child.text
    return ""


def parse_rss_xml(
    xml_bytes: bytes,
    feed_cfg: dict[str, Any],
) -> list[Deal]:
    """Parsea un XML RSS de Chollometro, blogs españoles (Ofertitas, Blogdechollos...) o genérico."""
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
        raw_content = _find_content_encoded(item)
        full_raw_html = f"{raw_desc}\n{raw_content}"
        clean_desc = strip_html(raw_desc)
        full_clean_text = strip_html(full_raw_html)
        image_url = _extract_image(item, full_raw_html)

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
        asin = extract_asin(target_url) or extract_asin(full_raw_html)
        if not asin:
            amz_match = AMAZON_LINK_RE.search(full_raw_html)
            if amz_match:
                candidate_amz = html.unescape(amz_match.group(0))
                asin = extract_asin(candidate_amz)
                if asin:
                    target_url = f"https://www.amazon.es/dp/{asin}"
                elif "amzn." in candidate_amz or "amazon.es" in candidate_amz:
                    target_url = candidate_amz
        elif "amazon.es" not in target_url and feed_type == "blog":
            target_url = f"https://www.amazon.es/dp/{asin}"

        # Caso especial: CamelCamelCamel España
        if feed_type == "camel" or "camelcamelcamel.com" in link:
            merchant = "Amazon"
            camel_match = CAMEL_TITLE_RE.search(raw_title)
            if camel_match:
                title = camel_match.group(1).strip()
                price = parse_eur(camel_match.group(3)) or price
                old_price = parse_eur(camel_match.group(4)) or old_price
            if not asin:
                asin = extract_asin(link)
            if asin:
                target_url = f"https://www.amazon.es/dp/{asin}"

        # Extracción de precios desde título + texto completo
        search_text = f"{raw_title} {full_clean_text[:900]}"
        if price is None or old_price is None:
            found_prices = [
                p for p in (parse_eur(m.group(1)) for m in PRICE_RE.finditer(search_text))
                if p is not None
            ]
            if found_prices:
                if price is None:
                    price = found_prices[0]
                if old_price is None and len(found_prices) >= 2:
                    higher = [p for p in found_prices if p > price and p <= price * 6]
                    if higher:
                        old_price = max(higher)

        # Descuento explícito en texto (ej. "-62%", "60% de descuento", "ahorra un 65%")
        for dpat in DISCOUNT_PATTERNS:
            disc_match = dpat.search(search_text)
            if disc_match:
                val = int(disc_match.group(1))
                if 10 <= val <= 90:
                    discount_pct = val
                    break

        # Si tenemos precio + % explícito pero falta old_price, calcular PVP aproximado
        if price is not None and old_price is None and discount_pct is not None and 15 <= discount_pct <= 85:
            old_price = round(price / (1.0 - discount_pct / 100.0), 2)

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
