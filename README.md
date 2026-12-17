# kb-pulse-sync

Automated pipeline that scrapes support knowledge-base articles via Zendesk Help Center API, normalizes them into clean Markdown, and incrementally syncs deltas (`added`, `updated`, `skipped`) into a **Gemini File Search Store** via Python API.

## Setup

1. Clone the repository and create a Python 3.12+ virtual environment:
   ```bash
   python -m venv .venv
   # Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. Copy `.env.sample` to `.env` and set your Gemini API key:
   ```bash
   cp .env.sample .env
   # Edit .env -> GEMINI_API_KEY=your_key
   ```

## How to Run Locally

* **One-shot scrape + API delta sync:**
  ```bash
  python main.py
  ```
* **Run unit tests:**
  ```bash
  pytest -v
  ```
* **Run via Docker (one-shot, exits `0`):**
  ```bash
  docker build -t kb-pulse-sync .
  docker run --rm -e API_KEY=your_gemini_api_key kb-pulse-sync main.py
  ```
* **Quick terminal sanity query (optional):**
  ```bash
  python main.py --ask "How do I add a YouTube video?"
  ```
* **Local Web Chat Playground (connected directly to Gemini File Search Store):**
  ```bash
  python ui_test.py
  # Open http://127.0.0.1:8000 in your browser
  ```

## Chunking & Delta Sync Strategy

* **Cleaning:** Zendesk HTML bodies are parsed with BeautifulSoup (`script`, `style`, `nav`, `footer`, `aside`, ads/toc stripped; headings, code blocks, relative/anchor links, images, and YouTube links preserved) and saved as `<slug>.md` with `Title`, `Article URL`, and `Updated At` headers.
* **Chunking (`white_space_config`):** Uploaded via `google-genai` `upload_to_file_search_store` with `max_tokens_per_chunk=500` and `max_overlap_tokens=50`. A 500-token window keeps step-by-step setup procedures intact inside a single chunk, while a 50-token (~10%) overlap preserves context across section boundaries.
* **Stateless Delta Sync:** Each uploaded document stores `article_id` and `SHA-256` `content_hash` in Gemini `custom_metadata`. Re-runs compare hashes against the remote store to upload only new (`added`) or changed (`updated`, deleting stale remote versions first) articles while skipping unchanged ones (`skipped`), logging `added`, `updated`, `skipped`, `files_embedded`, and `chunks_embedded`.

## Daily Job Logs

* Scheduled daily via GitHub Actions (`.github/workflows/daily-sync.yml`, `01:00 UTC` / `08:00 GMT+7`) running `pytest` + Docker container sync and uploading `sync.log` as an artifact.
* **Workflow runs:** https://github.com/phangiadat/kb-pulse-sync/actions/workflows/daily-sync.yml
* **Verified Docker run log (`added=0 updated=0 skipped=50`, exit `0`):** https://github.com/phangiadat/kb-pulse-sync/actions/runs/50102009705

## Assistant Sanity Check Screenshot

* Verified via Gemini `FileSearch` tool attached to `fileSearchStores/kbpulsestore-41oa3e83rak2` using the verbatim system prompt (`python main.py --ask "How do I add a YouTube video?"` — Google AI Studio Chat Tools UI does not expose an API-created File Search Store selector).
* Output cites `Article URL: https://support.optisigns.com/hc/en-us/articles/360051014713-How-to-Use-YouTube-with-OptiSigns`.
* ![Assistant Sanity Check](docs/screenshot.png)
