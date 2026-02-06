"""
Scoring engine: overall level, per-criterion level, evidence quotes, rationale, flagged issues.
All AI calls use GPT-5.2.
"""
import json
import re
from typing import Any

from utils import get_openai_client, OPENAI_MODEL


def _parse_json_from_response(content: str) -> dict:
    content = (content or "").strip()
    m = re.search(r"```(?:json)?\s*([\s\S]*?)```", content)
    if m:
        content = m.group(1).strip()
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        return {}


def score_writing(
    writing_text: str,
    rubric_data: dict,
    task_prompt: str,
    target_level_id: str | None = None,
) -> dict:
    """
    Score writing against rubric. Returns:
    - overall_level
    - per_criterion: [{ criterion_id, level, evidence_quotes, rationale }]
    - flagged_issues
    - target_level_alignment: note if scoring differs from target level
    
    If target_level_id is provided, scoring will be calibrated to align with that level.
    """
    client = get_openai_client()
    levels = rubric_data.get("performance_levels") or []
    criteria = rubric_data.get("criteria") or []
    level_ids = [lev.get("id") or lev.get("name") for lev in levels]
    criteria_with_descriptors = []
    for c in criteria:
        cid = c.get("id") or c.get("name")
        descriptors = c.get("descriptors") or c.get("level_descriptors") or {}
        if isinstance(descriptors, list):
            descriptors = {str(i): d for i, d in enumerate(descriptors)}
        criteria_with_descriptors.append({"id": cid, "name": c.get("name", cid), "descriptors": descriptors})

    # Add target level context if provided
    target_note = ""
    if target_level_id and target_level_id in level_ids:
        target_level_name = next((lev.get("name") or lev.get("id") for lev in levels if (lev.get("id") == target_level_id or lev.get("name") == target_level_id)), target_level_id)
        target_note = f"""
IMPORTANT: This writing was generated to match the TARGET LEVEL: {target_level_id} ({target_level_name}).
Score it at this target level unless the writing clearly does not meet the descriptors for that level.
If scoring differs from the target level, explain why in flagged_issues.
"""

    prompt = f"""
Score the following student writing using the rubric. Output JSON only.

RUBRIC:
- Performance levels (in order): {json.dumps(level_ids)}
- Criteria and descriptors: {json.dumps(criteria_with_descriptors, indent=2)}

TASK PROMPT: {task_prompt}
{target_note}
STUDENT WRITING:
{writing_text}

Return a JSON object with:
- overall_level: the level id for overall performance (should align with target level if provided)
- per_criterion: list of {{ "criterion_id", "level", "evidence_quotes": [direct quotes from writing], "rationale": "why this level" }}
- flagged_issues: list of any problems or edge cases (include note if scoring differs from target level)

Output only the JSON object, no markdown.
"""
    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[{"role": "user", "content": prompt}],
        max_completion_tokens=2048,
        temperature=0.2,
    )
    text = response.choices[0].message.content or "{}"
    out = _parse_json_from_response(text)
    out.setdefault("overall_level", level_ids[0] if level_ids else "")
    out.setdefault("per_criterion", [])
    out.setdefault("flagged_issues", [])
    return out
