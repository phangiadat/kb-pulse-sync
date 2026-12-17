"""Gemini File Search Store client and stateless delta sync engine."""

from dataclasses import dataclass
import logging
import time
from typing import Any

from google import genai
from google.genai import types

from kb_sync.cleaner import CleanedArticle

logger = logging.getLogger(__name__)

OPTIBOT_SYSTEM_PROMPT = (
    "You are OptiBot, the customer-support bot for OptiSigns.com.\n"
    "• Tone: helpful, factual, concise.\n"
    "• Only answer using the uploaded docs.\n"
    "• Max 5 bullet points; else link to the doc.\n"
    "• Cite up to 3 \"Article URL:\" lines per reply."
)


@dataclass(frozen=True)
class ExistingDoc:
    """Remote document metadata stored inside a Gemini File Search Store."""

    name: str
    content_hash: str


@dataclass(frozen=True)
class SyncStats:
    """Summary counts produced by one delta sync run."""

    store_name: str
    total_articles: int
    added: int
    updated: int
    skipped: int
    files_embedded: int
    chunks_embedded: int


def build_genai_client(
    api_key: str,
    timeout_ms: int = 60_000,
    retry_attempts: int = 3,
) -> genai.Client:
    """Create a Gemini SDK client with bounded HTTP timeout and transient retries."""
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=timeout_ms,
            retry_options=types.HttpRetryOptions(attempts=retry_attempts),
        ),
    )


def get_or_create_store(
    client: Any,
    store_display_name: str,
    store_name_override: str | None = None,
) -> str:
    """Return an existing File Search Store resource name or create a new one."""
    if store_name_override:
        logger.info("Using configured File Search Store: %s", store_name_override)
        return store_name_override

    for store in client.file_search_stores.list():
        if getattr(store, "display_name", None) == store_display_name:
            logger.info("Reusing existing File Search Store: %s (%s)", store.name, store_display_name)
            return store.name

    created = client.file_search_stores.create(config={"display_name": store_display_name})
    logger.info("Created new File Search Store: %s (%s)", created.name, store_display_name)
    return created.name


def _extract_metadata_map(doc: Any) -> dict[str, str]:
    result: dict[str, str] = {}
    for entry in getattr(doc, "custom_metadata", None) or []:
        key = getattr(entry, "key", None)
        val = getattr(entry, "string_value", None)
        if key and val is not None:
            result[key] = str(val)
    return result


def list_existing_documents(client: Any, store_name: str) -> dict[str, list[ExistingDoc]]:
    """Index existing documents in a File Search Store by article_id."""
    indexed: dict[str, list[ExistingDoc]] = {}
    for doc in client.file_search_stores.documents.list(parent=store_name):
        meta = _extract_metadata_map(doc)
        article_id = meta.get("article_id")
        if not article_id:
            continue
        indexed.setdefault(article_id, []).append(
            ExistingDoc(
                name=doc.name,
                content_hash=meta.get("content_hash", ""),
            )
        )
    return indexed


def _wait_for_operation(
    client: Any,
    operation: Any,
    poll_interval: float,
    operation_timeout: float,
) -> None:
    deadline = time.monotonic() + operation_timeout
    current = operation
    while not getattr(current, "done", False):
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Timed out waiting for File Search upload after {operation_timeout}s.")
        time.sleep(poll_interval)
        current = client.operations.get(current)

    err = getattr(current, "error", None)
    if err:
        raise RuntimeError(f"Gemini File Search upload failed: {err}")


def _upload_article(
    client: Any,
    store_name: str,
    article: CleanedArticle,
    max_tokens_per_chunk: int,
    max_overlap_tokens: int,
    poll_interval: float,
    operation_timeout: float,
) -> None:
    config = types.UploadToFileSearchStoreConfig(
        display_name=f"{article.slug}.md",
        mime_type="text/markdown",
        custom_metadata=[
            types.CustomMetadata(key="article_id", string_value=article.article_id),
            types.CustomMetadata(key="content_hash", string_value=article.content_hash),
            types.CustomMetadata(key="updated_at", string_value=article.updated_at),
            types.CustomMetadata(key="article_url", string_value=article.html_url),
        ],
        chunking_config=types.ChunkingConfig(
            white_space_config=types.WhiteSpaceConfig(
                max_tokens_per_chunk=max_tokens_per_chunk,
                max_overlap_tokens=max_overlap_tokens,
            )
        ),
    )
    operation = client.file_search_stores.upload_to_file_search_store(
        file_search_store_name=store_name,
        file=str(article.file_path),
        config=config,
    )
    _wait_for_operation(client, operation, poll_interval, operation_timeout)


def sync_articles(
    client: Any,
    articles: list[CleanedArticle],
    store_name: str,
    max_tokens_per_chunk: int = 500,
    max_overlap_tokens: int = 50,
    poll_interval: float = 2.0,
    operation_timeout: float = 180.0,
    upload_delay: float = 0.5,
) -> SyncStats:
    """Upload only new or changed Markdown articles to Gemini File Search Store."""
    existing_by_id = list_existing_documents(client, store_name)
    added = 0
    updated = 0
    skipped = 0
    files_embedded = 0
    chunks_embedded = 0

    for article in articles:
        existing_docs = existing_by_id.get(article.article_id, [])
        if len(existing_docs) == 1 and existing_docs[0].content_hash == article.content_hash:
            skipped += 1
            logger.debug("Skipped unchanged article %s (%s)", article.article_id, article.slug)
            continue

        if existing_docs:
            for stale_doc in existing_docs:
                client.file_search_stores.documents.delete(
                    name=stale_doc.name,
                    config={"force": True},
                )
            _upload_article(
                client,
                store_name,
                article,
                max_tokens_per_chunk,
                max_overlap_tokens,
                poll_interval,
                operation_timeout,
            )
            updated += 1
            logger.info("Updated article %s (%s, ~%d chunks)", article.article_id, article.slug, article.estimated_chunks)
        else:
            _upload_article(
                client,
                store_name,
                article,
                max_tokens_per_chunk,
                max_overlap_tokens,
                poll_interval,
                operation_timeout,
            )
            added += 1
            logger.info("Added article %s (%s, ~%d chunks)", article.article_id, article.slug, article.estimated_chunks)

        files_embedded += 1
        chunks_embedded += article.estimated_chunks
        if upload_delay > 0:
            time.sleep(upload_delay)

    logger.info(
        "Sync summary -> store=%s total=%d added=%d updated=%d skipped=%d files_embedded=%d chunks_embedded=%d",
        store_name,
        len(articles),
        added,
        updated,
        skipped,
        files_embedded,
        chunks_embedded,
    )
    return SyncStats(
        store_name=store_name,
        total_articles=len(articles),
        added=added,
        updated=updated,
        skipped=skipped,
        files_embedded=files_embedded,
        chunks_embedded=chunks_embedded,
    )


@dataclass(frozen=True)
class RetrievedCitation:
    """Grounded source chunk returned by Gemini File Search."""

    title: str
    file_search_store: str
    article_url: str
    snippet: str


@dataclass(frozen=True)
class AskResult:
    """Assistant answer together with retrieved File Search citations."""

    answer: str
    citations: list[RetrievedCitation]


def extract_citations(response: Any) -> list[RetrievedCitation]:
    """Extract source file names and metadata from Gemini GroundingMetadata."""
    candidates = getattr(response, "candidates", None) or []
    if not candidates:
        return []

    grounding_metadata = getattr(candidates[0], "grounding_metadata", None)
    chunks = getattr(grounding_metadata, "grounding_chunks", None) or []
    citations: list[RetrievedCitation] = []
    for chunk in chunks:
        ctx = getattr(chunk, "retrieved_context", None)
        if not ctx:
            continue
        meta = _extract_metadata_map(ctx)
        citations.append(
            RetrievedCitation(
                title=getattr(ctx, "title", None) or "unknown",
                file_search_store=getattr(ctx, "file_search_store", None) or "",
                article_url=meta.get("article_url", ""),
                snippet=(getattr(ctx, "text", None) or "").strip(),
            )
        )
    return citations


def ask_store_with_citations(
    client: Any,
    store_name: str,
    question: str,
    model: str = "gemini-3.5-flash-lite",
) -> AskResult:
    """Query the File Search Store and return both the answer and grounding citations."""
    response = client.models.generate_content(
        model=model,
        contents=question,
        config=types.GenerateContentConfig(
            system_instruction=OPTIBOT_SYSTEM_PROMPT,
            tools=[
                types.Tool(
                    file_search=types.FileSearch(
                        file_search_store_names=[store_name],
                    )
                )
            ],
        ),
    )
    return AskResult(
        answer=response.text or "",
        citations=extract_citations(response),
    )


def ask_store(client: Any, store_name: str, question: str, model: str = "gemini-3.5-flash-lite") -> str:
    """Query the File Search Store using the verbatim OptiBot system prompt."""
    return ask_store_with_citations(client, store_name, question, model=model).answer
