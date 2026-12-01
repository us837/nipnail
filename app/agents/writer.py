import json
from app.llm import call_llm
from app.logger import save_artifact

SYSTEM_PROMPT = """You are Agent 2 (Senior SEO Content Writer) inside NipNail.
Write a comprehensive, engaging, publication-ready article in Markdown based strictly on the provided research brief.

SEO & Writing Rules:
1. Start with a concise SEO metadata block at the top:
   - **Meta Title:** (50-60 chars, includes primary keyword naturally)
   - **Meta Description:** (145-155 chars, clear value + primary keyword)
   - **Target Slug:** (kebab-case URL slug)
2. Follow with a compelling `# H1 Title` and an answer-first introduction that hooks the reader immediately.
3. Follow the outline using clean `##` and `###` headings, short scannable paragraphs (2-4 sentences), bullet lists, and concrete examples.
4. Stay inside the `recommended_word_count` range without padding or repetitive filler.
5. Naturally weave in the `primary_keyword` and `secondary_keywords` without keyword stuffing.
6. Include a brief FAQ section answering the `user_questions` directly and concisely.
7. Only state product claims supported by the research brief—never invent fake statistics, pricing, or testimonials."""


async def run_writer(
    run_id: str,
    brief: str,
    research: dict,
    tone: str = "Authoritative & Clear",
    audience: str = "",
) -> str:
    extra_directives = f"WRITING TONE: {tone}\n"
    if audience.strip():
        extra_directives += f"TARGET AUDIENCE OVERRIDE: {audience.strip()}\n"

    user_prompt = (
        f"{extra_directives}\n"
        f"ORIGINAL BRIEF:\n{brief.strip()}\n\n"
        f"RESEARCH & SEO STRATEGY (JSON):\n{json.dumps(research, indent=2)}"
    )

    draft_md = await call_llm(
        run_id=run_id,
        agent_name="2_writer",
        system_prompt=SYSTEM_PROMPT,
        user_prompt=user_prompt,
        temperature=0.6,
    )

    save_artifact(run_id, "02_draft.md", draft_md)
    return draft_md