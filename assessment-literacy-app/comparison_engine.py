"""
Comparison view: side-by-side calibration display and moderation prompt generation.
"""
import json
from typing import Any

from utils import get_openai_client, OPENAI_MODEL


def generate_moderation_prompts(
    rubric_data: dict,
    sample_texts: list[str],
    scoring_results: list[dict] | None = None,
) -> list[str]:
    """
    Generate 5–8 moderation prompts for calibration discussion.
    Prompts reference rubric descriptors and evidence (when present).
    """
    client = get_openai_client()
    criteria = rubric_data.get("criteria") or []
    criteria_names = [c.get("name") or c.get("id") for c in criteria]
    
    evidence_context = ""
    if scoring_results and len(scoring_results) >= 2:
        evidence_context = f"""
Scoring results for comparison:
{json.dumps(scoring_results[:2], indent=2)}
"""
    
    prompt = f"""
Generate 5–8 moderation prompts for rubric calibration discussion. These prompts should help teachers:
- Compare rubric descriptors to evidence
- Discuss borderline decisions
- Identify what distinguishes adjacent levels
- Plan instruction to move students up levels

RUBRIC CRITERIA: {', '.join(criteria_names)}

SAMPLES TO COMPARE: {len(sample_texts)} writing samples
{evidence_context}

Output a JSON array of prompt strings. Each prompt should:
- Reference specific rubric criteria or descriptors when relevant
- Reference evidence from the samples if scoring results are provided
- Be practical for marking meetings or workshops
- Help teachers calibrate their scoring

Example format: ["Which rubric phrase best explains why Organization differs between Sample A and B?", "What evidence would justify upgrading Sample A to the next level?", ...]

Output only the JSON array, no markdown.
"""
    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[{"role": "user", "content": prompt}],
        max_completion_tokens=1024,
        temperature=0.5,
    )
    text = (response.choices[0].message.content or "").strip()
    # Parse JSON array
    try:
        if text.startswith("```"):
            import re
            m = re.search(r"```(?:json)?\s*(\[.*?\])\s*```", text, re.DOTALL)
            if m:
                text = m.group(1)
        prompts = json.loads(text)
        if isinstance(prompts, list):
            return prompts[:8]  # Cap at 8
    except json.JSONDecodeError:
        pass
    # Fallback
    return [
        "Which rubric phrase best explains the difference between these samples?",
        "What evidence would justify upgrading Sample A to the next level?",
        "What would you teach to move Sample A to Sample B's level?",
        "Which criterion shows the clearest distinction between levels?",
        "How do the rubric descriptors align with the evidence you see?",
    ]
