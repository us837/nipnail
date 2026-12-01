import io
import json
import os
import re
import uuid
from pathlib import Path
from typing import AsyncGenerator, List
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pypdf import PdfReader
from docx import Document

from app.agents.researcher import run_researcher
from app.agents.writer import run_writer
from app.agents.editor import run_editor
from app.logger import read_usage_and_recent_logs

load_dotenv()

app = FastAPI(title="NipNail — Multi-Agent SEO Article Studio")

STATIC_DIR = Path("static")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

ALLOWED_EXTENSIONS = {".txt", ".md", ".csv", ".json", ".pdf", ".docx"}
MAX_FILE_BYTES = 5 * 1024 * 1024  # 5 MB per file


def _parse_uploaded_file(filename: str, raw_bytes: bytes) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    if ext in {".txt", ".md", ".csv", ".json"}:
        return raw_bytes.decode("utf-8", errors="replace")

    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(raw_bytes))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n".join(pages)

    if ext == ".docx":
        doc = Document(io.BytesIO(raw_bytes))
        return "\n".join(p.text for p in doc.paragraphs if p.text.strip())

    return ""


def _markdown_to_plain_text(md: str) -> str:
    text = re.sub(r"^#{1,6}\s+", "", md, flags=re.MULTILINE)
    text = re.sub(r"\*\*(.*?)\*\*", r"\1", text)
    text = re.sub(r"\*(.*?)\*", r"\1", text)
    text = re.sub(r"`(.*?)`", r"\1", text)
    return text.strip()


def _sse_event(payload: dict) -> str:
    return f"data: {json.dumps(payload)}\n\n"


@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/favicon.ico")
async def favicon():
    return Response(status_code=204)


async def _extract_inputs(
    brief: str, audience: str, files: List[UploadFile]
) -> tuple[str, str]:
    attachment_chunks: list[str] = []

    for upload in files:
        if not upload.filename:
            continue
        raw = await upload.read()
        if len(raw) > MAX_FILE_BYTES:
            raise HTTPException(
                status_code=400,
                detail=f"File '{upload.filename}' exceeds 5 MB limit.",
            )
        extracted = _parse_uploaded_file(upload.filename, raw)
        if extracted.strip():
            attachment_chunks.append(
                f"--- FILE: {upload.filename} ---\n{extracted.strip()}"
            )

    combined_attachments = "\n\n".join(attachment_chunks)

    if not brief.strip() and not combined_attachments.strip():
        raise HTTPException(
            status_code=400,
            detail="Please enter a product/service brief or upload at least one file.",
        )

    effective_brief = (
        brief.strip()
        if brief.strip()
        else "Create an SEO-optimized article based on the attached product/service documents."
    )
    if audience.strip():
        effective_brief += f"\n\nTarget Audience: {audience.strip()}"

    return effective_brief, combined_attachments


@app.post("/api/generate-stream")
async def generate_article_stream(
    brief: str = Form(""),
    tone: str = Form("Authoritative & Clear"),
    audience: str = Form(""),
    files: List[UploadFile] = File(default=[]),
):
    effective_brief, combined_attachments = await _extract_inputs(brief, audience, files)
    run_id = uuid.uuid4().hex[:10]

    async def event_stream() -> AsyncGenerator[str, None]:
        try:
            yield _sse_event(
                {
                    "type": "stage",
                    "step": 1,
                    "status": "active",
                    "label": "Agent 1 — Researching keywords, search intent & outline...",
                }
            )
            research = await run_researcher(run_id, effective_brief, combined_attachments)

            yield _sse_event(
                {
                    "type": "stage",
                    "step": 2,
                    "status": "active",
                    "label": "Agent 2 — Drafting SEO-structured article...",
                }
            )
            draft_md = await run_writer(
                run_id, effective_brief, research, tone=tone, audience=audience
            )

            yield _sse_event(
                {
                    "type": "stage",
                    "step": 3,
                    "status": "active",
                    "label": "Agent 3 — Auditing accuracy, clarity & final SEO polish...",
                }
            )
            final_md = await run_editor(run_id, effective_brief, research, draft_md)
            final_txt = _markdown_to_plain_text(final_md)
            word_count = len(final_txt.split())

            yield _sse_event(
                {
                    "type": "complete",
                    "run_id": run_id,
                    "word_count": word_count,
                    "markdown": final_md,
                    "plain_text": final_txt,
                }
            )
        except Exception as exc:
            yield _sse_event({"type": "error", "message": str(exc)})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/generate")
async def generate_article(
    brief: str = Form(""),
    tone: str = Form("Authoritative & Clear"),
    audience: str = Form(""),
    files: List[UploadFile] = File(default=[]),
):
    effective_brief, combined_attachments = await _extract_inputs(brief, audience, files)
    run_id = uuid.uuid4().hex[:10]

    try:
        research = await run_researcher(run_id, effective_brief, combined_attachments)
        draft_md = await run_writer(
            run_id, effective_brief, research, tone=tone, audience=audience
        )
        final_md = await run_editor(run_id, effective_brief, research, draft_md)
        final_txt = _markdown_to_plain_text(final_md)
        word_count = len(final_txt.split())

        return JSONResponse(
            {
                "run_id": run_id,
                "word_count": word_count,
                "markdown": final_md,
                "plain_text": final_txt,
            }
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/logs")
async def get_logs(x_admin_token: str | None = Header(default=None)):
    expected = os.getenv("ADMIN_TOKEN", "").strip()
    if expected and expected != "changeme" and x_admin_token != expected:
        raise HTTPException(status_code=401, detail="Invalid admin token.")
    return JSONResponse(read_usage_and_recent_logs(limit=40))