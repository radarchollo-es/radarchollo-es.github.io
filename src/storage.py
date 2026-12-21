from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import DATA_DIR
from .models import Deal

STATE_FILE = DATA_DIR / "state.json"
MAX_SEEN_IDS = 3000


class DealStorage:
    """Almacenamiento JSON ligero y versionable en Git para deduplicación y catálogo."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or STATE_FILE
        self.data: dict[str, Any] = {
            "seen_ids": [],
            "seen_asins": [],
            "published_deals": [],
            "stats": {
                "total_published": 0,
                "total_shorts": 0,
                "total_fb_photos": 0,
                "last_fb_photo_utc": "",
                "last_run_utc": "",
            },
        }
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                self.data.update(loaded)
        except json.JSONDecodeError:
            pass

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.data["seen_ids"] = self.data["seen_ids"][-MAX_SEEN_IDS:]
        self.data["seen_asins"] = self.data["seen_asins"][-MAX_SEEN_IDS:]
        self.data["stats"]["last_run_utc"] = datetime.now(timezone.utc).isoformat(
            timespec="seconds"
        )
        tmp_path = self.path.with_suffix(".tmp")
        tmp_path.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        tmp_path.replace(self.path)

    def is_seen(self, deal: Deal) -> bool:
        if deal.deal_id in self.data["seen_ids"]:
            return True
        if deal.asin and deal.asin in self.data["seen_asins"]:
            return True
        return False

    def mark_seen(self, deal: Deal) -> None:
        if deal.deal_id not in self.data["seen_ids"]:
            self.data["seen_ids"].append(deal.deal_id)
        if deal.asin and deal.asin not in self.data["seen_asins"]:
            self.data["seen_asins"].append(deal.asin)

    def record_published(self, deal: Deal, max_deals_on_site: int = 60) -> None:
        self.mark_seen(deal)
        deals = [d for d in self.data["published_deals"] if d.get("deal_id") != deal.deal_id]
        deals.insert(0, deal.to_dict())
        self.data["published_deals"] = deals[:max_deals_on_site]
        self.data["stats"]["total_published"] = int(
            self.data["stats"].get("total_published", 0)
        ) + 1

    def get_published_deals(self) -> list[Deal]:
        return [Deal.from_dict(d) for d in self.data.get("published_deals", [])]

    def pick_best_deal_for_short(self, preferred_min_discount: int = 60) -> Deal | None:
        """Elige el mejor chollo reciente para Short priorizando descuentos >= 60% con foto y precio real."""
        candidates = [
            Deal.from_dict(d)
            for d in self.data.get("published_deals", [])
            if not d.get("short_generated")
        ]
        if not candidates:
            return None
        candidates.sort(
            key=lambda d: (
                d.is_monetized,
                (d.discount_pct or 0) >= preferred_min_discount,
                (d.discount_pct or 0) >= 45,
                d.old_price is not None and d.price is not None,
                bool(d.image_url),
                d.discount_pct or 0,
                d.score,
            ),
            reverse=True,
        )
        return candidates[0]

    def mark_short_generated(self, deal_id: str) -> None:
        for item in self.data.get("published_deals", []):
            if item.get("deal_id") == deal_id:
                item["short_generated"] = True
                break
        self.data["stats"]["total_shorts"] = int(
            self.data["stats"].get("total_shorts", 0)
        ) + 1

    def can_post_fb_photo(self, min_interval_minutes: int = 45) -> bool:
        """Evita publicar demasiadas fotos seguidas en Facebook respetando un intervalo seguro."""
        last_str = str(self.data.get("stats", {}).get("last_fb_photo_utc", "") or "")
        if not last_str:
            return True
        try:
            last_dt = datetime.fromisoformat(last_str)
            if last_dt.tzinfo is None:
                last_dt = last_dt.replace(tzinfo=timezone.utc)
            elapsed_min = (datetime.now(timezone.utc) - last_dt).total_seconds() / 60.0
            return elapsed_min >= min_interval_minutes
        except ValueError:
            return True

    def mark_fb_photo_posted(self) -> None:
        stats = self.data.setdefault("stats", {})
        stats["total_fb_photos"] = int(stats.get("total_fb_photos", 0)) + 1
        stats["last_fb_photo_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
