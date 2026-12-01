import json
import re
from app.llm import call_llm
from app.logger import save_artifact

SYSTEM_PROMPT = """You are Agent 1 (SEO Strategist & Product Researcher) inside NipNail.
Analyze the user's product/service brief and any attached reference text.

Your tasks:
1. Understand the product/service value proposition, target audience, and pain points.
2. Determine primary search intent (informational, commercial investigation, transactional, or comparison).
3. Select 1 primary keyword, 5-8 secondary/semantic keywords, and 3-5 real user questions (People Also Ask style).
4. Determine the optimal article word-count range based on search intent and topic depth (following modern Google helpful-content guidelines: no fluff, match depth to intent—e.g., 800-1200 words for focused topics, 1400-2000 words for comprehensive guides).
5. Create a structured section-by-section outline with key facts/points from the provided materials so the writer never fabricates claims.

Return ONLY valid JSON with this exact schema:
{
  "product_summary": "string",
  "target_audience": "string",
  "search_intent": "string",
  "primary_keyword": "string",
  "secondary_keywords": ["string"],
  "user_questions": ["string"],
  "recommended_word_count": {
    "min": 1200,
    "max": 1600,
    "rationale": "string"
  },
  "verified_facts": ["string"],
  "outline": [
    {
      "heading": "string",
      "goal": "string",
      "key_points": ["string"]
    }
  ]
}"""


def _extract_json(raw: str) -> dict:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.IGNORECASE)
    return json.loads(cleaned)


async def run_researcher(run_id: str, brief: str, attachment_text: str) -> dict:
    user_prompt = f"PRODUCT / SERVICE BRIEF:\n{brief.strip()}\n"
    if attachment_text.strip():
        user_prompt += f"\nUPLOADED REFERENCE MATERIAL:\n{attachment_text[:18000]}\n"

    raw = await call_llm(
        run_id=run_id,
        agent_name="1_researcher",
        system_prompt=SYSTEM_PROMPT,
        user_prompt=user_prompt,
        temperature=0.3,
    )

    try:
        parsed = _extract_json(raw)
    except Exception:
        # Fallback wrapper if model added extra prose
        start = raw.find("{")
        end = raw.rfind("}")
        parsed = json.loads(raw[start : end + 1])

    save_artifact(run_id, "01_research.json", json.dumps(parsed, indent=2))
    return parsed