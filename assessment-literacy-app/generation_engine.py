"""
Writing sample generation: follows task prompt, target rubric level, cohort-appropriate realism,
boundary case behavior; avoids overly polished AI style. All AI calls use GPT-5.2.
"""
import json
from typing import Any

from utils import get_openai_client, OPENAI_MODEL


def generate_writing_sample(
    task_prompt: str,
    rubric_data: dict,
    target_level_id: str,
    student_context: str,
    length_slug: str = "medium",
    boundary_case: bool = False,
    num_samples: int = 1,
) -> list[str]:
    """
    Generate 1–3 writing samples at target rubric level.
    length_slug: short / medium / long (or word count description).
    boundary_case: generate at boundary of level (slightly below/above).
    """
    client = get_openai_client()
    levels = rubric_data.get("performance_levels") or []
    criteria = rubric_data.get("criteria") or []
    level_names = [lev.get("name") or lev.get("id") for lev in levels]
    criteria_summary = [
        (c.get("name") or c.get("id"), (c.get("descriptors") or {}).get(target_level_id, ""))
        for c in criteria
    ]
    n = max(1, min(3, int(num_samples)))
    samples = []
    for _ in range(n):
        prompt = f"""
Generate one student writing sample that would be scored EXACTLY at the target rubric level.
- Task prompt: {task_prompt}
- Student context: {student_context}
- Target performance level: {target_level_id} ({next((lev.get('name') for lev in levels if (lev.get('id') == target_level_id or lev.get('name') == target_level_id)), target_level_id)})
- Level names in order: {level_names}
- For this level, criterion descriptors to match:
{json.dumps(criteria_summary, indent=2)}

CRITICAL: The writing must match the descriptors for level {target_level_id}. Do not exceed this level or fall below it.
Length: {length_slug}. Write at a realistic level for the student context; avoid overly polished or AI-perfect prose.
{f"Generate a BOUNDARY case: writing that could be scored at the edge of this level (e.g., could be one level below or above)." if boundary_case else "The writing should clearly demonstrate the target level, not a higher or lower level."}

Output only the student writing sample, no rubric or commentary.
"""
        response = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[{"role": "user", "content": prompt}],
            max_completion_tokens=2048,
            temperature=0.8,
        )
        text = (response.choices[0].message.content or "").strip()
        if text:
            samples.append(text)
    return samples


def generate_boundary_pair(
    task_prompt: str,
    rubric_data: dict,
    level_lower_id: str,
    level_higher_id: str,
    student_context: str,
    length_slug: str = "medium",
    target_criteria_focus: list[str] | None = None,
) -> tuple[str, str]:
    """
    Generate boundary pair: Sample A (high lower level) and Sample B (low higher level).
    Returns (sample_a_text, sample_b_text).
    """
    client = get_openai_client()
    levels = rubric_data.get("performance_levels") or []
    criteria = rubric_data.get("criteria") or []
    level_names = [lev.get("name") or lev.get("id") for lev in levels]
    
    # Get descriptors for both levels
    criteria_lower = [
        (c.get("name") or c.get("id"), (c.get("descriptors") or {}).get(level_lower_id, ""))
        for c in criteria
    ]
    criteria_higher = [
        (c.get("name") or c.get("id"), (c.get("descriptors") or {}).get(level_higher_id, ""))
        for c in criteria
    ]
    
    focus_note = ""
    if target_criteria_focus:
        focus_note = f"\nFocus variation on these criteria: {', '.join(target_criteria_focus)}"
    
    # Sample A: High lower level
    prompt_a = f"""
Generate a student writing sample that represents the HIGH end of the lower level (just below the boundary).
- Task prompt: {task_prompt}
- Student context: {student_context}
- Target: HIGH {level_lower_id} (strongest performance that still fits this level)
- Level names in order: {level_names}
- Lower level descriptors:
{json.dumps(criteria_lower, indent=2)}
{focus_note}

Length: {length_slug}. Write realistically; this should be strong work that could plausibly be scored at the lower level but might be argued as the higher level.
Output only the student writing sample, no rubric or commentary.
"""
    response_a = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[{"role": "user", "content": prompt_a}],
        max_completion_tokens=2048,
        temperature=0.8,
    )
    sample_a = (response_a.choices[0].message.content or "").strip()
    
    # Sample B: Low higher level
    prompt_b = f"""
Generate a student writing sample that represents the LOW end of the higher level (just above the boundary).
- Task prompt: {task_prompt}
- Student context: {student_context}
- Target: LOW {level_higher_id} (weakest performance that still fits this level)
- Level names in order: {level_names}
- Higher level descriptors:
{json.dumps(criteria_higher, indent=2)}
{focus_note}

Length: {length_slug}. Write realistically; this should be work that clearly meets the higher level but is not exemplary.
Output only the student writing sample, no rubric or commentary.
"""
    response_b = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[{"role": "user", "content": prompt_b}],
        max_completion_tokens=2048,
        temperature=0.8,
    )
    sample_b = (response_b.choices[0].message.content or "").strip()
    
    return sample_a, sample_b
