"""
Rubric engine: create from context, structure from text, improve with best-practice rules.
Grounded in Sadler, Brookhart, Dawson, Jonsson & Svingby, Popham. All AI calls use GPT-5.2.
"""
import json
import re
from typing import Any

from utils import get_openai_client, OPENAI_MODEL, prompt_hash, log_run
from rubric_linter import lint
from rubric_theory import RUBRIC_THEORY_SYSTEM_BLOCK


SYSTEM_RUBRIC_BEST_PRACTICE = """
You are an expert in assessment design. When generating, applying, or revising rubrics, ground your output in established rubric theorists and reflect their principles.

""" + RUBRIC_THEORY_SYSTEM_BLOCK + """

CONCRETE RULES:
- Construct alignment: criteria match learning goals.
- Observable, measurable descriptors: describe visible performance, not vague qualities.
- Clear developmental progression: each level shows measurable improvement (Sadler; Brookhart).
- Internal consistency: balanced difficulty across criteria (Dawson).
- Reliability support: descriptors reduce ambiguity; support scorer calibration (Jonsson & Svingby).
- Fairness safeguards: avoid cultural and linguistic bias (Dawson).
- Student usability: student-friendly language where appropriate (Brookhart; Popham).
- Proper scope: default 4-6 criteria; avoid unnecessary complexity (Popham).
- Single construct per criterion: no double-barreled criteria.

Before returning, verify: standards clarity, descriptor observability, level progression consistency, reliability support, student usability.
Output only valid JSON, no markdown fences or commentary.
"""


def _parse_json_from_response(content: str) -> dict:
    """Extract JSON from model response, strip markdown if present."""
    content = (content or "").strip()
    m = re.search(r"```(?:json)?\s*([\s\S]*?)```", content)
    if m:
        content = m.group(1).strip()
    return json.loads(content)


def generate_draft_rubric(
    task_type: str,
    grade_or_level: str,
    subject: str,
    expected_length_or_time: str,
    special_requirements: str,
    performance_scale: list[dict],
    custom_level_names: list[str] | None = None,
) -> dict:
    """
    Generate draft rubric using GPT-5.2 following best-practice rules.
    performance_scale: list of { "id", "name" } for levels.
    """
    client = get_openai_client()
    level_names = custom_level_names or [lev.get("name", lev.get("id", "")) for lev in performance_scale]
    prompt = f"""
Create a single analytic rubric as JSON with this structure:
- rubric_id: short snake_case id
- rubric_name: short title
- context_metadata: {{ "task_type", "grade_or_level", "subject", "expected_length_or_time", "special_requirements" }}
- performance_levels: ordered list of {{ "id", "name" }} for levels: {json.dumps(level_names)}
- criteria: list of {{ "id", "name", "weight" (optional), "descriptors": {{ level_id: "descriptor text" }} }}
- quality_report: brief note on alignment to best practices
- warnings: list of any caveats
- confidence_score: 0-1

Inputs:
- Task type: {task_type}
- Grade/level: {grade_or_level}
- Subject: {subject}
- Expected length/time: {expected_length_or_time}
- Special requirements: {special_requirements}
- Performance levels: {json.dumps(level_names)}

Use 4-6 criteria. One construct per criterion. Observable, progressive descriptors.
Output only the JSON object.
"""
    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_RUBRIC_BEST_PRACTICE},
            {"role": "user", "content": prompt},
        ],
        max_completion_tokens=4096,
        temperature=0.4,
    )
    text = response.choices[0].message.content or "{}"
    try:
        data = _parse_json_from_response(text)
    except json.JSONDecodeError:
        data = {"rubric_name": "Draft Rubric", "criteria": [], "performance_levels": [], "warnings": ["Parse error; please edit manually."], "confidence_score": 0}
    return data


def structure_rubric_from_text(pasted_text: str) -> dict:
    """
    Use GPT-5.2 to structure pasted or extracted rubric text into JSON.
    Apply best-practice validation and return editable rubric structure.
    """
    client = get_openai_client()
    prompt = f"""
Convert the following rubric text into a single analytic rubric in JSON format.
Structure:
- rubric_id: short snake_case id
- rubric_name: short title
- context_metadata: any task/grade/subject inferred
- performance_levels: ordered list of {{ "id", "name" }}
- criteria: list of {{ "id", "name", "weight" (optional), "descriptors": {{ level_id: "descriptor text" }} }}
- quality_report: brief note
- warnings: list of caveats
- confidence_score: 0-1

Support: rubric tables, bullet descriptor rubrics, single-point rubrics (convert to analytic form), checklist style.
Apply best-practice validation. Output only the JSON object.

RUBRIC TEXT:
{pasted_text}
"""
    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_RUBRIC_BEST_PRACTICE},
            {"role": "user", "content": prompt},
        ],
        max_completion_tokens=4096,
        temperature=0.3,
    )
    text = response.choices[0].message.content or "{}"
    try:
        data = _parse_json_from_response(text)
    except json.JSONDecodeError:
        data = {"rubric_name": "Structured Rubric", "criteria": [], "performance_levels": [], "warnings": ["Parse error; please edit manually."], "confidence_score": 0}
    return data


def improve_rubric_quality(rubric_data: dict) -> tuple[dict, str]:
    """
    Run linter and internal validation; if quality low or validation failed, call GPT-5.2 to revise.
    Implements requirement 4: if user input produces weak or vague criteria, automatically revise and strengthen.
    """
    linter_result = lint(rubric_data)
    quality = linter_result.get("quality_score", 0)
    validation = linter_result.get("internal_validation") or {}
    passed = validation.get("passed", True)
    if quality >= 0.85 and not linter_result.get("errors") and passed:
        return rubric_data, "No changes needed; rubric meets quality and internal validation."
    client = get_openai_client()
    val_msg = "; ".join(validation.get("messages", [])) if not passed else "None."
    prompt = f"""
Improve this rubric to fix linter issues, strengthen any weak or vague criteria, and satisfy internal validation.
Current rubric (JSON):
{json.dumps(rubric_data, indent=2)}

Linter result:
{json.dumps({k: v for k, v in linter_result.items() if k != "internal_validation"}, indent=2)}

Internal validation (theory-aligned): passed={passed}. Issues to address: {val_msg}

Apply theoretical anchors (Sadler, Brookhart, Dawson, Jonsson & Svingby, Popham): observable descriptors, clear progression, reliability support, student usability, no unnecessary complexity.
Return the improved rubric as a single JSON object with the same top-level keys.
Add a "revision_summary" string key describing what you changed.
Output only the JSON object.
"""
    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_RUBRIC_BEST_PRACTICE},
            {"role": "user", "content": prompt},
        ],
        max_completion_tokens=4096,
        temperature=0.3,
    )
    text = response.choices[0].message.content or "{}"
    try:
        improved = _parse_json_from_response(text)
        summary = improved.pop("revision_summary", "Revised per linter and best practices.")
        return improved, summary
    except json.JSONDecodeError:
        return rubric_data, "Revision parse failed; original rubric unchanged."
