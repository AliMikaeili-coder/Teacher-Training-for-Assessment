"""
Coach structured tools: Explain Score Decision, One Level Up Plan, Mini-Lesson Builder,
Feedback Sentence Starters, Calibration Discussion Prompts.
"""
import json
from typing import Any

from utils import get_openai_client, OPENAI_MODEL


def explain_score_decision(
    rubric_data: dict,
    scoring_result: dict,
    criterion_id: str | None = None,
) -> dict:
    """
    Explain score decision: rubric phrase → evidence → reasoning → borderline notes.
    """
    client = get_openai_client()
    criteria = rubric_data.get("criteria") or []
    if criterion_id:
        criterion = next((c for c in criteria if (c.get("id") == criterion_id or c.get("name") == criterion_id)), None)
    else:
        criterion = None
    
    per_crit = scoring_result.get("per_criterion") or []
    if criterion_id:
        pc = next((p for p in per_crit if p.get("criterion_id") == criterion_id), None)
    else:
        pc = per_crit[0] if per_crit else None
    
    prompt = f"""
Explain the score decision for this criterion using this structure:
1. Rubric phrase: the specific descriptor phrase that matches
2. Evidence: direct quotes from the writing that support this level
3. Reasoning: why this evidence aligns with the rubric phrase
4. Borderline notes: what would push this to the next level up or down

RUBRIC CRITERION: {criterion.get('name') if criterion else 'Overall'}
DESCRIPTORS: {json.dumps(criterion.get('descriptors', {}) if criterion else {}, indent=2)}

SCORING RESULT:
{json.dumps(pc if pc else scoring_result, indent=2)}

Output JSON:
{{
  "rubric_phrase": "...",
  "evidence": ["quote1", "quote2"],
  "reasoning": "...",
  "borderline_notes": "..."
}}
"""
    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[{"role": "user", "content": prompt}],
        max_completion_tokens=1024,
        temperature=0.3,
    )
    text = (response.choices[0].message.content or "").strip()
    try:
        if "```" in text:
            import re
            m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
            if m:
                text = m.group(1)
        return json.loads(text)
    except json.JSONDecodeError:
        return {
            "rubric_phrase": "See rubric descriptor",
            "evidence": [],
            "reasoning": text[:500],
            "borderline_notes": "",
        }


def one_level_up_plan(
    rubric_data: dict,
    scoring_result: dict,
    criterion_id: str,
) -> dict:
    """
    For chosen criterion: 2–3 revision moves + examples.
    """
    client = get_openai_client()
    criteria = rubric_data.get("criteria") or []
    criterion = next((c for c in criteria if (c.get("id") == criterion_id or c.get("name") == criterion_id)), None)
    if not criterion:
        return {"moves": [], "examples": []}
    
    levels = rubric_data.get("performance_levels") or []
    per_crit = scoring_result.get("per_criterion") or []
    pc = next((p for p in per_crit if p.get("criterion_id") == criterion_id), None)
    current_level = pc.get("level") if pc else None
    
    # Find next level up
    next_level = None
    for i, lev in enumerate(levels):
        if (lev.get("id") == current_level or lev.get("name") == current_level) and i < len(levels) - 1:
            next_level = levels[i + 1]
            break
    
    if not next_level:
        return {"moves": ["Already at highest level"], "examples": []}
    
    current_desc = (criterion.get("descriptors") or {}).get(current_level or "", "")
    next_desc = (criterion.get("descriptors") or {}).get(next_level.get("id") or next_level.get("name"), "")
    
    prompt = f"""
Create a revision plan to move from current level to next level up for this criterion.

CURRENT LEVEL: {current_level}
Current descriptor: {current_desc}

NEXT LEVEL UP: {next_level.get('name')}
Next descriptor: {next_desc}

Provide 2–3 specific revision moves with examples.

Output JSON:
{{
  "moves": ["move1", "move2", "move3"],
  "examples": ["example1", "example2"]
}}
"""
    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[{"role": "user", "content": prompt}],
        max_completion_tokens=1024,
        temperature=0.4,
    )
    text = (response.choices[0].message.content or "").strip()
    try:
        if "```" in text:
            import re
            m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
            if m:
                text = m.group(1)
        return json.loads(text)
    except json.JSONDecodeError:
        return {"moves": [text[:200]], "examples": []}


def mini_lesson_builder(
    rubric_data: dict,
    criterion_id: str,
    target_level: str,
    duration_minutes: int = 30,
) -> dict:
    """
    Mini-lesson builder: objective, model text, guided practice, independent practice, formative check.
    """
    client = get_openai_client()
    criteria = rubric_data.get("criteria") or []
    criterion = next((c for c in criteria if (c.get("id") == criterion_id or c.get("name") == criterion_id)), None)
    if not criterion:
        return {}
    
    levels = rubric_data.get("performance_levels") or []
    target_desc = (criterion.get("descriptors") or {}).get(target_level, "")
    
    prompt = f"""
Create a {duration_minutes}-minute mini-lesson plan to teach students how to achieve the target rubric level for this criterion.

CRITERION: {criterion.get('name')}
TARGET LEVEL: {target_level}
DESCRIPTOR: {target_desc}

Structure:
1. Objective (rubric-aligned)
2. Model text snippet or teacher-created example
3. Guided practice prompt
4. Independent practice task
5. Quick formative check

Output JSON:
{{
  "objective": "...",
  "model_text": "...",
  "guided_practice": "...",
  "independent_practice": "...",
  "formative_check": "..."
}}
"""
    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[{"role": "user", "content": prompt}],
        max_completion_tokens=1536,
        temperature=0.4,
    )
    text = (response.choices[0].message.content or "").strip()
    try:
        if "```" in text:
            import re
            m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
            if m:
                text = m.group(1)
        return json.loads(text)
    except json.JSONDecodeError:
        return {
            "objective": "Teach criterion",
            "model_text": "",
            "guided_practice": "",
            "independent_practice": "",
            "formative_check": "",
        }


def feedback_sentence_starters(
    rubric_data: dict,
    criterion_id: str | None = None,
) -> list[str]:
    """
    Teacher-friendly feedback sentence starters aligned to criteria (AfL-friendly).
    """
    client = get_openai_client()
    criteria = rubric_data.get("criteria") or []
    if criterion_id:
        criterion = next((c for c in criteria if (c.get("id") == criterion_id or c.get("name") == criterion_id)), None)
        criteria_list = [criterion] if criterion else []
    else:
        criteria_list = criteria
    
    prompt = f"""
Generate 8–12 feedback sentence starters for teachers to use when giving formative feedback.
These should be:
- Student-friendly and actionable
- Aligned to rubric criteria
- AfL (Assessment for Learning) focused
- Specific to observable behaviors

RUBRIC CRITERIA:
{json.dumps([{'name': c.get('name'), 'descriptors': list((c.get('descriptors') or {}).values())[:2]} for c in criteria_list], indent=2)}

Output JSON array of sentence starter strings.
Example: ["Your [criterion] shows...", "To strengthen [criterion], try...", ...]
"""
    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[{"role": "user", "content": prompt}],
        max_completion_tokens=512,
        temperature=0.5,
    )
    text = (response.choices[0].message.content or "").strip()
    try:
        if "```" in text:
            import re
            m = re.search(r"```(?:json)?\s*(\[.*?\])\s*```", text, re.DOTALL)
            if m:
                text = m.group(1)
        starters = json.loads(text)
        if isinstance(starters, list):
            return starters[:12]
    except json.JSONDecodeError:
        pass
    return [
        "Your [criterion] shows...",
        "To strengthen [criterion], try...",
        "I noticed that your [criterion]...",
        "One way to improve [criterion] is...",
    ]


def calibration_discussion_prompts(
    rubric_data: dict,
    num_prompts: int = 8,
) -> list[str]:
    """
    Generate 6–10 calibration discussion prompts for marking meetings/workshops.
    """
    from comparison_engine import generate_moderation_prompts
    return generate_moderation_prompts(rubric_data, [], None)[:num_prompts]
