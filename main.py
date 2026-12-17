"""CLI entrypoint for scraping, cleaning, and syncing support articles to Gemini File Search."""

import argparse
import logging
from pathlib import Path
import sys

_SRC_DIR = Path(__file__).resolve().parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from kb_sync.cleaner import clean_and_save_articles
from kb_sync.config import Config, load_config
from kb_sync.scraper import scrape_articles
from kb_sync.vector_store import (
    SyncStats,
    ask_store,
    build_genai_client,
    get_or_create_store,
    sync_articles,
)

logger = logging.getLogger(__name__)


def run_pipeline(cfg: Config) -> SyncStats:
    """Execute one-shot scrape -> clean -> delta sync run."""
    raw_articles = scrape_articles(
        base_url=cfg.base_url,
        locale=cfg.locale,
        max_articles=cfg.max_articles,
        seed_queries=cfg.seed_queries,
    )
    cleaned_articles = clean_and_save_articles(
        articles=raw_articles,
        output_dir=cfg.output_dir,
        max_tokens_per_chunk=cfg.max_tokens_per_chunk,
        max_overlap_tokens=cfg.max_overlap_tokens,
    )
    client = build_genai_client(cfg.api_key)
    store_name = get_or_create_store(
        client=client,
        store_display_name=cfg.store_display_name,
        store_name_override=cfg.file_search_store_name,
    )
    return sync_articles(
        client=client,
        articles=cleaned_articles,
        store_name=store_name,
        max_tokens_per_chunk=cfg.max_tokens_per_chunk,
        max_overlap_tokens=cfg.max_overlap_tokens,
        poll_interval=cfg.poll_interval_seconds,
        operation_timeout=cfg.operation_timeout_seconds,
        upload_delay=cfg.upload_delay_seconds,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="KB Pulse Sync - Scrape & sync to Gemini File Search")
    parser.add_argument(
        "--ask",
        type=str,
        default=None,
        help="Optional question to query the configured File Search Store instead of syncing.",
    )
    return parser


def _configure_utf8_streams() -> None:
    """Ensure stdout/stderr never crash on Windows cp1252 consoles."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_streams()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        stream=sys.stdout,
    )
    args = build_parser().parse_args(argv)
    cfg = load_config()

    if args.ask:
        client = build_genai_client(cfg.api_key)
        store_name = get_or_create_store(
            client=client,
            store_display_name=cfg.store_display_name,
            store_name_override=cfg.file_search_store_name,
        )
        answer = ask_store(client, store_name, args.ask, model=cfg.gemini_model)
        print(answer)
        return 0

    stats = run_pipeline(cfg)
    logger.info(
        "Completed daily sync: store=%s scraped=%d added=%d updated=%d skipped=%d files_embedded=%d chunks_embedded=%d",
        stats.store_name,
        stats.total_articles,
        stats.added,
        stats.updated,
        stats.skipped,
        stats.files_embedded,
        stats.chunks_embedded,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
