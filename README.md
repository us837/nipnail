# NipNail

**NipNail** is a free, multi-agent SEO article generation studio built with Python and FastAPI. Users can enter a product or service brief, optionally attach reference files (`.txt`, `.md`, `.pdf`, `.docx`, `.csv`, `.json`), watch a live workflow pipeline execute across specialized agents, and export the final SEO article in Markdown (`.md`) or plain text (`.txt`).

---

## How It Works

NipNail uses a streamlined **3-agent pipeline** (with a 4-card live visual workflow on the frontend) to keep latency low and avoid unnecessary free-tier rate limits:

1. **Agent 1 — Keyword & Research Strategist (`app/agents/researcher.py`):** Evaluates the product/service brief and uploaded documents, determines search intent, selects primary/secondary keywords and user questions, estimates a target word-count range aligned with search depth and helpful-content best practices, and builds a structured outline with verified facts (`runs/<run_id>/01_research.json`).
2. **Agent 2 — SEO Article Writer (`app/agents/writer.py`):** Drafts a structured Markdown article—including meta title, meta description, target slug, headings, scannable sections, and FAQs—tailored to the chosen tone and optional target audience while staying grounded in the research brief (`runs/<run_id>/02_draft.md`).
3. **Agent 3 — Quality, Fact & SEO Editor (`app/agents/editor.py`):** Audits the draft against verified facts, removes filler or unsupported claims, sharpens readability, and outputs the final article (`runs/<run_id>/03_final.md`).

---

## Key Features

* **Shareable Web UI (`static/index.html`):** Includes a live multi-stage workflow tracker, elapsed timer, drag-and-drop file chips, tone & target audience options, **Preview vs. Markdown** toggle, word/reading-time badges, clipboard copy, and `.md` / `.txt` downloads.
* **Reference File Ingestion (`app/main.py`):** Extracts text from `.txt`, `.md`, `.csv`, `.json`, `.pdf` (`pypdf`), and `.docx` (`python-docx`) files up to 5 MB each.
* **Multi-Provider Fallback Chain (`app/llm.py`):** Supports native Gemini REST (`generateContent`) as well as OpenAI-compatible endpoints (Groq, OpenRouter, Mistral, and local servers like LM Studio or Ollama), automatically failing over on rate limits or provider errors without retrying non-retryable `401`/`402`/`403`/`404` responses.
* **Run Artifacts, Logs & Usage Tracking (`app/logger.py`):** Saves per-run artifacts in `runs/<run_id>/`, appends step-level telemetry to `logs/runs.jsonl`, aggregates totals by agent and provider in `logs/usage_summary.json`, and exposes a `/api/logs` endpoint (with optional `ADMIN_TOKEN` protection).

---

## Project Structure

```text
nipnail/
├── .env.example
├── requirements.txt
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI app, file parsers, SSE & JSON generation routes, /api/logs
│   ├── llm.py               # Multi-provider client with retries and automatic fallback
│   ├── logger.py            # JSONL logs, usage summary aggregator & run artifact writer
│   └── agents/
│       ├── __init__.py
│       ├── researcher.py    # Agent 1: Keywords, intent, word target & outline
│       ├── writer.py        # Agent 2: SEO Markdown article writer
│       └── editor.py        # Agent 3: Accuracy, quality & SEO editor
├── static/
│   └── index.html           # Frontend workflow UI & usage modal
├── logs/                    # Generated logs & usage summary
└── runs/                    # Generated per-run intermediate & final outputs


Setup & Installation

### 1. Create a Virtual Environment and Install Dependencies
Bash
cd nipnail
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
2. Configure Environment Variables
Copy .env.example to .env and add your API keys and model names:


Bash
cp .env.example .env
Example .env configuration:

Code snippet
# Primary Provider (Gemini)
LLM_PROVIDER=gemini
LLM_API_KEY=your_gemini_api_key
LLM_MODEL=gemini-3.5-flash-lite

# Fallback 1: Groq
GROQ_API_URL=[https://api.groq.com/openai/v1/chat/completions](https://api.groq.com/openai/v1/chat/completions)
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-120b

# Fallback 2: OpenRouter
OPENROUTER_API_URL=[https://openrouter.ai/api/v1/chat/completions](https://openrouter.ai/api/v1/chat/completions)
OPENROUTER_API_KEY=your_openrouter_api_key
OPENROUTER_MODEL=openrouter/free

# Optional Fallback 3: Mistral
# MISTRAL_API_URL=[https://api.mistral.ai/v1/chat/completions](https://api.mistral.ai/v1/chat/completions)
# MISTRAL_API_KEY=your_mistral_api_key
# MISTRAL_MODEL=mistral-small-latest

# Optional: protect /api/logs when ADMIN_TOKEN is set to something other than "changeme"
ADMIN_TOKEN=changeme
3. Run the Application
Bash
uvicorn app.main:app --reload --port 8000
Open http://127.0.0.1:8000 in your browser.

Sharing & Monitoring
Share Locally / Temporarily: Expose port 8000 using a free tunnel such as cloudflared tunnel --url http://localhost:8000 or deploy on a free web hosting tier with environment variables configured.

Inspect Usage & Logs: Click Usage & Logs in the top-right corner of the UI or query GET /api/logs (pass x-admin-token if you configured a custom ADMIN_TOKEN).