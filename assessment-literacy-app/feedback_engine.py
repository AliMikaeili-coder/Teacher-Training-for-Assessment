"""
AfL feedback: strengths, 1–3 prioritized next steps, student revision suggestions,
teacher explanation script. Aligned with scoring evidence. All AI calls use GPT-5.2.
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


def generate_feedback(
    writing_text: str,
    rubric_data: dict,
    scoring_result: dict,
    task_prompt: str,
) -> dict:
    """
    Generate Assessment for Learning feedback aligned with scoring.
    Returns: strengths, next_steps (1-3), student_revision_suggestions, teacher_explanation_script
    """
    client = get_openai_client()
    prompt = f"""
Generate formative feedback (Assessment for Learning) for this student writing.
Use the scoring result to align feedback with evidence. Ground feedback in: feedback that communicates quality (Sadler) and student-friendly, formative usability (Brookhart).

TASK: {task_prompt}

STUDENT WRITING:
{writing_text}

SCORING RESULT:
{json.dumps(scoring_result, indent=2)}

RUBRIC (summary): {rubric_data.get('rubric_name', '')} with criteria and levels.

Output JSON only:
- strengths: list of specific strengths (evidence-based)
- next_steps: 1-3 prioritized next steps for improvement
- student_revision_suggestions: concrete suggestions for revision
- teacher_explanation_script: short script for teacher to explain feedback to student

Feedback must align with the scoring evidence and rubric descriptors.
Output only the JSON object.
"""
    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[{"role": "user", "content": prompt}],
        max_completion_tokens=2048,
        temperature=0.4,
    )
    text = response.choices[0].message.content or "{}"
    out = _parse_json_from_response(text)
    out.setdefault("strengths", [])
    out.setdefault("next_steps", [])
    out.setdefault("student_revision_suggestions", "")
    out.setdefault("teacher_explanation_script", "")
    return out
