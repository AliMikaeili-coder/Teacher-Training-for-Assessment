"""
Rubric linter: detect vague descriptors, overlapping criteria, multi-construct,
missing descriptors, level ordering, excess criteria, weight imbalance.
Output: errors, warnings, suggested_revisions, quality_score.
"""
import json
import re
from typing import Any

# Minimum/max criteria counts for "excess" and "missing"
MIN_CRITERIA = 2
MAX_CRITERIA = 10
IDEAL_CRITERIA = (4, 6)
VAGUE_WORDS = (
    "good", "nice", "some", "adequate", "appropriate", "generally",
    "somewhat", "mostly", "clearly", "effectively", "well", "properly",
    "vague", "unclear", "relevant", "significant", "various", "certain",
)


def lint(rubric_data: dict) -> dict:
    """
    Run linter on structured rubric.
    Returns: { "errors": [], "warnings": [], "suggested_revisions": [], "quality_score": float }
    """
    errors = []
    warnings = []
    suggested = []
    levels = rubric_data.get("performance_levels") or []
    criteria = rubric_data.get("criteria") or []
    rubric_name = rubric_data.get("rubric_name", "")

    # --- Level ordering
    if len(levels) < 2:
        errors.append("Rubric must have at least 2 performance levels.")
    level_names = [lev.get("name") or str(lev) for lev in levels]
    if len(level_names) != len(set(level_names)):
        warnings.append("Duplicate level names may cause confusion.")

    # --- Criteria count
    n_criteria = len(criteria)
    if n_criteria < MIN_CRITERIA:
        errors.append(f"Too few criteria (minimum {MIN_CRITERIA}).")
    elif n_criteria > MAX_CRITERIA:
        warnings.append(f"Many criteria ({n_criteria}); consider 4–6 for reliability.")
        suggested.append("Consider merging or removing less essential criteria.")
    elif not (IDEAL_CRITERIA[0] <= n_criteria <= IDEAL_CRITERIA[1]):
        warnings.append(f"Best practice: 4–6 criteria; you have {n_criteria}.")

    # --- Per-criterion checks
    weights = []
    for i, cr in enumerate(criteria):
        cname = cr.get("name") or cr.get("criterion_name") or f"Criterion {i+1}"
        descriptors = cr.get("descriptors") or cr.get("level_descriptors") or {}
        if isinstance(descriptors, list):
            descriptors = {str(j): d for j, d in enumerate(descriptors)}
        w = cr.get("weight")
        if w is not None:
            try:
                weights.append(float(w))
            except (TypeError, ValueError):
                warnings.append(f"Criterion '{cname}': invalid weight.")

        # Missing descriptors for levels
        for lev in levels:
            lk = lev.get("id") or lev.get("name") or str(lev)
            if lk not in descriptors or not str(descriptors.get(lk, "")).strip():
                warnings.append(f"Criterion '{cname}' has no descriptor for level '{lk}'.")
                suggested.append(f"Add a clear descriptor for '{cname}' at level '{lk}'.")

        # Vague descriptors
        for lk, desc in descriptors.items():
            if not isinstance(desc, str):
                continue
            desc_lower = desc.lower()
            for vw in VAGUE_WORDS:
                if vw in desc_lower and len(desc) < 200:
                    warnings.append(f"Possible vague wording in '{cname}' (level {lk}): '{vw}'.")
                    suggested.append(f"Replace vague terms with observable behaviors in '{cname}'.")

        # Double-barreled: "and" / "or" in criterion name
        if cname and (" and " in cname.lower() or " or " in cname.lower()):
            warnings.append(f"Multi-construct criterion: '{cname}' may mix two ideas.")
            suggested.append(f"Split '{cname}' into one construct per criterion.")

    # --- Overlapping criteria (simple: same words in names)
    for i, c1 in enumerate(criteria):
        n1 = (c1.get("name") or c1.get("criterion_name") or "").lower().split()
        for j, c2 in enumerate(criteria):
            if j <= i:
                continue
            n2 = (c2.get("name") or c2.get("criterion_name") or "").lower().split()
            overlap = set(n1) & set(n2)
            if len(overlap) >= 2 and len(n1) <= 5 and len(n2) <= 5:
                warnings.append(f"Criteria may overlap: '{c1.get('name')}' vs '{c2.get('name')}'.")
                suggested.append("Clarify distinction between overlapping criteria.")

    # --- Weight imbalance
    if weights:
        total = sum(weights)
        if abs(total - 1.0) > 0.01 and abs(total - 100.0) > 1.0:
            warnings.append(f"Criterion weights sum to {total}; common convention is 1.0 or 100.")
        if len(weights) != n_criteria:
            warnings.append("Some criteria have weights and some do not; clarify weighting.")

    # --- Quality score 0–1
    penalty = len(errors) * 0.2 + len(warnings) * 0.05 + len(suggested) * 0.02
    quality_score = max(0.0, min(1.0, 1.0 - penalty))
    if not criteria:
        quality_score = 0.0

    result = {
        "errors": errors,
        "warnings": warnings,
        "suggested_revisions": suggested,
        "quality_score": round(quality_score, 2),
    }
    # Attach internal validation (theory-aligned) for rubric engine
    result["internal_validation"] = internal_validation_check(rubric_data, errors, warnings, suggested)
    return result


def internal_validation_check(
    rubric_data: dict,
    errors: list,
    warnings: list,
    suggested: list,
) -> dict:
    """
    Internal validation check per theory requirements. Before returning rubric output,
    verify: standards clarity, descriptor observability, level progression consistency,
    reliability support present, student usability maintained.
    Returns dict with keys: standards_clarity, descriptor_observability, level_progression,
    reliability_support, student_usability (each bool), and passed (all True), messages (list).
    """
    levels = rubric_data.get("performance_levels") or []
    criteria = rubric_data.get("criteria") or []
    messages = []

    # Standards clarity: criteria exist, levels named, no critical errors
    standards_clarity = len(criteria) >= 2 and len(levels) >= 2 and not any(
        "must have" in e.lower() or "minimum" in e.lower() for e in errors
    )
    if not standards_clarity:
        messages.append("Standards clarity: ensure at least 2 levels and 2 criteria; fix critical errors.")

    # Descriptor observability: no vague-descriptor warnings or suggested revisions for observability
    vague_related = sum(1 for w in warnings if "vague" in w.lower() or "observable" in str(suggested).lower())
    descriptor_observability = vague_related <= 1  # allow at most one vague warning
    if not descriptor_observability:
        messages.append("Descriptor observability: replace vague terms with observable, measurable behaviors.")

    # Level progression consistency: levels ordered, no duplicate names, descriptors per level
    level_progression = len(levels) == len(set(lev.get("id") or lev.get("name") for lev in levels))
    if criteria and levels:
        for c in criteria:
            desc = c.get("descriptors") or c.get("level_descriptors") or {}
            if isinstance(desc, list):
                desc = {str(i): d for i, d in enumerate(desc)}
            if len(desc) < len(levels):
                level_progression = False
                break
    if not level_progression:
        messages.append("Level progression: ensure distinct levels and descriptors for each level.")

    # Reliability support: criteria count in range, overlap/reliability warnings addressed
    reliability_support = not any("reliability" in w.lower() or "overlap" in w.lower() for w in warnings) or len(warnings) <= 2
    if not reliability_support:
        messages.append("Reliability support: reduce criteria overlap and support scorer calibration (4-6 criteria).")

    # Student usability: no excessive complexity (Popham); student-friendly possible
    student_usability = len(criteria) <= MAX_CRITERIA and len(levels) <= 6
    if not student_usability:
        messages.append("Student usability: avoid unnecessary complexity; keep rubric usable.")

    passed = standards_clarity and descriptor_observability and level_progression and reliability_support and student_usability
    return {
        "standards_clarity": standards_clarity,
        "descriptor_observability": descriptor_observability,
        "level_progression": level_progression,
        "reliability_support": reliability_support,
        "student_usability": student_usability,
        "passed": passed,
        "messages": messages,
    }


def lint_json_string(rubric_json: str) -> dict:
    """Parse JSON and run linter."""
    try:
        data = json.loads(rubric_json)
        return lint(data)
    except json.JSONDecodeError as e:
        return {
            "errors": [f"Invalid JSON: {e}"],
            "warnings": [],
            "suggested_revisions": [],
            "quality_score": 0.0,
        }
