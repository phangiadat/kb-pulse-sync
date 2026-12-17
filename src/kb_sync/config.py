"""Configuration loading for kb-pulse-sync."""

from dataclasses import dataclass
import os
from pathlib import Path
from dotenv import load_dotenv


@dataclass(frozen=True)
class Config:
    """Runtime settings for scraping, cleaning, and Gemini File Search sync."""

    api_key: str
    base_url: str = "https://support.optisigns.com"
    locale: str = "en-us"
    max_articles: int = 50
    seed_queries: tuple[str, ...] = ("youtube",)
    store_display_name: str = "kb-pulse-store"
    file_search_store_name: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    output_dir: Path = Path("data/articles")
    max_tokens_per_chunk: int = 500
    max_overlap_tokens: int = 50
    upload_delay_seconds: float = 0.5
    poll_interval_seconds: float = 2.0
    operation_timeout_seconds: float = 180.0


def _parse_seed_queries(raw: str) -> tuple[str, ...]:
    items = [part.strip() for part in raw.split(",")]
    return tuple(item for item in items if item)


def load_config(load_dotenv_file: bool = True) -> Config:
    """Load configuration from environment variables (and optional .env file)."""
    if load_dotenv_file:
        load_dotenv()

    api_key = (os.getenv("GEMINI_API_KEY") or os.getenv("API_KEY") or "").strip()
    if not api_key:
        raise ValueError("Missing API key: set GEMINI_API_KEY or API_KEY environment variable.")

    store_override = (os.getenv("FILE_SEARCH_STORE_NAME") or "").strip() or None

    return Config(
        api_key=api_key,
        base_url=os.getenv("SUPPORT_BASE_URL", "https://support.optisigns.com").rstrip("/"),
        locale=os.getenv("SUPPORT_LOCALE", "en-us").strip(),
        max_articles=int(os.getenv("MAX_ARTICLES", "50")),
        seed_queries=_parse_seed_queries(os.getenv("SEED_QUERIES", "youtube")),
        store_display_name=os.getenv("STORE_DISPLAY_NAME", "kb-pulse-store").strip(),
        file_search_store_name=store_override,
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip(),
        output_dir=Path(os.getenv("OUTPUT_DIR", "data/articles")),
        max_tokens_per_chunk=int(os.getenv("MAX_TOKENS_PER_CHUNK", "500")),
        max_overlap_tokens=int(os.getenv("MAX_OVERLAP_TOKENS", "50")),
        upload_delay_seconds=float(os.getenv("UPLOAD_DELAY_SECONDS", "0.5")),
        poll_interval_seconds=float(os.getenv("POLL_INTERVAL_SECONDS", "2.0")),
        operation_timeout_seconds=float(os.getenv("OPERATION_TIMEOUT_SECONDS", "180.0")),
    )
