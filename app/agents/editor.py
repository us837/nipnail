import json
from app.llm import call_llm
from app.logger import save_artifact

SYSTEM_PROMPT = """You are Agent 3 (Chief Quality & SEO Editor) inside NipNail.
Review the draft article against the original brief and verified research facts, then output the improved final article.

Audit & Rectification Checklist:
1. Accuracy: Remove or soften any claim, stat, or feature not grounded in the brief or verified_facts.
2. Clarity & Flow: Eliminate robotic transitions, repetitive sentences, and AI clichés (e.g., "In today's fast-paced digital landscape", "delve into", "game-changer").
3. SEO & Readability: Ensure the Meta Title, Meta Description, Slug, H1, H2/H3 hierarchy, natural keyword usage, and FAQ section are clean and well-structured.
4. Formatting: Output clean, ready-to-publish Markdown ONLY. Do not include commentary before or after the article."""


async def run_editor(
    run_id: str, brief: str, research: dict, draft_md: str
) -> str:
    user_prompt = (
        f"ORIGINAL BRIEF:\n{brief.strip()}\n\n"
        f"VERIFIED RESEARCH FACTS:\n{json.dumps(research.get('verified_facts', []), indent=2)}\n\n"
        f"PRIMARY KEYWORD: {research.get('primary_keyword', '')}\n"
        f"TARGET WORD RANGE: {research.get('recommended_word_count', {})}\n\n"
        f"DRAFT ARTICLE TO RECTIFY:\n{draft_md}"
    )

    final_md = await call_llm(
        run_id=run_id,
        agent_name="3_editor",
        system_prompt=SYSTEM_PROMPT,
        user_prompt=user_prompt,
        temperature=0.3,
    )

    save_artifact(run_id, "03_final.md", final_md)
    return final_md