"""
Teacher coach / Q&A: rubric-aligned explanation, evidence references, instructional next steps,
classroom teaching suggestions, calibration prompts. Grounded in rubric theory (Sadler, Brookhart,
Dawson, Jonsson & Svingby, Popham). All AI calls use GPT-5.2.
"""
import json
from typing import Any

from utils import get_openai_client, OPENAI_MODEL
from rubric_theory import THEORETICAL_ANCHORS


def coach_response(
    question: str,
    rubric_data: dict | None = None,
    task_context: str | None = None,
    writing_samples: list[str] | None = None,
    scoring_outputs: list[dict] | None = None,
    feedback_outputs: list[dict] | None = None,
    teacher_training_scores: dict | None = None,
    sample_target_levels: list[str] | None = None,
) -> str:
    """
    Answer teacher question with rubric-aligned explanation, evidence grounding if writing exists,
    practical strategies, and limitations note if data missing. Training-focused: uses Training Lab context.
    """
    client = get_openai_client()
    context_parts = []
    if rubric_data:
        context_parts.append(f"Selected rubric: {rubric_data.get('rubric_name', '')}\nCriteria summary: {json.dumps([c.get('name') for c in (rubric_data.get('criteria') or [])])}")
    if task_context:
        context_parts.append(f"Task context: {task_context}")
    if writing_samples:
        context_parts.append(f"Writing samples ({len(writing_samples)} total):\n" + "\n---\n".join(f"Sample {i+1}:\n{s[:500]}" for i, s in enumerate(writing_samples[:3])))
    if sample_target_levels:
        context_parts.append(f"Target levels for samples: {sample_target_levels}")
    if scoring_outputs:
        context_parts.append("Model scoring results:\n" + json.dumps(scoring_outputs[:3], indent=2))
    if teacher_training_scores:
        context_parts.append(f"Teacher's self-scores (Training Mode):\n{json.dumps(teacher_training_scores, indent=2)}")
        context_parts.append("IMPORTANT: The teacher is in training mode. Help them understand differences between their scores and model scores for calibration.")
    if feedback_outputs:
        context_parts.append("Feedback outputs:\n" + json.dumps(feedback_outputs[:2], indent=2))
    context = "\n\n".join(context_parts) if context_parts else "No rubric or task context provided."

    prompt = f"""
You are a teacher coach for assessment literacy and rubric calibration training. The teacher is working in Training Lab and needs guidance aligned to their current work.

THEORETICAL ANCHORS (reference when relevant):
{THEORETICAL_ANCHORS}

TRAINING LAB CONTEXT:
{context}

Teacher question: {question}

Provide training-focused guidance:
1. Reference specific samples, scores, or feedback from Training Lab when relevant
2. If teacher has self-scored (Training Mode), help them understand calibration differences
3. Rubric-language grounding: use exact criterion names and descriptor phrases from the rubric
4. Evidence grounding: quote from writing samples when discussing scoring
5. Practical next steps: what to do next in Training Lab or classroom
6. Calibration support: help improve scoring consistency (Jonsson & Svingby)

Write in clear, supportive, training-focused prose. Reference the teacher's actual Training Lab work.
No JSON.
"""
    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[{"role": "user", "content": prompt}],
        max_completion_tokens=2048,
        temperature=0.5,
    )
    return (response.choices[0].message.content or "No response generated.").strip()
