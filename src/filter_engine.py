from __future__ import annotations

from typing import Any

from .config import Settings
from .models import Deal


def classify_and_score(
    deal: Deal,
    settings: Settings,
    source_weight: int = 10,
) -> tuple[bool, str]:
    """Evalúa un chollo, asigna categoría y score (0-100) y decide si pasa el filtro."""
    brand: dict[str, Any] = settings.brand
    text = f"{deal.title} {deal.description}".lower()

    # 1. Bloqueo de spam / promociones no deseadas
    for bad in brand.get("blocked_keywords", []):
        if bad.lower() in text:
            return False, f"bloqueado por keyword '{bad}'"

    # 2. Rango de precios
    min_price = float(brand.get("min_price_eur", 8.0))
    max_price = float(brand.get("max_price_eur", 1500.0))
    if deal.price is not None:
        if deal.price < min_price:
            return False, f"precio demasiado bajo ({deal.price}€ < {min_price}€)"
        if deal.price > max_price:
            return False, f"precio demasiado alto ({deal.price}€ > {max_price}€)"

    # 3. Recalcular descuento y aplicar doble puerta TOP (mucho descuento O superventas muy caliente)
    deal.compute_discount()
    min_discount = int(brand.get("min_discount_pct", 15))
    top_discount = int(brand.get("top_discount_threshold", 55))
    top_temp = int(brand.get("top_sales_temp_threshold", 250))

    if deal.discount_pct is not None and deal.discount_pct < min_discount:
        return False, f"descuento insuficiente ({deal.discount_pct}% < {min_discount}%)"

    # Regla de curación TOP: solo pasa si tiene MUCHO descuento (>=55%) O MUCHAS VENTAS/HYPE (temp >= 250°)
    is_mega_discount = (deal.discount_pct or 0) >= top_discount
    is_high_sales_viral = (deal.community_temp or 0) >= top_temp
    if not (is_mega_discount or is_high_sales_viral):
        return (
            False,
            f"no alcanza nivel TOP (dto={deal.discount_pct}% < {top_discount}% y temp={deal.community_temp} < {top_temp}°)",
        )

    # 4. Clasificar categoría por nicho
    categories: dict[str, Any] = brand.get("categories", {})
    matched_cat = "otros_top"
    best_hits = 0
    for cat_key, cat_cfg in categories.items():
        keywords = cat_cfg.get("keywords", [])
        hits = sum(1 for kw in keywords if kw.lower() in text)
        if hits > best_hits:
            best_hits = hits
            matched_cat = cat_key

    cat_info = categories.get(matched_cat, {})
    deal.category = matched_cat
    deal.category_label = str(cat_info.get("label", "Otros Chollos Top"))
    deal.category_emoji = str(cat_info.get("emoji", "🔥"))

    # 5. Cálculo del score (0-100)
    score = 20 + source_weight
    score += int(cat_info.get("bonus_score", 0))

    if deal.discount_pct is not None:
        if deal.discount_pct >= 60:
            score += 40
        elif deal.discount_pct >= 50:
            score += 32
        elif deal.discount_pct >= 35:
            score += 22
        elif deal.discount_pct >= 25:
            score += 14
        elif deal.discount_pct >= 15:
            score += 6

    # Bonus por Amazon (mejor conversión y carrito 24h)
    if deal.merchant.lower() == "amazon":
        score += 18 if brand.get("prefer_amazon", True) else 8

    # Bonus por imagen disponible (vital para Telegram, Pinterest, Shorts y Web)
    if deal.image_url:
        score += 6

    # Bonus por ticket medio rentable y compra impulsiva (12 € - 75 € convierte rapidísimo)
    if deal.price is not None:
        if 12 <= deal.price <= 75:
            score += 12
        elif 75 < deal.price <= 350:
            score += 8

    # Bonus por temperatura/validación comunitaria (si existe)
    if deal.community_temp is not None:
        if deal.community_temp < 0:
            return False, f"temperatura negativa ({deal.community_temp}°)"
        if deal.community_temp >= 500:
            score += 20
        elif deal.community_temp >= 200:
            score += 12
        elif deal.community_temp >= 80:
            score += 6

    # Bonus por palabras de alta conversión
    for booster in ("mínimo histórico", "minimo historico", "oferta flash", "cupón", "cupon"):
        if booster in text:
            score += 6
            break

    deal.score = min(score, 100)

    min_score = int(brand.get("min_score", 45))
    if deal.score < min_score:
        return False, f"score insuficiente ({deal.score} < {min_score})"

    # Regla de monetización: cuando AMAZON_TAG está activo, priorizar enlaces monetizados
    if (
        brand.get("only_monetized_when_live", True)
        and (settings.amazon_tag or settings.awin_aff_id)
        and not deal.is_monetized
        and deal.score < 85
    ):
        return False, "sin afiliado activo y score < 85"

    return True, "ok"
