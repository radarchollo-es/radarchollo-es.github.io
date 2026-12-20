from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class Deal:
    """Representación normalizada de un chollo listo para filtrar y publicar."""

    deal_id: str
    title: str
    source_name: str
    original_url: str
    affiliate_url: str = ""
    merchant: str = "Tienda"
    asin: str = ""
    price: float | None = None
    old_price: float | None = None
    discount_pct: int | None = None
    image_url: str = ""
    description: str = ""
    category: str = "otros_top"
    category_label: str = "Otros Chollos Top"
    category_emoji: str = "🔥"
    score: int = 0
    community_temp: int | None = None
    is_monetized: bool = False
    published_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    channels_posted: list[str] = field(default_factory=list)
    short_generated: bool = False

    def compute_discount(self) -> int | None:
        if (
            self.price is not None
            and self.old_price is not None
            and self.old_price > self.price > 0
        ):
            pct = round((1 - (self.price / self.old_price)) * 100)
            if 1 <= pct <= 95:
                self.discount_pct = pct
        return self.discount_pct

    @property
    def target_url(self) -> str:
        return self.affiliate_url or self.original_url

    @property
    def savings_eur(self) -> float | None:
        if (
            self.price is not None
            and self.old_price is not None
            and self.old_price > self.price
        ):
            return round(self.old_price - self.price, 2)
        return None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Deal":
        valid = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**valid)
