import pytest
from kb_sync.config import load_config


def test_load_config_prefers_gemini_api_key_and_falls_back_to_api_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("API_KEY", "fallback-key")
    cfg = load_config(load_dotenv_file=False)
    assert cfg.api_key == "fallback-key"

    monkeypatch.setenv("GEMINI_API_KEY", "primary-key")
    cfg2 = load_config(load_dotenv_file=False)
    assert cfg2.api_key == "primary-key"


def test_load_config_raises_when_no_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("API_KEY", raising=False)
    with pytest.raises(ValueError, match="GEMINI_API_KEY or API_KEY"):
        load_config(load_dotenv_file=False)


def test_load_config_parses_defaults_and_seed_queries(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("SEED_QUERIES", "youtube, weather , ")
    monkeypatch.setenv("MAX_ARTICLES", "40")
    cfg = load_config(load_dotenv_file=False)
    assert cfg.max_articles == 40
    assert cfg.seed_queries == ("youtube", "weather")
    assert cfg.max_tokens_per_chunk == 500
    assert cfg.max_overlap_tokens == 50
    assert cfg.gemini_model == "gemini-3.5-flash-lite"
