from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
import pytest

from kb_sync.cleaner import CleanedArticle
from kb_sync.vector_store import get_or_create_store, sync_articles


def _meta(key: str, val: str):
    return SimpleNamespace(key=key, string_value=val)


def _article(aid: str, h: str, tmp_path: Path) -> CleanedArticle:
    p = tmp_path / f"{aid}.md"
    p.write_text("# Doc\ncontent", encoding="utf-8")
    return CleanedArticle(
        article_id=aid,
        title=f"Title {aid}",
        slug=f"slug-{aid}",
        html_url=f"https://support.optisigns.com/hc/en-us/articles/{aid}",
        updated_at="2026-12-01T00:00:00Z",
        markdown="# Doc\ncontent",
        content_hash=h,
        file_path=p,
        estimated_chunks=2,
    )


def test_get_or_create_store_reuses_existing_by_display_name():
    client = MagicMock()
    client.file_search_stores.list.return_value = [
        SimpleNamespace(name="fileSearchStores/abc", display_name="kb-pulse-store")
    ]
    assert get_or_create_store(client, "kb-pulse-store") == "fileSearchStores/abc"
    client.file_search_stores.create.assert_not_called()


def test_get_or_create_store_creates_when_absent_and_respects_override():
    client = MagicMock()
    client.file_search_stores.list.return_value = []
    client.file_search_stores.create.return_value = SimpleNamespace(name="fileSearchStores/new1")
    assert get_or_create_store(client, "kb-pulse-store") == "fileSearchStores/new1"
    client.file_search_stores.create.assert_called_once_with(config={"display_name": "kb-pulse-store"})

    assert get_or_create_store(client, "kb-pulse-store", store_name_override="fileSearchStores/fixed") == "fileSearchStores/fixed"


def test_sync_articles_detects_added_updated_skipped_and_deletes_old_on_update(tmp_path: Path):
    client = MagicMock()
    client.file_search_stores.documents.list.return_value = [
        SimpleNamespace(
            name="fileSearchStores/s1/documents/d1",
            custom_metadata=[_meta("article_id", "1"), _meta("content_hash", "same-hash")],
        ),
        SimpleNamespace(
            name="fileSearchStores/s1/documents/d2",
            custom_metadata=[_meta("article_id", "2"), _meta("content_hash", "old-hash")],
        ),
    ]
    done_op = SimpleNamespace(done=True, error=None)
    client.file_search_stores.upload_to_file_search_store.return_value = done_op

    articles = [
        _article("1", "same-hash", tmp_path),
        _article("2", "new-hash", tmp_path),
        _article("3", "brand-new", tmp_path),
    ]
    stats = sync_articles(client, articles, "fileSearchStores/s1", upload_delay=0.0)
    assert stats.added == 1
    assert stats.updated == 1
    assert stats.skipped == 1
    assert stats.files_embedded == 2
    assert stats.chunks_embedded == 4
    client.file_search_stores.documents.delete.assert_called_once_with(
        name="fileSearchStores/s1/documents/d2",
        config={"force": True},
    )
    assert client.file_search_stores.upload_to_file_search_store.call_count == 2


def test_sync_articles_raises_on_operation_timeout_and_error(tmp_path: Path):
    client = MagicMock()
    client.file_search_stores.documents.list.return_value = []
    pending_op = SimpleNamespace(done=False, error=None)
    client.file_search_stores.upload_to_file_search_store.return_value = pending_op
    client.operations.get.return_value = pending_op

    with pytest.raises(TimeoutError):
        sync_articles(
            client,
            [_article("9", "h9", tmp_path)],
            "fileSearchStores/s1",
            poll_interval=0.01,
            operation_timeout=0.02,
            upload_delay=0.0,
        )

    err_op = SimpleNamespace(done=True, error="bad payload")
    client.file_search_stores.upload_to_file_search_store.return_value = err_op
    with pytest.raises(RuntimeError, match="bad payload"):
        sync_articles(
            client,
            [_article("10", "h10", tmp_path)],
            "fileSearchStores/s1",
            upload_delay=0.0,
        )


def test_build_genai_client_sets_http_timeout_and_retries(monkeypatch):
    from kb_sync.vector_store import build_genai_client

    captured = {}

    class DummyClient:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr("kb_sync.vector_store.genai.Client", DummyClient)
    build_genai_client("test-key")
    assert captured["api_key"] == "test-key"
    assert captured["http_options"].timeout == 60_000
    assert captured["http_options"].retry_options.attempts == 3


def test_ask_store_with_citations_extracts_grounding_chunks():
    from kb_sync.vector_store import ask_store_with_citations

    chunk = SimpleNamespace(
        retrieved_context=SimpleNamespace(
            title="360051014713-how-to-use-youtube-with-optisigns.md",
            file_search_store="fileSearchStores/s1",
            text="# How to Use YouTube with OptiSigns ...",
            custom_metadata=[
                _meta("article_id", "360051014713"),
                _meta(
                    "article_url",
                    "https://support.optisigns.com/hc/en-us/articles/360051014713-How-to-Use-YouTube-with-OptiSigns",
                ),
            ],
        )
    )
    fake_resp = SimpleNamespace(
        text="* Step 1\n\nArticle URL: https://support.optisigns.com/hc/en-us/articles/360051014713-How-to-Use-YouTube-with-OptiSigns",
        candidates=[
            SimpleNamespace(
                grounding_metadata=SimpleNamespace(grounding_chunks=[chunk])
            )
        ],
    )
    client = MagicMock()
    client.models.generate_content.return_value = fake_resp

    result = ask_store_with_citations(client, "fileSearchStores/s1", "How do I add a YouTube video?")
    assert "Article URL:" in result.answer
    assert len(result.citations) == 1
    assert result.citations[0].title == "360051014713-how-to-use-youtube-with-optisigns.md"
    assert result.citations[0].file_search_store == "fileSearchStores/s1"
    assert "360051014713-How-to-Use-YouTube-with-OptiSigns" in result.citations[0].article_url


def test_ask_store_with_citations_handles_missing_grounding_metadata():
    from kb_sync.vector_store import ask_store_with_citations

    client = MagicMock()
    client.models.generate_content.return_value = SimpleNamespace(text="No docs found.", candidates=[])

    result = ask_store_with_citations(client, "fileSearchStores/s1", "Unknown?")
    assert result.answer == "No docs found."
    assert result.citations == []
