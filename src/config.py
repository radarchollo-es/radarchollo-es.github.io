from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config" / "brand.json"
DATA_DIR = BASE_DIR / "data"
DOCS_DIR = BASE_DIR / "docs"
OUTPUT_DIR = BASE_DIR / "output"


def load_dotenv(dotenv_path: Path | None = None) -> None:
    """Carga un archivo .env simple sin dependencias externas."""
    path = dotenv_path or (BASE_DIR / ".env")
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass
class Settings:
    brand: dict[str, Any]
    amazon_tag: str
    awin_aff_id: str
    telegram_bot_token: str
    telegram_channel_id: str
    telegram_admin_chat_id: str
    x_api_key: str
    x_api_secret: str
    x_access_token: str
    x_access_secret: str
    bluesky_handle: str
    bluesky_app_password: str
    pinterest_access_token: str
    pinterest_board_id: str
    youtube_client_id: str
    youtube_client_secret: str
    youtube_refresh_token: str
    meta_access_token: str
    fb_page_id: str
    ig_access_token: str
    ig_user_id: str
    tiktok_client_key: str
    tiktok_client_secret: str
    tiktok_refresh_token: str
    tiktok_access_token: str
    tiktok_direct_publish: bool
    site_url: str
    telegram_channel_url: str

    @property
    def brand_name(self) -> str:
        return str(self.brand.get("brand_name", "RadarChollo"))

    @property
    def tagline(self) -> str:
        return str(self.brand.get("tagline", "Chollos y ofertas reales cada día"))

    @property
    def has_telegram(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_channel_id)

    @property
    def has_x(self) -> bool:
        return all([self.x_api_key, self.x_api_secret, self.x_access_token, self.x_access_secret])

    @property
    def has_bluesky(self) -> bool:
        return bool(self.bluesky_handle and self.bluesky_app_password)

    @property
    def has_pinterest(self) -> bool:
        return bool(self.pinterest_access_token and self.pinterest_board_id)

    @property
    def has_youtube(self) -> bool:
        return all([self.youtube_client_id, self.youtube_client_secret, self.youtube_refresh_token])

    @property
    def has_facebook(self) -> bool:
        return bool(self.meta_access_token and self.fb_page_id)

    @property
    def has_instagram(self) -> bool:
        return bool(self.ig_access_token or (self.meta_access_token and self.ig_user_id))

    @property
    def has_tiktok(self) -> bool:
        return bool(
            self.tiktok_access_token
            or (self.tiktok_client_key and self.tiktok_client_secret and self.tiktok_refresh_token)
        )


def load_settings() -> Settings:
    load_dotenv()
    brand = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    site_url = os.getenv("SITE_URL", "").strip() or str(brand.get("site_url", "")).strip()
    tg_url = (
        os.getenv("TELEGRAM_CHANNEL_URL", "").strip()
        or str(brand.get("telegram_channel_url", "")).strip()
    )
    return Settings(
        brand=brand,
        amazon_tag=os.getenv("AMAZON_TAG", "").strip(),
        awin_aff_id=os.getenv("AWIN_AFF_ID", "").strip(),
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        telegram_channel_id=os.getenv("TELEGRAM_CHANNEL_ID", "").strip(),
        telegram_admin_chat_id=os.getenv("TELEGRAM_ADMIN_CHAT_ID", "").strip(),
        x_api_key=os.getenv("X_API_KEY", "").strip(),
        x_api_secret=os.getenv("X_API_SECRET", "").strip(),
        x_access_token=os.getenv("X_ACCESS_TOKEN", "").strip(),
        x_access_secret=os.getenv("X_ACCESS_SECRET", "").strip(),
        bluesky_handle=os.getenv("BLUESKY_HANDLE", "").strip(),
        bluesky_app_password=os.getenv("BLUESKY_APP_PASSWORD", "").strip(),
        pinterest_access_token=os.getenv("PINTEREST_ACCESS_TOKEN", "").strip(),
        pinterest_board_id=os.getenv("PINTEREST_BOARD_ID", "").strip(),
        youtube_client_id=os.getenv("YOUTUBE_CLIENT_ID", "").strip(),
        youtube_client_secret=os.getenv("YOUTUBE_CLIENT_SECRET", "").strip(),
        youtube_refresh_token=os.getenv("YOUTUBE_REFRESH_TOKEN", "").strip(),
        meta_access_token=os.getenv("META_ACCESS_TOKEN", "").strip(),
        fb_page_id=os.getenv("FB_PAGE_ID", "").strip(),
        ig_access_token=os.getenv("IG_ACCESS_TOKEN", "").strip(),
        ig_user_id=os.getenv("IG_USER_ID", "").strip(),
        tiktok_client_key=os.getenv("TIKTOK_CLIENT_KEY", "").strip(),
        tiktok_client_secret=os.getenv("TIKTOK_CLIENT_SECRET", "").strip(),
        tiktok_refresh_token=os.getenv("TIKTOK_REFRESH_TOKEN", "").strip(),
        tiktok_access_token=os.getenv("TIKTOK_ACCESS_TOKEN", "").strip(),
        tiktok_direct_publish=os.getenv("TIKTOK_DIRECT_PUBLISH", "").strip().lower() in ("1", "true", "yes"),
        site_url=site_url.rstrip("/"),
        telegram_channel_url=tg_url,
    )
