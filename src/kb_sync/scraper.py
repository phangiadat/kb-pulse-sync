"""Zendesk Help Center API client for fetching support articles."""

from dataclasses import dataclass
import logging
import re
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ArticleRecord:
    """Raw support article returned by Zendesk Help Center API."""

    article_id: str
    title: str
    slug: str
    html_url: str
    updated_at: str
    body_html: str


def build_session() -> requests.Session:
    """Create a requests Session configured with retry/backoff for transient errors."""
    session = requests.Session()
    retry = Retry(
        total=3,
        backoff_factor=1.0,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def derive_slug(html_url: str, title: str, article_id: str) -> str:
    """Derive a stable, filesystem-safe lowercase slug from article URL or title."""
    path = urlparse(html_url).path.rstrip("/")
    tail = path.rsplit("/", 1)[-1] if path else ""
    candidate = tail if tail and tail != "articles" else f"{article_id}-{title}"
    slug = re.sub(r"[^a-z0-9-]+", "-", candidate.lower()).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    return (slug[:100].rstrip("-") or str(article_id))


def _append_valid_articles(
    raw_items: list[dict],
    articles: list[ArticleRecord],
    seen_ids: set[str],
    max_articles: int,
) -> bool:
    """Append non-draft, non-empty articles while preserving order. Returns True if cap reached."""
    for item in raw_items:
        if max_articles > 0 and len(articles) >= max_articles:
            return True
        if item.get("draft"):
            continue
        body_html = (item.get("body") or "").strip()
        if not body_html:
            continue

        article_id = str(item.get("id", "")).strip()
        if not article_id or article_id in seen_ids:
            continue

        seen_ids.add(article_id)
        title = (item.get("title") or f"Article {article_id}").strip()
        html_url = (item.get("html_url") or "").strip()
        updated_at = (item.get("updated_at") or "").strip()
        articles.append(
            ArticleRecord(
                article_id=article_id,
                title=title,
                slug=derive_slug(html_url, title, article_id),
                html_url=html_url,
                updated_at=updated_at,
                body_html=body_html,
            )
        )
    return max_articles > 0 and len(articles) >= max_articles


def scrape_articles(
    base_url: str,
    locale: str = "en-us",
    max_articles: int = 50,
    seed_queries: tuple[str, ...] = ("youtube",),
    session: requests.Session | None = None,
) -> list[ArticleRecord]:
    """Fetch articles via Zendesk Help Center API, prioritizing seed queries."""
    own_session = session is None
    http = session or build_session()
    articles: list[ArticleRecord] = []
    seen_ids: set[str] = set()
    base = base_url.rstrip("/")

    try:
        for query in seed_queries:
            resp = http.get(
                f"{base}/api/v2/help_center/articles/search.json",
                params={"query": query, "locale": locale, "per_page": 10},
                timeout=20,
            )
            resp.raise_for_status()
            payload = resp.json()
            if _append_valid_articles(payload.get("results", []), articles, seen_ids, max_articles):
                return articles

        next_url: str | None = f"{base}/api/v2/help_center/{locale}/articles.json?per_page=50"
        while next_url:
            resp = http.get(next_url, timeout=20)
            resp.raise_for_status()
            payload = resp.json()
            if _append_valid_articles(payload.get("articles", []), articles, seen_ids, max_articles):
                break
            next_url = payload.get("next_page")
    finally:
        if own_session:
            http.close()

    logger.info("Scraped %d articles from %s", len(articles), base)
    return articles
