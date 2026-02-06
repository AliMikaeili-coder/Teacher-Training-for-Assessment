"""
Phase 2 data schemas: boundary pairs, comparison sessions, exemplars, analytics logs.
"""
from typing import Any
from datetime import datetime
import json


def create_boundary_pair_metadata(
    sample_a_id: str,
    sample_b_id: str,
    level_lower: str,
    level_higher: str,
    rubric_id: str,
    task_prompt: str,
    target_criteria_focus: list[str] | None = None,
) -> dict:
    """Create boundary pair metadata object."""
    return {
        "boundary_pair_id": f"bp_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}",
        "sample_a_id": sample_a_id,
        "sample_b_id": sample_b_id,
        "intended_levels": {"lower": level_lower, "higher": level_higher},
        "rubric_id": rubric_id,
        "task_prompt": task_prompt,
        "target_criteria_focus": target_criteria_focus or [],
        "created": datetime.utcnow().isoformat() + "Z",
    }


def create_comparison_session(
    sample_ids: list[str],
    rubric_id: str,
    moderation_prompts: list[str] | None = None,
) -> dict:
    """Create comparison session object."""
    return {
        "session_id": f"comp_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}",
        "sample_ids": sample_ids,
        "rubric_id": rubric_id,
        "moderation_prompts": moderation_prompts or [],
        "created": datetime.utcnow().isoformat() + "Z",
    }


def create_exemplar_item(
    sample_text: str,
    rubric_id: str,
    rubric_version: str,
    scoring_snapshot: dict | None = None,
    tags: list[str] | None = None,
    annotations: list[dict] | None = None,
    teacher_notes: str = "",
) -> dict:
    """Create exemplar bank item."""
    return {
        "exemplar_id": f"ex_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}",
        "sample_text": sample_text,
        "rubric_id": rubric_id,
        "rubric_version": rubric_version,
        "scoring_snapshot": scoring_snapshot,
        "tags": tags or [],
        "annotations": annotations or [],
        "teacher_notes": teacher_notes,
        "created": datetime.utcnow().isoformat() + "Z",
    }


def create_analytics_log(
    rubric_id: str,
    rubric_version: str,
    model_name: str,
    temperature: float,
    seed: int | None,
    writing_length: int,
    per_criterion_scores: dict[str, str],
    overall_score: str,
) -> dict:
    """Create analytics log entry for reliability dashboard."""
    return {
        "log_id": f"log_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "rubric_id": rubric_id,
        "rubric_version": rubric_version,
        "model_name": model_name,
        "temperature": temperature,
        "seed": seed,
        "writing_length": writing_length,
        "per_criterion_scores": per_criterion_scores,
        "overall_score": overall_score,
    }
