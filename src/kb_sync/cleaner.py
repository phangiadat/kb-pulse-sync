"""HTML normalization and clean Markdown writer for support articles."""

from dataclasses import dataclass
import hashlib
import math
from pathlib import Path
import re
from bs4 import BeautifulSoup
from markdownify import markdownify

from kb_sync.scraper import ArticleRecord

_UNWANTED_TAGS = ("script", "style", "nav", "footer", "aside", "noscript")
_NOISE_PATTERN = re.compile(
    r"\b(nav|menu|breadcrumb|ad-banner|advertisement|cookie-banner|toc)\b",
    re.IGNORECASE,
)
_YT_EMBED_PATTERN = re.compile(
    r"(?:youtube\.com|youtube-nocookie\.com)/embed/([A-Za-z0-9_-]{6,})",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class CleanedArticle:
    """Normalized Markdown article ready for Gemini File Search sync."""

    article_id: str
    title: str
    slug: str
    html_url: str
    updated_at: str
    markdown: str
    content_hash: str
    file_path: Path
    estimated_chunks: int


def _replace_youtube_iframes(soup: BeautifulSoup) -> None:
    """Convert YouTube iframe embeds into standard links and drop other iframes."""
    for iframe in list(soup.find_all("iframe")):
        src = (iframe.get("src") or "").strip()
        match = _YT_EMBED_PATTERN.search(src)
        if match:
            video_id = match.group(1)
            label = (iframe.get("title") or "Video").strip() or "Video"
            link = soup.new_tag("a", href=f"https://www.youtube.com/watch?v={video_id}")
            link.string = label
            paragraph = soup.new_tag("p")
            paragraph.append(link)
            iframe.replace_with(paragraph)
        else:
            iframe.decompose()


def _strip_noise_elements(soup: BeautifulSoup) -> None:
    """Remove scripts, navigation, ads, and non-content HTML containers."""
    for tag in list(soup.find_all(_UNWANTED_TAGS)):
        tag.decompose()

    for element in list(soup.find_all(True)):
        if getattr(element, "attrs", None) is None:
            continue
        classes = " ".join(element.get("class") or [])
        elem_id = element.get("id") or ""
        if _NOISE_PATTERN.search(f"{classes} {elem_id}"):
            element.decompose()


def html_to_clean_markdown(body_html: str) -> str:
    """Convert article HTML body to clean Markdown preserving headings, links, images, and code."""
    soup = BeautifulSoup(body_html, "html.parser")
    _strip_noise_elements(soup)
    _replace_youtube_iframes(soup)

    raw_md = markdownify(
        str(soup),
        heading_style="ATX",
        bullets="-",
        strip=["span"],
    )
    lines = [line.rstrip() for line in raw_md.splitlines()]
    normalized = "\n".join(lines)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized).strip()
    return normalized


def estimate_chunks(text: str, max_tokens: int = 500, overlap_tokens: int = 50) -> int:
    """Estimate chunk count matching white_space_config parameters."""
    tokens = text.split()
    if not tokens:
        return 0
    if len(tokens) <= max_tokens:
        return 1
    step = max(1, max_tokens - overlap_tokens)
    return 1 + math.ceil((len(tokens) - max_tokens) / step)


def clean_and_save_articles(
    articles: list[ArticleRecord],
    output_dir: Path,
    max_tokens_per_chunk: int = 500,
    max_overlap_tokens: int = 50,
) -> list[CleanedArticle]:
    """Normalize articles to Markdown files with citation headers and SHA-256 hashes."""
    output_dir.mkdir(parents=True, exist_ok=True)
    cleaned: list[CleanedArticle] = []

    for article in articles:
        body_md = html_to_clean_markdown(article.body_html)
        full_md = (
            f"# {article.title}\n\n"
            f"Article URL: {article.html_url}\n"
            f"Updated At: {article.updated_at}\n\n"
            f"---\n\n"
            f"{body_md}\n"
        )
        file_path = output_dir / f"{article.slug}.md"
        file_path.write_text(full_md, encoding="utf-8")
        content_hash = hashlib.sha256(full_md.encode("utf-8")).hexdigest()
        chunks = estimate_chunks(
            full_md,
            max_tokens=max_tokens_per_chunk,
            overlap_tokens=max_overlap_tokens,
        )
        cleaned.append(
            CleanedArticle(
                article_id=article.article_id,
                title=article.title,
                slug=article.slug,
                html_url=article.html_url,
                updated_at=article.updated_at,
                markdown=full_md,
                content_hash=content_hash,
                file_path=file_path,
                estimated_chunks=chunks,
            )
        )
    return cleaned
