from types import SimpleNamespace
from unittest.mock import patch

from kb_sync.vector_store import AskResult, RetrievedCitation
import ui_test


def test_render_html_contains_required_ui_elements():
    cfg = SimpleNamespace(
        api_key="secret-key-1234",
        store_display_name="kb-pulse-store",
        file_search_store_name="fileSearchStores/s1",
        gemini_model="gemini-3.5-flash-lite",
    )
    html = ui_test.render_html(cfg, resolved_store="fileSearchStores/s1")
    assert "OptiBot Support Assistant (Gemini File Search Store)" in html
    assert "How do I add a YouTube video?" in html
    assert "Retrieved Citations / Grounding Metadata" in html
    assert "fileSearchStores/s1" in html
    assert "secret-key-1234" not in html


def test_handle_chat_request_returns_answer_and_citations():
    fake_cfg = SimpleNamespace(
        api_key="secret-key-1234",
        store_display_name="kb-pulse-store",
        file_search_store_name="fileSearchStores/s1",
        gemini_model="gemini-3.5-flash-lite",
    )
    fake_result = AskResult(
        answer="* Step 1\n\nArticle URL: https://support.optisigns.com/hc/en-us/articles/360051014713",
        citations=[
            RetrievedCitation(
                title="360051014713-how-to-use-youtube-with-optisigns.md",
                file_search_store="fileSearchStores/s1",
                article_url="https://support.optisigns.com/hc/en-us/articles/360051014713",
                snippet="Paste link into URL field.",
            )
        ],
    )
    with (
        patch("ui_test.build_genai_client"),
        patch("ui_test.get_or_create_store", return_value="fileSearchStores/s1"),
        patch("ui_test.ask_store_with_citations", return_value=fake_result),
    ):
        status, payload = ui_test.handle_chat_request(
            {"question": "How do I add a YouTube video?"},
            fake_cfg,
        )
    assert status == 200
    assert payload["store_name"] == "fileSearchStores/s1"
    assert payload["citations"][0]["title"] == "360051014713-how-to-use-youtube-with-optisigns.md"


def test_handle_chat_request_rejects_empty_question():
    fake_cfg = SimpleNamespace(
        api_key="k",
        store_display_name="kb-pulse-store",
        file_search_store_name="fileSearchStores/s1",
        gemini_model="gemini-3.5-flash-lite",
    )
    status, payload = ui_test.handle_chat_request({"question": "   "}, fake_cfg)
    assert status == 400
    assert "error" in payload
