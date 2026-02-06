"""
Persistent storage for rubrics: built-in (read-only) and custom (JSON).
Metadata: created/modified dates, source, version history, quality report, import filename.
"""
import json
from datetime import datetime
from pathlib import Path
from typing import Any

BUILT_IN_DIR = Path(__file__).resolve().parent / "rubrics" / "built_in"
CUSTOM_DIR = Path(__file__).resolve().parent / "rubrics" / "custom"


def _ensure_dirs():
    BUILT_IN_DIR.mkdir(parents=True, exist_ok=True)
    CUSTOM_DIR.mkdir(parents=True, exist_ok=True)


def list_built_in_rubrics() -> list[dict]:
    """List built-in rubrics with metadata."""
    _ensure_dirs()
    out = []
    for p in BUILT_IN_DIR.glob("*.json"):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            meta = data.get("metadata", {})
            out.append({
                "id": data.get("rubric_id", p.stem),
                "name": data.get("rubric_name", p.stem),
                "path": str(p),
                "source": "built-in",
                "created": meta.get("created_date", ""),
                "modified": meta.get("modified_date", ""),
                "quality_score": meta.get("quality_score"),
                "notes": meta.get("notes", ""),
                "data": data,
            })
        except Exception:
            continue
    return out


def list_custom_rubrics() -> list[dict]:
    """List custom rubrics with metadata."""
    _ensure_dirs()
    out = []
    for p in CUSTOM_DIR.glob("*.json"):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            meta = data.get("metadata", {})
            out.append({
                "id": data.get("rubric_id", p.stem),
                "name": data.get("rubric_name", p.stem),
                "path": str(p),
                "source": "custom",
                "created": meta.get("created_date", ""),
                "modified": meta.get("modified_date", ""),
                "quality_score": meta.get("quality_score"),
                "notes": meta.get("notes", ""),
                "import_filename": meta.get("import_filename"),
                "data": data,
            })
        except Exception:
            continue
    return out


def get_rubric_by_id(rubric_id: str, custom_only: bool = False) -> dict | None:
    """Load one rubric by id from built-in or custom."""
    _ensure_dirs()
    if not custom_only:
        p = BUILT_IN_DIR / f"{rubric_id}.json"
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    p = CUSTOM_DIR / f"{rubric_id}.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return None


def save_custom_rubric(
    rubric_data: dict,
    rubric_id: str | None = None,
    import_filename: str | None = None,
) -> str:
    """
    Save rubric to custom library. Returns rubric_id.
    Ensures metadata: created_date, modified_date, source, version_history, quality_report, import_filename.
    """
    _ensure_dirs()
    now = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    meta = rubric_data.get("metadata", {})
    if rubric_id and (CUSTOM_DIR / f"{rubric_id}.json").exists():
        existing = json.loads((CUSTOM_DIR / f"{rubric_id}.json").read_text(encoding="utf-8"))
        old_meta = existing.get("metadata", {})
        version_history = old_meta.get("version_history", [])
        version_history.append({
            "modified": old_meta.get("modified_date"),
            "quality_score": old_meta.get("quality_score"),
        })
        meta["version_history"] = version_history
        meta["created_date"] = old_meta.get("created_date", now)
    else:
        meta["created_date"] = meta.get("created_date") or now
        meta["version_history"] = meta.get("version_history", [])
    meta["modified_date"] = now
    meta["source"] = "custom"
    if import_filename:
        meta["import_filename"] = import_filename
    rubric_data["metadata"] = meta
    rid = rubric_id or rubric_data.get("rubric_id") or _slug(rubric_data.get("rubric_name", "rubric"))
    rubric_data["rubric_id"] = rid
    path = CUSTOM_DIR / f"{rid}.json"
    path.write_text(json.dumps(rubric_data, indent=2), encoding="utf-8")
    return rid


def _slug(name: str) -> str:
    import re
    s = re.sub(r"[^\w\s-]", "", name).strip().lower()
    s = re.sub(r"[-\s]+", "_", s)[:50]
    return s or "rubric"


def duplicate_rubric(source_id: str, new_name: str) -> str:
    """Duplicate a rubric (built-in or custom) into custom with new name."""
    r = get_rubric_by_id(source_id, custom_only=False)
    if not r:
        raise FileNotFoundError(f"Rubric not found: {source_id}")
    r = dict(r)
    r["rubric_name"] = new_name
    r["rubric_id"] = ""
    r["metadata"] = {k: v for k, v in (r.get("metadata") or {}).items() if k not in ("created_date", "modified_date", "version_history")}
    return save_custom_rubric(r)


def rename_custom_rubric(rubric_id: str, new_name: str) -> None:
    """Rename a custom rubric."""
    r = get_rubric_by_id(rubric_id, custom_only=True)
    if not r:
        raise FileNotFoundError(f"Custom rubric not found: {rubric_id}")
    r["rubric_name"] = new_name
    save_custom_rubric(r, rubric_id=rubric_id)


def delete_custom_rubric(rubric_id: str) -> None:
    """Delete a custom rubric."""
    p = CUSTOM_DIR / f"{rubric_id}.json"
    if p.exists():
        p.unlink()


# Exemplar Bank storage
EXEMPLAR_DIR = Path(__file__).resolve().parent / "exemplars"
ANALYTICS_DIR = Path(__file__).resolve().parent / "analytics"


def _ensure_exemplar_dirs():
    EXEMPLAR_DIR.mkdir(parents=True, exist_ok=True)
    ANALYTICS_DIR.mkdir(parents=True, exist_ok=True)


def save_exemplar(exemplar_data: dict) -> str:
    """Save exemplar to JSON file. Returns exemplar_id."""
    _ensure_exemplar_dirs()
    exemplar_id = exemplar_data.get("exemplar_id", _slug(f"exemplar_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"))
    path = EXEMPLAR_DIR / f"{exemplar_id}.json"
    path.write_text(json.dumps(exemplar_data, indent=2), encoding="utf-8")
    return exemplar_id


def list_exemplars() -> list[dict]:
    """List all saved exemplars."""
    _ensure_exemplar_dirs()
    out = []
    for p in EXEMPLAR_DIR.glob("*.json"):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            out.append(data)
        except Exception:
            continue
    return sorted(out, key=lambda x: x.get("created", ""), reverse=True)


def get_exemplar_by_id(exemplar_id: str) -> dict | None:
    """Load one exemplar by id."""
    _ensure_exemplar_dirs()
    p = EXEMPLAR_DIR / f"{exemplar_id}.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return None


def delete_exemplar(exemplar_id: str) -> None:
    """Delete an exemplar."""
    _ensure_exemplar_dirs()
    p = EXEMPLAR_DIR / f"{exemplar_id}.json"
    if p.exists():
        p.unlink()


def save_analytics_log(log_data: dict) -> str:
    """Save analytics log entry. Returns log_id."""
    _ensure_exemplar_dirs()
    log_id = log_data.get("log_id", f"log_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}")
    path = ANALYTICS_DIR / f"{log_id}.json"
    path.write_text(json.dumps(log_data, indent=2), encoding="utf-8")
    return log_id


def list_analytics_logs() -> list[dict]:
    """List all analytics log entries."""
    _ensure_exemplar_dirs()
    out = []
    for p in ANALYTICS_DIR.glob("*.json"):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            out.append(data)
        except Exception:
            continue
    return sorted(out, key=lambda x: x.get("timestamp", ""), reverse=True)
