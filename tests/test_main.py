from types import SimpleNamespace
from unittest.mock import patch
import main as entrypoint


def test_main_runs_pipeline_and_returns_zero(tmp_path):
    fake_cfg = SimpleNamespace(
        api_key="k",
        base_url="https://support.optisigns.com",
        locale="en-us",
        max_articles=30,
        seed_queries=("youtube",),
        store_display_name="kb-pulse-store",
        file_search_store_name=None,
        gemini_model="gemini-3.5-flash-lite",
        output_dir=tmp_path,
        max_tokens_per_chunk=500,
        max_overlap_tokens=50,
        upload_delay_seconds=0.0,
        poll_interval_seconds=0.01,
        operation_timeout_seconds=10.0,
    )
    fake_stats = SimpleNamespace(
        store_name="fileSearchStores/s1",
        total_articles=30,
        added=30,
        updated=0,
        skipped=0,
        files_embedded=30,
        chunks_embedded=60,
    )
    with (
        patch("main.load_config", return_value=fake_cfg),
        patch("main.scrape_articles", return_value=["raw"]),
        patch("main.clean_and_save_articles", return_value=["clean"]),
        patch("main.build_genai_client"),
        patch("main.get_or_create_store", return_value="fileSearchStores/s1"),
        patch("main.sync_articles", return_value=fake_stats),
    ):
        assert entrypoint.main([]) == 0


def test_main_ask_mode_queries_store_and_returns_zero(capsys):
    fake_cfg = SimpleNamespace(
        api_key="k",
        store_display_name="kb-pulse-store",
        file_search_store_name="fileSearchStores/s1",
        gemini_model="gemini-3.5-flash-lite",
    )
    with (
        patch("main.load_config", return_value=fake_cfg),
        patch("main.build_genai_client"),
        patch("main.get_or_create_store", return_value="fileSearchStores/s1"),
        patch("main.ask_store", return_value="Answer with Article URL: https://x") as mock_ask,
    ):
        code = entrypoint.main(["--ask", "How do I add a YouTube video?"])
        assert code == 0
        mock_ask.assert_called_once()
        assert "Article URL:" in capsys.readouterr().out


def test_main_ask_handles_non_cp1252_unicode_and_uses_build_client(monkeypatch):
    import io

    fake_cfg = SimpleNamespace(
        api_key="k",
        store_display_name="kb-pulse-store",
        file_search_store_name="fileSearchStores/s1",
        gemini_model="gemini-3.5-flash-lite",
    )
    buf = io.BytesIO()
    cp1252_stdout = io.TextIOWrapper(buf, encoding="cp1252", errors="strict")
    monkeypatch.setattr(entrypoint.sys, "stdout", cp1252_stdout)

    with (
        patch("main.load_config", return_value=fake_cfg),
        patch("main.build_genai_client") as mock_client_factory,
        patch("main.get_or_create_store", return_value="fileSearchStores/s1"),
        patch("main.ask_store", return_value="Step 1 → Warning ⚠ ✓"),
    ):
        code = entrypoint.main(["--ask", "How?"])
        assert code == 0
        mock_client_factory.assert_called_once_with("k")
        cp1252_stdout.flush()
        assert "→" in buf.getvalue().decode("utf-8")
