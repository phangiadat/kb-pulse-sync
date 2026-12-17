from unittest.mock import MagicMock
from kb_sync.scraper import derive_slug, scrape_articles


def test_derive_slug_uses_url_tail_and_normalizes_case():
    assert (
        derive_slug(
            "https://support.optisigns.com/hc/en-us/articles/360051014713-How-to-Use-YouTube-with-OptiSigns",
            "How to Use YouTube with OptiSigns",
            "360051014713",
        )
        == "360051014713-how-to-use-youtube-with-optisigns"
    )


def test_derive_slug_falls_back_to_id_and_title_when_url_has_no_slug():
    assert derive_slug("", "Hello World! & More", "999") == "999-hello-world-more"


def test_scrape_articles_merges_seeds_deduplicates_skips_drafts_and_caps_max():
    session = MagicMock()
    seed_resp = MagicMock(status_code=200)
    seed_resp.json.return_value = {
        "results": [
            {
                "id": 10,
                "title": "YouTube Guide",
                "html_url": "https://x/articles/10-yt",
                "updated_at": "2026-01-01T00:00:00Z",
                "body": "<p>yt</p>",
                "draft": False,
            },
            {
                "id": 11,
                "title": "Draft YT",
                "html_url": "https://x/articles/11-draft",
                "updated_at": "2026-01-01T00:00:00Z",
                "body": "<p>d</p>",
                "draft": True,
            },
        ]
    }
    page_resp = MagicMock(status_code=200)
    page_resp.json.return_value = {
        "articles": [
            {
                "id": 10,
                "title": "YouTube Guide",
                "html_url": "https://x/articles/10-yt",
                "updated_at": "2026-01-01T00:00:00Z",
                "body": "<p>yt</p>",
                "draft": False,
            },
            {
                "id": 20,
                "title": "Weather App",
                "html_url": "https://x/articles/20-weather",
                "updated_at": "2026-01-02T00:00:00Z",
                "body": "<p>w</p>",
                "draft": False,
            },
            {
                "id": 30,
                "title": "Empty",
                "html_url": "https://x/articles/30-empty",
                "updated_at": "2026-01-03T00:00:00Z",
                "body": "   ",
                "draft": False,
            },
            {
                "id": 40,
                "title": "Third",
                "html_url": "https://x/articles/40-third",
                "updated_at": "2026-01-04T00:00:00Z",
                "body": "<p>3</p>",
                "draft": False,
            },
        ],
        "next_page": None,
    }
    session.get.side_effect = [seed_resp, page_resp]

    articles = scrape_articles(
        "https://support.optisigns.com",
        max_articles=2,
        seed_queries=("youtube",),
        session=session,
    )
    assert [a.article_id for a in articles] == ["10", "20"]
    assert articles[0].slug == "10-yt"
    assert articles[1].slug == "20-weather"
