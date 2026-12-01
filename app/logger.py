import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

LOGS_DIR = Path("logs")
RUNS_DIR = Path("runs")
RUNS_LOG_FILE = LOGS_DIR / "runs.jsonl"
USAGE_SUMMARY_FILE = LOGS_DIR / "usage_summary.json"


def ensure_dirs() -> None:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    RUNS_DIR.mkdir(parents=True, exist_ok=True)


def init_run_dir(run_id: str) -> Path:
    ensure_dirs()
    run_path = RUNS_DIR / run_id
    run_path.mkdir(parents=True, exist_ok=True)
    return run_path


def save_artifact(run_id: str, filename: str, content: str) -> Path:
    run_path = init_run_dir(run_id)
    file_path = run_path / filename
    file_path.write_text(content, encoding="utf-8")
    return file_path


def log_agent_step(
    run_id: str,
    agent_name: str,
    provider: str,
    model: str,
    duration_ms: int,
    prompt_tokens: int,
    completion_tokens: int,
    status: str = "success",
    error: str | None = None,
) -> None:
    ensure_dirs()
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "run_id": run_id,
        "agent": agent_name,
        "provider": provider,
        "model": model,
        "duration_ms": duration_ms,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": prompt_tokens + completion_tokens,
        "status": status,
        "error": error,
    }
    with RUNS_LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")

    _update_summary(entry)


def _update_summary(entry: dict[str, Any]) -> None:
    if USAGE_SUMMARY_FILE.exists():
        summary = json.loads(USAGE_SUMMARY_FILE.read_text(encoding="utf-8"))
    else:
        summary = {
            "total_agent_calls": 0,
            "successful_calls": 0,
            "failed_calls": 0,
            "total_prompt_tokens": 0,
            "total_completion_tokens": 0,
            "total_tokens": 0,
            "total_duration_ms": 0,
            "by_provider": {},
            "by_agent": {},
        }

    summary.setdefault("by_provider", {})
    summary.setdefault("by_agent", {})

    summary["total_agent_calls"] += 1
    if entry["status"] == "success":
        summary["successful_calls"] += 1
    else:
        summary["failed_calls"] += 1

    summary["total_prompt_tokens"] += entry["prompt_tokens"]
    summary["total_completion_tokens"] += entry["completion_tokens"]
    summary["total_tokens"] += entry["total_tokens"]
    summary["total_duration_ms"] += entry["duration_ms"]

    prov = entry["provider"]
    if prov not in summary["by_provider"]:
        summary["by_provider"][prov] = {"calls": 0, "failures": 0, "tokens": 0}
    summary["by_provider"][prov]["calls"] += 1
    if entry["status"] != "success":
        summary["by_provider"][prov]["failures"] += 1
    summary["by_provider"][prov]["tokens"] += entry["total_tokens"]

    agent = entry["agent"]
    if agent not in summary["by_agent"]:
        summary["by_agent"][agent] = {"calls": 0, "tokens": 0, "duration_ms": 0}
    summary["by_agent"][agent]["calls"] += 1
    summary["by_agent"][agent]["tokens"] += entry["total_tokens"]
    summary["by_agent"][agent]["duration_ms"] += entry["duration_ms"]

    USAGE_SUMMARY_FILE.write_text(json.dumps(summary, indent=2), encoding="utf-8")


def read_usage_and_recent_logs(limit: int = 30) -> dict[str, Any]:
    ensure_dirs()
    summary = (
        json.loads(USAGE_SUMMARY_FILE.read_text(encoding="utf-8"))
        if USAGE_SUMMARY_FILE.exists()
        else {"total_agent_calls": 0, "total_tokens": 0, "by_provider": {}, "by_agent": {}}
    )
    recent: list[dict[str, Any]] = []
    if RUNS_LOG_FILE.exists():
        lines = RUNS_LOG_FILE.read_text(encoding="utf-8").strip().splitlines()
        for line in lines[-limit:]:
            if line.strip():
                recent.append(json.loads(line))
    recent.reverse()
    return {"summary": summary, "recent_steps": recent}