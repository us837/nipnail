import asyncio
import os
import time
from dataclasses import dataclass
from typing import Any
import httpx
from dotenv import load_dotenv
from app.logger import log_agent_step

load_dotenv()


@dataclass
class ProviderTarget:
    name: str
    kind: str  # "gemini" or "openai_compat"
    endpoint: str
    api_key: str
    model: str
    extra_headers: dict[str, str]


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _normalize_gemini_model(model: str) -> str:
    cleaned = model.strip()
    if cleaned.startswith("models/"):
        cleaned = cleaned[len("models/") :]
    return cleaned


def _resolve_chat_completions_url(raw_url: str, default_base: str) -> str:
    cleaned = (raw_url or default_base).strip().rstrip("/")
    if cleaned.endswith("/chat/completions"):
        return cleaned
    return f"{cleaned}/chat/completions"


def _resolve_gemini_generate_url(raw_url: str, model: str) -> str:
    model_name = _normalize_gemini_model(model)
    cleaned = (raw_url or "https://generativelanguage.googleapis.com/v1beta").strip().rstrip("/")

    # If user put an OpenAI-compat URL in LLM_API_URL, convert base to v1beta
    if "/v1beta/openai" in cleaned:
        cleaned = cleaned.split("/v1beta/openai", 1)[0] + "/v1beta"
    elif cleaned.endswith("/chat/completions"):
        cleaned = cleaned.rsplit("/chat/completions", 1)[0]

    if ":generateContent" in cleaned:
        return cleaned
    return f"{cleaned}/models/{model_name}:generateContent"


def _build_fallback_chain() -> list[ProviderTarget]:
    chain: list[ProviderTarget] = []

    # 1. Primary Provider (Gemini by default)
    primary_key = os.getenv("LLM_API_KEY", "").strip()
    primary_model = os.getenv("LLM_MODEL", "gemini-3.5-flash-lite").strip()
    primary_provider = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
    primary_url = (
        os.getenv("LLM_API_URL")
        or os.getenv("LLM_BASE_URL")
        or "https://generativelanguage.googleapis.com/v1beta"
    ).strip()

    if primary_key:
        is_gemini = primary_provider == "gemini" or (
            primary_provider == "" and "generativelanguage.googleapis.com" in primary_url
        )
        chain.append(
            ProviderTarget(
                name=primary_provider or "gemini",
                kind="gemini" if is_gemini else "openai_compat",
                endpoint=(
                    _resolve_gemini_generate_url(primary_url, primary_model)
                    if is_gemini
                    else _resolve_chat_completions_url(
                        primary_url, "https://generativelanguage.googleapis.com/v1beta/openai"
                    )
                ),
                api_key=primary_key,
                model=primary_model,
                extra_headers={},
            )
        )

    # 2. Groq
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if groq_key:
        groq_raw_url = os.getenv("GROQ_API_URL") or os.getenv("GROQ_BASE_URL") or ""
        chain.append(
            ProviderTarget(
                name="groq",
                kind="openai_compat",
                endpoint=_resolve_chat_completions_url(
                    groq_raw_url, "https://api.groq.com/openai/v1"
                ),
                api_key=groq_key,
                model=os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip(),
                extra_headers={},
            )
        )

    # 3. OpenRouter
    openrouter_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if openrouter_key:
        or_raw_url = (
            os.getenv("OPENROUTER_API_URL") or os.getenv("OPENROUTER_BASE_URL") or ""
        )
        chain.append(
            ProviderTarget(
                name="openrouter",
                kind="openai_compat",
                endpoint=_resolve_chat_completions_url(
                    or_raw_url, "https://openrouter.ai/api/v1"
                ),
                api_key=openrouter_key,
                model=os.getenv("OPENROUTER_MODEL", "openrouter/free").strip(),
                extra_headers={
                    "HTTP-Referer": "https://nipnail.local",
                    "X-Title": "NipNail SEO Studio",
                },
            )
        )

    # 4. Mistral
    mistral_key = os.getenv("MISTRAL_API_KEY", "").strip()
    if mistral_key:
        mistral_raw_url = (
            os.getenv("MISTRAL_API_URL") or os.getenv("MISTRAL_BASE_URL") or ""
        )
        chain.append(
            ProviderTarget(
                name="mistral",
                kind="openai_compat",
                endpoint=_resolve_chat_completions_url(
                    mistral_raw_url, "https://api.mistral.ai/v1"
                ),
                api_key=mistral_key,
                model=os.getenv("MISTRAL_MODEL", "mistral-small-latest").strip(),
                extra_headers={},
            )
        )

    # 5. Optional Local Server (LM Studio / Ollama)
    local_raw_url = (
        os.getenv("LOCAL_API_URL") or os.getenv("LOCAL_BASE_URL") or ""
    ).strip()
    if local_raw_url:
        chain.append(
            ProviderTarget(
                name="local",
                kind="openai_compat",
                endpoint=_resolve_chat_completions_url(
                    local_raw_url, "http://localhost:1234/v1"
                ),
                api_key=os.getenv("LOCAL_API_KEY", "local-key").strip(),
                model=os.getenv("LOCAL_MODEL", "local-model").strip(),
                extra_headers={},
            )
        )

    return chain


async def _post_gemini_native(
    target: ProviderTarget,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
) -> tuple[str, int, int]:
    params = {"key": target.api_key}
    headers = {"Content-Type": "application/json"}
    payload: dict[str, Any] = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {"temperature": temperature},
    }

    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(
            target.endpoint, params=params, headers=headers, json=payload
        )

    response.raise_for_status()
    data = response.json()

    candidates = data.get("candidates") or []
    if not candidates:
        raise RuntimeError(f"Gemini returned no candidates: {data}")

    parts = ((candidates[0].get("content") or {}).get("parts")) or []
    content = "".join(
        part.get("text", "") for part in parts if isinstance(part, dict)
    ).strip()
    if not content:
        raise RuntimeError(f"Gemini returned empty text: {data}")

    usage = data.get("usageMetadata") or {}
    prompt_tokens = usage.get("promptTokenCount") or _estimate_tokens(
        system_prompt + user_prompt
    )
    completion_tokens = usage.get("candidatesTokenCount") or _estimate_tokens(content)
    return content, int(prompt_tokens), int(completion_tokens)


async def _post_openai_compat(
    target: ProviderTarget,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
) -> tuple[str, int, int]:
    headers = {
        "Authorization": f"Bearer {target.api_key}",
        "Content-Type": "application/json",
        **target.extra_headers,
    }
    payload: dict[str, Any] = {
        "model": target.model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    # Some reasoning/OpenAI-style models on OpenRouter/Groq reject custom temperature
    if "gpt-oss" not in target.model.lower():
        payload["temperature"] = temperature

    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(target.endpoint, headers=headers, json=payload)

    response.raise_for_status()
    data = response.json()

    message = ((data.get("choices") or [{}])[0]).get("message") or {}
    content = (message.get("content") or "").strip()
    if not content:
        raise RuntimeError(f"{target.name} returned empty content")

    usage = data.get("usage") or {}
    prompt_tokens = usage.get("prompt_tokens") or _estimate_tokens(
        system_prompt + user_prompt
    )
    completion_tokens = usage.get("completion_tokens") or _estimate_tokens(content)
    return content, int(prompt_tokens), int(completion_tokens)


async def call_llm(
    run_id: str,
    agent_name: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.5,
) -> str:
    chain = _build_fallback_chain()
    if not chain:
        raise RuntimeError("No LLM API keys configured in .env.")

    errors: list[str] = []

    for idx, target in enumerate(chain):
        for attempt in range(2):
            start = time.perf_counter()
            try:
                if target.kind == "gemini":
                    content, prompt_tokens, completion_tokens = await _post_gemini_native(
                        target, system_prompt, user_prompt, temperature
                    )
                else:
                    content, prompt_tokens, completion_tokens = await _post_openai_compat(
                        target, system_prompt, user_prompt, temperature
                    )

                duration_ms = int((time.perf_counter() - start) * 1000)
                log_agent_step(
                    run_id=run_id,
                    agent_name=agent_name,
                    provider=target.name,
                    model=target.model,
                    duration_ms=duration_ms,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    status="success",
                )
                return content

            except Exception as exc:
                duration_ms = int((time.perf_counter() - start) * 1000)
                err_str = str(exc)
                err_msg = f"{target.name} ({target.model}): {err_str}"

                is_rate_limit = "429" in err_str
                is_non_retryable = any(
                    code in err_str for code in ("401", "402", "403", "404")
                )

                if is_rate_limit and attempt == 0 and not is_non_retryable:
                    await asyncio.sleep(1.5)
                    continue

                errors.append(err_msg)
                is_last_provider = idx == len(chain) - 1
                log_agent_step(
                    run_id=run_id,
                    agent_name=agent_name,
                    provider=target.name,
                    model=target.model,
                    duration_ms=duration_ms,
                    prompt_tokens=_estimate_tokens(system_prompt + user_prompt),
                    completion_tokens=0,
                    status="error" if is_last_provider else "fallback_skipped",
                    error=err_str,
                )
                break

    raise RuntimeError(f"[{agent_name}] all providers failed -> " + " | ".join(errors))