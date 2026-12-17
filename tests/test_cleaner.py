from pathlib import Path
from kb_sync.cleaner import clean_and_save_articles, estimate_chunks, html_to_clean_markdown
from kb_sync.scraper import ArticleRecord


def test_html_to_clean_markdown_preserves_headings_code_relative_links_images_and_youtube():
    raw = """
    <nav>Site Nav</nav>
    <div class="ad-banner">Buy Now</div>
    <h2>Setup Steps</h2>
    <p>See <a href="/hc/en-us/articles/123-guide">Guide</a> or <a href="#step2">Step 2</a>.</p>
    <img src="https://support.optisigns.com/hc/article_attachments/123/step1.png" alt="Step 1 UI" />
    <iframe src="https://www.youtube.com/embed/dQw4w9WgXcQ" title="YouTube demo"></iframe>
    <iframe src="https://tracker.example.com/pixel"></iframe>
    <pre><code>curl -X GET https://example.com</code></pre>
    <script>alert(1)</script>
    """
    md = html_to_clean_markdown(raw)
    assert "Site Nav" not in md
    assert "Buy Now" not in md
    assert "alert(1)" not in md
    assert "tracker.example.com" not in md
    assert "## Setup Steps" in md
    assert "[Guide](/hc/en-us/articles/123-guide)" in md
    assert "[Step 2](#step2)" in md
    assert "![Step 1 UI](https://support.optisigns.com/hc/article_attachments/123/step1.png)" in md
    assert "[YouTube demo](https://www.youtube.com/watch?v=dQw4w9WgXcQ)" in md
    assert "```" in md and "curl -X GET https://example.com" in md


def test_clean_and_save_articles_writes_utf8_markdown_with_url_and_hash(tmp_path: Path):
    article = ArticleRecord(
        article_id="360051014713",
        title="How to Use YouTube with OptiSigns",
        slug="360051014713-how-to-use-youtube-with-optisigns",
        html_url="https://support.optisigns.com/hc/en-us/articles/360051014713-How-to-Use-YouTube-with-OptiSigns",
        updated_at="2026-11-25T18:07:32Z",
        body_html="<h3>Step 1 — Chọn video</h3><p>Paste link.</p>",
    )
    cleaned = clean_and_save_articles([article], tmp_path)
    assert len(cleaned) == 1
    doc = cleaned[0]
    assert doc.file_path == tmp_path / "360051014713-how-to-use-youtube-with-optisigns.md"
    text = doc.file_path.read_text(encoding="utf-8")
    assert "Article URL: https://support.optisigns.com/hc/en-us/articles/360051014713-How-to-Use-YouTube-with-OptiSigns" in text
    assert "### Step 1 — Chọn video" in text
    assert len(doc.content_hash) == 64
    assert doc.estimated_chunks >= 1


def test_estimate_chunks_handles_overlap():
    exact_two = " ".join(f"w{i}" for i in range(950))
    three_chunks = " ".join(f"w{i}" for i in range(951))
    assert estimate_chunks(exact_two, max_tokens=500, overlap_tokens=50) == 2
    assert estimate_chunks(three_chunks, max_tokens=500, overlap_tokens=50) == 3
