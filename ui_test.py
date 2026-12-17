"""Local web chat playground for testing OptiBot against Gemini File Search Store."""

import argparse
from dataclasses import asdict
import html
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
from pathlib import Path
import sys
from typing import Any

_SRC_DIR = Path(__file__).resolve().parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from kb_sync.config import Config, load_config
from kb_sync.vector_store import (
    OPTIBOT_SYSTEM_PROMPT,
    ask_store_with_citations,
    build_genai_client,
    get_or_create_store,
)

logger = logging.getLogger(__name__)

_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>OptiBot Support Assistant (Gemini File Search Store)</title>
  <style>
    :root {
      --bg: #0f1117;
      --panel: #171a23;
      --panel-2: #1f2430;
      --border: #2c3344;
      --text: #e6e9f2;
      --muted: #9aa4b8;
      --accent: #4c8bf5;
      --accent-soft: rgba(76, 139, 245, 0.14);
      --green: #34d399;
      --green-soft: rgba(52, 211, 153, 0.14);
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      height: 100vh;
      display: grid;
      grid-template-columns: 330px 1fr;
    }
    aside {
      background: var(--panel);
      border-right: 1px solid var(--border);
      padding: 18px;
      display: flex;
      flex-direction: column;
      gap: 14px;
      overflow-y: auto;
    }
    .brand { font-size: 14px; font-weight: 700; letter-spacing: 0.02em; color: #fff; }
    .badge {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 8px 10px;
      border-radius: 8px;
      font-size: 12px;
      background: var(--green-soft);
      color: var(--green);
      border: 1px solid rgba(52, 211, 153, 0.3);
    }
    .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--green); flex-shrink: 0; }
    .field { display: flex; flex-direction: column; gap: 5px; }
    .field label { font-size: 11px; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); }
    .field input, .field textarea {
      width: 100%;
      background: var(--panel-2);
      border: 1px solid var(--border);
      border-radius: 8px;
      color: var(--text);
      padding: 8px 10px;
      font-size: 12.5px;
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    }
    .prompt-box {
      background: var(--panel-2);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 10px;
      font-size: 12px;
      line-height: 1.45;
      white-space: pre-wrap;
      color: #cbd5e1;
    }
    main {
      display: flex;
      flex-direction: column;
      height: 100vh;
      min-width: 0;
    }
    header {
      padding: 14px 24px;
      border-bottom: 1px solid var(--border);
      background: var(--panel);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }
    header h1 { margin: 0; font-size: 16px; font-weight: 600; }
    .store-pill {
      font-size: 12px;
      color: #93c5fd;
      background: var(--accent-soft);
      border: 1px solid rgba(76, 139, 245, 0.35);
      padding: 5px 10px;
      border-radius: 999px;
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      max-width: 420px;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .quick-bar {
      padding: 10px 24px;
      border-bottom: 1px solid var(--border);
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
      background: rgba(23, 26, 35, 0.6);
    }
    .quick-label { font-size: 12px; color: var(--muted); }
    .chip {
      background: var(--panel-2);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 999px;
      padding: 6px 12px;
      font-size: 12.5px;
      cursor: pointer;
      transition: border-color 0.15s, background 0.15s;
    }
    .chip:hover { border-color: var(--accent); background: var(--accent-soft); }
    #chat {
      flex: 1;
      overflow-y: auto;
      padding: 20px 24px;
      display: flex;
      flex-direction: column;
      gap: 16px;
    }
    .msg {
      max-width: 860px;
      padding: 14px 16px;
      border-radius: 12px;
      line-height: 1.55;
      font-size: 14px;
    }
    .msg.user {
      align-self: flex-end;
      background: var(--accent);
      color: #fff;
    }
    .msg.bot {
      align-self: flex-start;
      background: var(--panel);
      border: 1px solid var(--border);
      width: 100%;
    }
    .msg.bot ul { margin: 8px 0; padding-left: 20px; }
    .msg.bot li { margin: 4px 0; }
    .msg.bot a { color: #7dd3fc; text-decoration: underline; word-break: break-all; }
    details.citations {
      margin-top: 12px;
      background: var(--panel-2);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 8px 12px;
      font-size: 12.5px;
    }
    details.citations summary {
      cursor: pointer;
      font-weight: 600;
      color: #93c5fd;
    }
    .chunk-card {
      margin-top: 8px;
      padding: 8px 10px;
      border-radius: 6px;
      background: var(--bg);
      border: 1px solid var(--border);
    }
    .chunk-title { font-weight: 600; color: var(--green); font-family: monospace; }
    .chunk-meta { color: var(--muted); font-size: 11.5px; margin: 3px 0; word-break: break-all; }
    .chunk-snippet { color: #cbd5e1; font-size: 12px; margin-top: 4px; white-space: pre-wrap; }
    form.composer {
      padding: 14px 24px;
      border-top: 1px solid var(--border);
      background: var(--panel);
      display: flex;
      gap: 10px;
    }
    form.composer input {
      flex: 1;
      background: var(--panel-2);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 11px 14px;
      color: var(--text);
      font-size: 14px;
      outline: none;
    }
    form.composer input:focus { border-color: var(--accent); }
    form.composer button {
      background: var(--accent);
      color: #fff;
      border: none;
      border-radius: 10px;
      padding: 0 20px;
      font-weight: 600;
      font-size: 14px;
      cursor: pointer;
    }
    form.composer button:disabled { opacity: 0.55; cursor: not-allowed; }
    .empty-hint { color: var(--muted); font-size: 13.5px; text-align: center; margin-top: 40px; }
  </style>
</head>
<body>
  <aside>
    <div class="brand">Gemini File Search Connection</div>
    <div class="badge"><span class="dot"></span><span>Connected via API (no UI upload)</span></div>
    <div class="field">
      <label>Store Display Name</label>
      <input type="text" value="__DISPLAY_NAME__" readonly />
    </div>
    <div class="field">
      <label>FileSearchStore ID</label>
      <input id="storeInput" type="text" value="__STORE_NAME__" />
    </div>
    <div class="field">
      <label>Gemini Model</label>
      <input id="modelInput" type="text" value="__MODEL__" />
    </div>
    <div class="field">
      <label>GEMINI_API_KEY</label>
      <input id="apiKeyInput" type="password" placeholder="Loaded from .env (override optional)" />
    </div>
    <div class="field">
      <label>System Instruction (Verbatim)</label>
      <div class="prompt-box">__SYSTEM_PROMPT__</div>
    </div>
  </aside>

  <main>
    <header>
      <h1>OptiBot Support Assistant (Gemini File Search Store)</h1>
      <div class="store-pill" id="storePill">__STORE_NAME__</div>
    </header>
    <div class="quick-bar">
      <span class="quick-label">Quick test:</span>
      <button type="button" class="chip" data-q="How do I add a YouTube video?">How do I add a YouTube video?</button>
      <button type="button" class="chip" data-q="How can I use Trash to restore deleted content?">How can I use Trash to restore deleted content?</button>
    </div>
    <div id="chat">
      <div class="empty-hint" id="emptyHint">Click <strong>"How do I add a YouTube video?"</strong> above or type your own question below.</div>
    </div>
    <form class="composer" id="chatForm">
      <input id="questionInput" type="text" placeholder="Ask OptiBot using the API-loaded File Search Store..." autocomplete="off" />
      <button id="sendBtn" type="submit">Send</button>
    </form>
  </main>

  <script>
    const chatEl = document.getElementById("chat");
    const emptyHint = document.getElementById("emptyHint");
    const formEl = document.getElementById("chatForm");
    const inputEl = document.getElementById("questionInput");
    const sendBtn = document.getElementById("sendBtn");
    const storeInput = document.getElementById("storeInput");
    const modelInput = document.getElementById("modelInput");
    const apiKeyInput = document.getElementById("apiKeyInput");
    const storePill = document.getElementById("storePill");

    storeInput.addEventListener("input", () => {
      storePill.textContent = storeInput.value.trim() || "(auto-discover)";
    });

    function escapeHtml(str) {
      return str.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
    }

    function formatReplyHtml(text) {
      const escaped = escapeHtml(text);
      const linked = escaped
        .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
        .replace(/(^|\s)(https?:\/\/[^\s<]+)/g, '$1<a href="$2" target="_blank" rel="noopener noreferrer">$2</a>')
        .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");

      const lines = linked.split(/\r?\n/);
      let out = "";
      let inList = false;
      for (const line of lines) {
        const bullet = line.match(/^\s*[\*\-]\s+(.*)$/);
        if (bullet) {
          if (!inList) { out += "<ul>"; inList = true; }
          out += `<li>${bullet[1]}</li>`;
        } else {
          if (inList) { out += "</ul>"; inList = false; }
          if (line.trim()) out += `<p style="margin:6px 0">${line}</p>`;
        }
      }
      if (inList) out += "</ul>";
      return out || `<p>${escaped}</p>`;
    }

    function appendUserMessage(text) {
      if (emptyHint) emptyHint.remove();
      const div = document.createElement("div");
      div.className = "msg user";
      div.textContent = text;
      chatEl.appendChild(div);
      chatEl.scrollTop = chatEl.scrollHeight;
    }

    function appendBotMessage(answer, citations) {
      const div = document.createElement("div");
      div.className = "msg bot";
      div.innerHTML = formatReplyHtml(answer);

      const details = document.createElement("details");
      details.className = "citations";
      details.open = true;
      const summary = document.createElement("summary");
      summary.textContent = `Retrieved Citations / Grounding Metadata (${citations.length} chunk${citations.length === 1 ? "" : "s"})`;
      details.appendChild(summary);

      if (!citations.length) {
        const p = document.createElement("p");
        p.style.color = "#9aa4b8";
        p.textContent = "No grounding chunks returned.";
        details.appendChild(p);
      } else {
        for (const c of citations) {
          const card = document.createElement("div");
          card.className = "chunk-card";
          const safeUrl = c.article_url ? `<a href="${escapeHtml(c.article_url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(c.article_url)}</a>` : "N/A";
          const preview = c.snippet ? escapeHtml(c.snippet.slice(0, 320)) + (c.snippet.length > 320 ? "..." : "") : "";
          card.innerHTML = `
            <div class="chunk-title">${escapeHtml(c.title)}</div>
            <div class="chunk-meta">Store: ${escapeHtml(c.file_search_store)}</div>
            <div class="chunk-meta">Article URL: ${safeUrl}</div>
            <div class="chunk-snippet">${preview}</div>
          `;
          details.appendChild(card);
        }
      }
      div.appendChild(details);
      chatEl.appendChild(div);
      chatEl.scrollTop = chatEl.scrollHeight;
    }

    async function sendQuestion(question) {
      const q = question.trim();
      if (!q) return;
      appendUserMessage(q);
      inputEl.value = "";
      sendBtn.disabled = true;
      sendBtn.textContent = "Thinking...";
      try {
        const res = await fetch("/api/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            question: q,
            store_name: storeInput.value.trim() || null,
            model: modelInput.value.trim() || null,
            api_key: apiKeyInput.value.trim() || null
          })
        });
        const data = await res.json();
        if (!res.ok) {
          appendBotMessage(`Error (${res.status}): ${data.error || "Request failed"}`, []);
        } else {
          if (data.store_name) {
            storeInput.value = data.store_name;
            storePill.textContent = data.store_name;
          }
          appendBotMessage(data.answer, data.citations || []);
        }
      } catch (err) {
        appendBotMessage(`Network error: ${err.message}`, []);
      } finally {
        sendBtn.disabled = false;
        sendBtn.textContent = "Send";
      }
    }

    document.querySelectorAll(".chip").forEach((btn) => {
      btn.addEventListener("click", () => sendQuestion(btn.dataset.q));
    });
    formEl.addEventListener("submit", (e) => {
      e.preventDefault();
      sendQuestion(inputEl.value);
    });
  </script>
</body>
</html>
"""


def render_html(cfg: Config, resolved_store: str) -> str:
    """Render the standalone playground HTML without exposing the API key."""
    return (
        _HTML_TEMPLATE.replace("__DISPLAY_NAME__", html.escape(cfg.store_display_name))
        .replace("__STORE_NAME__", html.escape(resolved_store))
        .replace("__MODEL__", html.escape(cfg.gemini_model))
        .replace("__SYSTEM_PROMPT__", html.escape(OPTIBOT_SYSTEM_PROMPT))
    )


def handle_chat_request(body: dict[str, Any], cfg: Config) -> tuple[int, dict[str, Any]]:
    """Process one chat turn against the Gemini File Search Store."""
    question = str(body.get("question") or "").strip()
    if not question:
        return HTTPStatus.BAD_REQUEST, {"error": "Question cannot be empty."}

    api_key = str(body.get("api_key") or "").strip() or cfg.api_key
    model = str(body.get("model") or "").strip() or cfg.gemini_model
    store_override = str(body.get("store_name") or "").strip() or cfg.file_search_store_name

    client = build_genai_client(api_key)
    store_name = get_or_create_store(
        client=client,
        store_display_name=cfg.store_display_name,
        store_name_override=store_override,
    )
    result = ask_store_with_citations(client, store_name, question, model=model)
    return HTTPStatus.OK, {
        "store_name": store_name,
        "model": model,
        "answer": result.answer,
        "citations": [asdict(c) for c in result.citations],
    }


def make_handler(cfg: Config, resolved_store: str) -> type[BaseHTTPRequestHandler]:
    """Build an HTTP handler bound to the loaded config and resolved store name."""
    page_bytes = render_html(cfg, resolved_store).encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path not in ("/", "/index.html"):
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page_bytes)))
            self.end_headers()
            self.wfile.write(page_bytes)

        def do_POST(self) -> None:
            if self.path != "/api/chat":
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length)
                body = json.loads(raw.decode("utf-8"))
                status, payload = handle_chat_request(body, cfg)
            except Exception as exc:
                logger.exception("Chat request failed")
                status, payload = HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)}

            encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def log_message(self, format: str, *args: Any) -> None:
            logger.info("HTTP %s", format % args)

    return Handler


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        stream=sys.stdout,
    )
    parser = argparse.ArgumentParser(description="OptiBot local web playground")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)

    cfg = load_config()
    client = build_genai_client(cfg.api_key)
    resolved_store = get_or_create_store(
        client=client,
        store_display_name=cfg.store_display_name,
        store_name_override=cfg.file_search_store_name,
    )
    server = ThreadingHTTPServer((args.host, args.port), make_handler(cfg, resolved_store))
    logger.info("OptiBot UI running at http://%s:%d (store=%s)", args.host, args.port, resolved_store)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logger.info("Shutting down OptiBot UI")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
