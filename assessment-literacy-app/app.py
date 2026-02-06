"""
Assessment Literacy Lab: higher-ed rubric library, creation, upload (OCR), training lab, teacher coach.
"""
import json
import io
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from storage_engine import (
    list_built_in_rubrics,
    list_custom_rubrics,
    get_rubric_by_id,
    save_custom_rubric,
    duplicate_rubric,
    rename_custom_rubric,
    delete_custom_rubric,
    save_exemplar,
    list_exemplars,
    get_exemplar_by_id,
    delete_exemplar,
    save_analytics_log,
    list_analytics_logs,
)
from rubric_linter import lint
from rubric_engine import generate_draft_rubric, structure_rubric_from_text, improve_rubric_quality
from ocr_engine import extract_text
from generation_engine import generate_writing_sample, generate_boundary_pair
from phase2_schemas import create_boundary_pair_metadata, create_comparison_session, create_exemplar_item, create_analytics_log
from assessment_engine import score_writing
from feedback_engine import generate_feedback
from coach_engine import coach_response
from coach_tools import (
    explain_score_decision,
    one_level_up_plan,
    mini_lesson_builder,
    feedback_sentence_starters,
    calibration_discussion_prompts,
)
from comparison_engine import generate_moderation_prompts
from calibration_export import export_calibration_packet
from utils import scrub_pii, get_openai_client, OPENAI_MODEL

# Page config
st.set_page_config(page_title="Assessment Literacy Lab", layout="wide")

# Session state
if "selected_rubric_id" not in st.session_state:
    st.session_state["selected_rubric_id"] = None
if "selected_rubric_data" not in st.session_state:
    st.session_state["selected_rubric_data"] = None
if "task_context" not in st.session_state:
    st.session_state["task_context"] = ""
if "writing_samples" not in st.session_state:
    st.session_state["writing_samples"] = []
if "scoring_outputs" not in st.session_state:
    st.session_state["scoring_outputs"] = []
if "feedback_outputs" not in st.session_state:
    st.session_state["feedback_outputs"] = []
if "teacher_training_scores" not in st.session_state:
    st.session_state["teacher_training_scores"] = {}
if "comparison_samples" not in st.session_state:
    st.session_state["comparison_samples"] = []
if "exemplar_bank" not in st.session_state:
    st.session_state["exemplar_bank"] = []
if "analytics_logs" not in st.session_state:
    st.session_state["analytics_logs"] = []
if "sample_target_levels" not in st.session_state:
    st.session_state["sample_target_levels"] = []
if "student_mode" not in st.session_state:
    st.session_state["student_mode"] = False

# Safety: upload warning
def upload_warning():
    st.warning(
        "⚠️ **Privacy**: Do not upload documents containing real student names or other personal data. "
        "Uploaded content may be sent to the AI for processing. Use anonymized or sample materials only."
    )


def _render_scoring_result(result: dict, target_level: str | None = None):
    """Display model scoring in a readable, report-like format (not raw JSON)."""
    overall = result.get("overall_level", "")
    per_criterion = result.get("per_criterion") or []
    flagged = result.get("flagged_issues") or []

    st.markdown("#### Overall level")
    if target_level and overall != target_level:
        st.warning(f"⚠️ **Scored as: {overall}** (Target was: {target_level})")
        if flagged:
            st.caption("See flagged issues below for explanation of the difference.")
    else:
        if target_level:
            st.success(f"✅ **{overall}** (matches target level)")
        else:
            st.info(overall)

    if per_criterion:
        st.markdown("#### Per criterion")
        for idx, item in enumerate(per_criterion):
            name = item.get("criterion_id") or item.get("criterion_name") or "Criterion"
            level = item.get("level", "")
            quotes = item.get("evidence_quotes") or []
            rationale = item.get("rationale") or ""
            with st.container():
                st.markdown(f"**{name}** — *{level}*")
                if rationale:
                    st.write(rationale)
                if quotes:
                    st.caption("Evidence from the writing:")
                    for q in (quotes if isinstance(quotes, list) else [quotes]):
                        st.markdown(f"> {q}")
                if idx < len(per_criterion) - 1:
                    st.divider()

    if flagged:
        st.markdown("#### Flagged issues")
        for issue in (flagged if isinstance(flagged, list) else [flagged]):
            st.markdown(f"- {issue}")


def _compare_teacher_model_scores(
    rubric_data: dict,
    writing_text: str,
    teacher_level: str,
    model_scoring: dict,
    criterion_id: str | None = None,
) -> dict:
    """
    Compare teacher's self-score with model score. Returns training-focused comparison.
    """
    from coach_tools import explain_score_decision
    client = get_openai_client()
    model_level = model_scoring.get("overall_level", "")
    criteria = rubric_data.get("criteria") or []
    levels = rubric_data.get("performance_levels") or []
    
    level_names = {lev.get("id") or lev.get("name"): lev.get("name") or lev.get("id") for lev in levels}
    teacher_level_name = level_names.get(teacher_level, teacher_level)
    model_level_name = level_names.get(model_level, model_level)
    
    per_crit = model_scoring.get("per_criterion") or []
    
    prompt = f"""
You are a teacher coach helping with rubric calibration training. Compare the teacher's self-score with the model's score and provide training-focused guidance.

TEACHER'S SELF-SCORE: {teacher_level} ({teacher_level_name})
MODEL'S SCORE: {model_level} ({model_level_name})

RUBRIC: {rubric_data.get('rubric_name', '')}
WRITING SAMPLE (excerpt): {writing_text[:500]}

MODEL SCORING DETAILS:
{json.dumps(model_scoring, indent=2)}

{f"FOCUS CRITERION: {criterion_id}" if criterion_id else ""}

Provide:
1. Agreement check: Do the scores match? If not, what's the difference?
2. Evidence alignment: How does the model's evidence support its score?
3. Calibration guidance: What rubric phrases or evidence might the teacher have missed or interpreted differently?
4. Training next steps: Specific actions to improve calibration (e.g., "Focus on [criterion] descriptors", "Look for [evidence pattern]")

Output JSON:
{{
  "agreement": "match" | "teacher_higher" | "teacher_lower" | "different_levels",
  "difference_explanation": "...",
  "evidence_alignment": "...",
  "calibration_guidance": "...",
  "training_next_steps": ["step1", "step2", "step3"]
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
        return {
            "agreement": "different_levels",
            "difference_explanation": text[:300],
            "evidence_alignment": "",
            "calibration_guidance": "",
            "training_next_steps": [],
        }


def _render_feedback_result(fb: dict):
    """Display AfL feedback in a readable, report-like format (not raw JSON)."""
    strengths = fb.get("strengths") or []
    next_steps = fb.get("next_steps") or []
    revision = fb.get("student_revision_suggestions") or ""
    script = fb.get("teacher_explanation_script") or ""

    if strengths:
        st.markdown("#### Strengths")
        for s in (strengths if isinstance(strengths, list) else [strengths]):
            st.markdown(f"- {s}")
        st.markdown("")

    if next_steps:
        st.markdown("#### Next steps (prioritized)")
        for i, step in enumerate(next_steps if isinstance(next_steps, list) else [next_steps], 1):
            st.markdown(f"{i}. {step}")
        st.markdown("")

    if revision:
        st.markdown("#### Revision suggestions for the student")
        if isinstance(revision, list):
            for r in revision:
                st.markdown(f"- {r}")
        elif isinstance(revision, str) and revision.strip():
            parts = [p.strip() for p in revision.strip().split("\n") if p.strip()]
            if len(parts) == 1:
                st.markdown(f"> {parts[0]}")
            else:
                for p in parts:
                    st.markdown(f"- {p}")
        st.markdown("")

    if script:
        st.markdown("#### Teacher explanation script")
        st.markdown(f"> {script}")


# --- Tab A: Rubric Library ---
def tab_rubric_library():
    st.header("📚 Rubric Library")
    built_in = list_built_in_rubrics()
    custom = list_custom_rubrics()
    
    # Filter dropdown: All, Built-in, My Rubrics
    filter_option = st.selectbox(
        "Filter",
        ["All Rubrics", "Built-in Rubrics", "My Rubrics"],
        key="lib_filter"
    )
    
    if filter_option == "Built-in Rubrics":
        filtered_rubrics = built_in
    elif filter_option == "My Rubrics":
        filtered_rubrics = custom
    else:
        filtered_rubrics = built_in + custom

    if not filtered_rubrics:
        if filter_option == "My Rubrics":
            st.info("No custom rubrics yet. Create one in **Create Your Own Rubric** or **Rubric Upload Workflow**.")
        else:
            st.info("No rubrics yet. Create one in **Create Your Own Rubric** or add a built-in file to `rubrics/built_in/`.")
        return

    col_sel, col_preview = st.columns([1, 2])
    with col_sel:
        options = [f"{r['name']} ({r['source']})" for r in filtered_rubrics]
        idx = st.selectbox("Select rubric", range(len(options)), format_func=lambda i: options[i], key="lib_sel")
        r = filtered_rubrics[idx]
        rid = r["id"]
        if r.get("quality_score") is not None:
            st.metric("Quality score", f"{r['quality_score']}")
        if r.get("notes"):
            st.caption(r["notes"])

        if st.button("Use this rubric", key="use_rubric"):
            st.session_state["selected_rubric_id"] = rid
            st.session_state["selected_rubric_data"] = r["data"]
            st.success("Rubric selected. Use it in Training Lab or Coach.")

        new_name_dup = st.text_input("New name for duplicate", value=r["name"] + " (copy)", key="dup_name")
        if st.button("Duplicate rubric", key="dup_rubric") and new_name_dup:
            try:
                duplicate_rubric(rid, new_name_dup)
                st.success(f"Duplicated as {new_name_dup}. Reload the page to see it.")
            except Exception as e:
                st.error(str(e))

        if r["source"] == "custom":
            ren_name = st.text_input("Rename to", value=r["name"], key="ren_name")
            if st.button("Rename", key="ren_rubric") and ren_name:
                try:
                    rename_custom_rubric(rid, ren_name)
                    st.success("Renamed. Reload the page.")
                except Exception as e:
                    st.error(str(e))
            if st.button("Delete (custom only)", key="del_rubric", type="secondary"):
                try:
                    delete_custom_rubric(rid)
                    st.success("Deleted. Reload the page.")
                except Exception as e:
                    st.error(str(e))

    with col_preview:
        st.subheader("Preview")
        data = r["data"]
        levels = data.get("performance_levels") or []
        criteria = data.get("criteria") or []
        if levels and criteria:
            cols = [lev.get("name") or lev.get("id") for lev in levels]
            rows = []
            for c in criteria:
                desc = c.get("descriptors") or c.get("level_descriptors") or {}
                if isinstance(desc, list):
                    desc = {str(i): d for i, d in enumerate(desc)}
                row = [c.get("name") or c.get("id")]
                for lev in levels:
                    lk = lev.get("id") or lev.get("name")
                    row.append(desc.get(lk, "")[:80] + ("..." if len(str(desc.get(lk, ""))) > 80 else ""))
                rows.append(row)
            st.table([["Criterion"] + cols] + rows)
        else:
            st.json(data)


# --- Tab B: Create Your Own Rubric ---
def tab_create_rubric():
    st.header("✏️ Create Your Own Rubric")
    entry = st.radio("Entry method", ["Build from scratch", "Paste rubric text", "Upload rubric file"], horizontal=True)

    if entry == "Build from scratch":
        with st.form("context_form"):
            task_type = st.text_input("Task type", placeholder="e.g., argumentative essay")
            grade = st.text_input("Level / cohort", placeholder="e.g., undergraduate, graduate, first-year")
            subject = st.text_input("Subject / discipline", placeholder="e.g., ELA")
            expected_length = st.text_input("Expected writing length or time", placeholder="e.g., 2–3 pages")
            special = st.text_area("Special requirements", placeholder="citations, draft rules, etc.")
            scale = st.selectbox("Performance scale", ["3 levels", "4 levels", "5 levels"])
            n = int(scale.split()[0])
            custom_names = st.text_input("Custom level names (comma-separated, optional)", placeholder="e.g., Emerging, Developing, Proficient")
            if custom_names:
                level_names = [x.strip() for x in custom_names.split(",")][:n]
            else:
                level_names = [f"Level {i+1}" for i in range(n)]
            performance_scale = [{"id": f"l{i}", "name": level_names[i] if i < len(level_names) else f"Level {i+1}"} for i in range(n)]
            submitted = st.form_submit_button("Continue to rubric editing")
        if submitted:
            st.session_state["create_context"] = {
                "task_type": task_type, "grade": grade, "subject": subject,
                "expected_length": expected_length, "special": special,
                "performance_scale": performance_scale,
            }
        if "create_context" in st.session_state:
            ctx = st.session_state["create_context"]
            if st.button("Generate draft rubric (AI)"):
                try:
                    with st.spinner("Generating..."):
                        draft = generate_draft_rubric(
                            ctx["task_type"], ctx["grade"], ctx["subject"],
                            ctx["expected_length"], ctx["special"],
                            ctx["performance_scale"],
                        )
                    st.session_state["editing_rubric"] = draft
                    st.rerun()
                except Exception as e:
                    st.error(str(e))
            if st.button("Start with empty rubric"):
                st.session_state["editing_rubric"] = {
                    "rubric_name": "New Rubric",
                    "rubric_id": "",
                    "performance_levels": ctx["performance_scale"],
                    "criteria": [],
                    "metadata": {},
                }
                st.rerun()

    elif entry == "Paste rubric text":
        pasted = st.text_area("Paste rubric text")
        if st.button("Structure rubric (AI)"):
            if not pasted.strip():
                st.warning("Paste some text first.")
            else:
                try:
                    with st.spinner("Structuring..."):
                        data = structure_rubric_from_text(pasted)
                    st.session_state["editing_rubric"] = data
                    st.rerun()
                except Exception as e:
                    st.error(str(e))

    elif entry == "Upload rubric file":
        upload_warning()
        file = st.file_uploader(
            "Upload PDF, DOCX, TXT, or Image (PNG, JPG, JPEG)",
            type=["pdf", "docx", "txt", "png", "jpg", "jpeg", "gif", "bmp", "webp"]
        )
        if file:
            filename = file.name.lower()
            ocr_note = " (PDF/Image → OpenAI OCR)" if filename.endswith((".pdf", ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")) else ""
            with st.spinner(f"Extracting text{ocr_note}..."):
                try:
                    path = Path("/tmp") / file.name
                    path.write_bytes(file.getvalue())
                    text = extract_text(path, file.name)
                    st.session_state["uploaded_extracted"] = text
                    st.session_state["uploaded_filename"] = file.name
                except Exception as e:
                    st.error(str(e))
            if "uploaded_extracted" in st.session_state:
                st.subheader("Extracted text (edit if needed)")
                edited = st.text_area("Text", value=st.session_state["uploaded_extracted"], height=300)
                if st.button("Structure rubric from extracted text (AI)"):
                    try:
                        with st.spinner("Structuring..."):
                            data = structure_rubric_from_text(edited)
                        data.get("metadata", {})["import_filename"] = st.session_state.get("uploaded_filename")
                        st.session_state["editing_rubric"] = data
                        st.rerun()
                    except Exception as e:
                        st.error(str(e))

    # Editable rubric (from any entry)
    if "editing_rubric" in st.session_state:
        data = st.session_state["editing_rubric"]
        st.subheader("Edit rubric")
        data["rubric_name"] = st.text_input(
            "📝 Rubric Title",
            value=data.get("rubric_name", ""),
            help="Give your rubric a title. This will appear in 'My Rubrics' in the Library."
        )
        levels = data.get("performance_levels") or []
        criteria = data.get("criteria") or []

        if st.button("Add criterion"):
            criteria.append({"id": f"c{len(criteria)}", "name": "New criterion", "descriptors": {lev.get("id") or lev.get("name"): "" for lev in levels}})
            st.session_state["editing_rubric"] = data
            st.rerun()
        for i, c in enumerate(criteria):
            with st.expander(c.get("name", f"Criterion {i+1}")):
                c["name"] = st.text_input("Criterion name", value=c.get("name", ""), key=f"cr_name_{i}")
                c["weight"] = st.number_input("Weight (optional)", value=float(c.get("weight") or 0), min_value=0.0, max_value=1.0, step=0.05, key=f"cr_w_{i}")
                for lev in levels:
                    lk = lev.get("id") or lev.get("name")
                    desc = (c.get("descriptors") or {}).get(lk, "")
                    (c.setdefault("descriptors", {}))[lk] = st.text_area(f"Descriptor — {lk}", value=desc, key=f"cr_d_{i}_{lk}")
                if st.button("Remove", key=f"rem_{i}"):
                    criteria.pop(i)
                    st.session_state["editing_rubric"] = data
                    st.rerun()

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            if st.button("Validate rubric (linter)"):
                result = lint(data)
                st.session_state["linter_result"] = result
            if "linter_result" in st.session_state:
                lr = st.session_state["linter_result"]
                st.write("**Errors:**", lr.get("errors"))
                st.write("**Warnings:**", lr.get("warnings"))
                st.write("**Quality score:**", lr.get("quality_score"))
        with col2:
            if st.button("Improve rubric quality (AI)"):
                try:
                    improved, summary = improve_rubric_quality(data)
                    st.session_state["editing_rubric"] = improved
                    st.info(summary)
                    st.rerun()
                except Exception as e:
                    st.error(str(e))
        with col3:
            if st.button("💾 Save to My Rubrics", type="primary"):
                if not data.get("rubric_name", "").strip():
                    st.warning("Please enter a rubric title before saving.")
                else:
                    try:
                        save_custom_rubric(data)
                        st.success(f"✅ Saved as '{data.get('rubric_name')}'. Find it in the Library under 'My Rubrics'.")
                        del st.session_state["editing_rubric"]
                        st.rerun()
                    except Exception as e:
                        st.error(str(e))
        with col4:
            if st.button("Discard edits"):
                if "editing_rubric" in st.session_state:
                    del st.session_state["editing_rubric"]
                st.rerun()


# --- Tab C: Rubric Upload Workflow ---
def tab_upload_workflow():
    st.header("📤 Rubric Upload Workflow")
    upload_warning()
    step = st.radio("Step", [1, 2, 3, 4, 5, 6, 7], format_func=lambda x: [
        "Upload file", "Extract text", "Preview/edit text", "Structure rubric", "Edit rubric table", "Validate", "Save"
    ][x - 1], horizontal=True)

    if step == 1:
        file = st.file_uploader(
            "Upload PDF, DOCX, TXT, or Image (PNG, JPG, JPEG)",
            type=["pdf", "docx", "txt", "png", "jpg", "jpeg", "gif", "bmp", "webp"],
            key="upload_wf"
        )
        if file:
            st.session_state["wf_file"] = file
            st.session_state["wf_filename"] = file.name
            st.success("File uploaded. Go to Step 2.")
    if step == 2:
        if "wf_file" not in st.session_state:
            st.warning("Upload a file in Step 1 first.")
        else:
            filename = st.session_state["wf_filename"].lower()
            ocr_note = "PDF/Image → OpenAI Vision OCR" if filename.endswith((".pdf", ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")) else "Extracting text"
            with st.spinner(f"Extracting ({ocr_note})..."):
                try:
                    path = Path("/tmp") / st.session_state["wf_filename"]
                    path.write_bytes(st.session_state["wf_file"].getvalue())
                    text = extract_text(path, st.session_state["wf_filename"])
                    st.session_state["wf_text"] = text
                    st.success("Text extracted.")
                except Exception as e:
                    st.error(str(e))
    if step == 3:
        if "wf_text" not in st.session_state:
            st.warning("Complete Step 2 first.")
        else:
            st.session_state["wf_text"] = st.text_area("Edit extracted text", value=st.session_state["wf_text"], height=400)
            st.info("Edit as needed, then go to Step 4.")
    if step == 4:
        if "wf_text" not in st.session_state:
            st.warning("Complete Step 3 first.")
        elif st.button("Structure rubric (GPT-5.2)"):
            try:
                with st.spinner("Structuring..."):
                    data = structure_rubric_from_text(st.session_state["wf_text"])
                data.get("metadata", {})["import_filename"] = st.session_state.get("wf_filename")
                st.session_state["wf_rubric"] = data
                st.success("Structured. Go to Step 5.")
            except Exception as e:
                st.error(str(e))
    if step == 5:
        if "wf_rubric" not in st.session_state:
            st.warning("Complete Step 4 first.")
        else:
            data = st.session_state["wf_rubric"]
            st.subheader("Editable rubric table")
            levels = data.get("performance_levels") or []
            criteria = data.get("criteria") or []
            for i, c in enumerate(criteria):
                with st.expander(c.get("name", f"Criterion {i+1}")):
                    c["name"] = st.text_input("Name", value=c.get("name", ""), key=f"wf_cr_{i}")
                    for lev in levels:
                        lk = lev.get("id") or lev.get("name")
                        (c.setdefault("descriptors", {}))[lk] = st.text_area(f"{lk}", value=(c.get("descriptors") or {}).get(lk, ""), key=f"wf_d_{i}_{lk}")
            st.session_state["wf_rubric"] = data
    if step == 6:
        if "wf_rubric" not in st.session_state:
            st.warning("Complete Step 5 first.")
        else:
            result = lint(st.session_state["wf_rubric"])
            st.write("Errors:", result.get("errors"))
            st.write("Warnings:", result.get("warnings"))
            st.write("Suggested revisions:", result.get("suggested_revisions"))
            st.metric("Quality score", result.get("quality_score"))
    if step == 7:
        if "wf_rubric" not in st.session_state:
            st.warning("Complete previous steps first.")
        else:
            st.subheader("Save Rubric")
            rubric_title = st.text_input(
                "📝 Rubric Title",
                value=st.session_state["wf_rubric"].get("rubric_name", "My Rubric"),
                key="wf_save_title",
                help="Give your rubric a title. This will appear in 'My Rubrics' in the Library."
            )
            if st.button("💾 Save to My Rubrics", type="primary"):
                try:
                    # Update rubric name before saving
                    st.session_state["wf_rubric"]["rubric_name"] = rubric_title
                    save_custom_rubric(
                        st.session_state["wf_rubric"],
                        import_filename=st.session_state.get("wf_filename")
                    )
                    st.success(f"✅ Saved as '{rubric_title}'. Find it in the Library under 'My Rubrics'.")
                    # Clear workflow state after a delay or on next interaction
                    for k in list(st.session_state.keys()):
                        if k.startswith("wf_"):
                            del st.session_state[k]
                    st.rerun()
                except Exception as e:
                    st.error(str(e))


# --- Tab D: Training Lab ---
def tab_training_lab():
    st.header("🧪 Training Lab")
    st.caption(
        "Generate AI-written samples at a chosen rubric level, score them with evidence, and get Assessment for Learning (AfL) feedback. "
        "Use this to practice scoring, calibrate with the rubric, or train in **Teacher Training Mode** (you score first, then reveal the model’s score)."
    )
    built_in = list_built_in_rubrics()
    custom = list_custom_rubrics()
    all_rubrics = built_in + custom
    if not all_rubrics:
        st.warning("Select or create a rubric in the Rubric Library first.")
        return

    st.subheader("Settings")
    options = [r["name"] for r in all_rubrics]
    idx = st.selectbox("Selected rubric", range(len(options)), format_func=lambda i: options[i], key="lab_rubric")
    st.caption("The rubric used to generate and score the writing. Pick one from the Rubric Library.")
    rubric_data = all_rubrics[idx]["data"]
    st.session_state["selected_rubric_id"] = all_rubrics[idx]["id"]
    st.session_state["selected_rubric_data"] = rubric_data

    task_prompt = st.text_area("Writing task prompt", value=st.session_state.get("task_context", ""), height=100)
    st.caption("The assignment or prompt you give students (e.g. “Write an argument for or against school uniforms”).")
    st.session_state["task_context"] = task_prompt
    student_context = st.text_input("Student context", placeholder="e.g., first-year, ELL support, discipline")
    st.caption("Optional: level or cohort (e.g. first-year, graduate), language support, or discipline so samples match your students.")
    levels = rubric_data.get("performance_levels") or []
    level_ids = [lev.get("id") or lev.get("name") for lev in levels]
    target_level = st.selectbox("Target performance level", level_ids)
    st.caption("The rubric level the AI will aim for when generating the sample (e.g. “Meets expectations”).")
    length_slug = st.selectbox("Writing length", ["short", "medium", "long"])
    st.caption("Approximate length of the generated sample.")
    teacher_training_mode = st.checkbox("Teacher Training Mode (score before revealing model)", value=False)
    st.caption("On: you see the writing and score it yourself first; then “Reveal model scoring” shows the AI’s score and feedback for comparison and calibration.")
    
    # Phase 2A: Boundary Pair Mode
    boundary_pair_mode = st.checkbox("Boundary Pair Mode (calibration)", value=False)
    boundary_lower = None
    boundary_higher = None
    if boundary_pair_mode:
        st.caption("Generate a pair: Sample A (high lower level) and Sample B (low higher level) for calibration practice.")
        if len(level_ids) >= 2:
            boundary_idx = st.selectbox(
                "Boundary target",
                range(len(level_ids) - 1),
                format_func=lambda i: f"{level_ids[i]} ↔ {level_ids[i+1]}",
                key="boundary_target"
            )
            boundary_lower = level_ids[boundary_idx]
            boundary_higher = level_ids[boundary_idx + 1]
        else:
            st.warning("Rubric needs at least 2 levels for boundary pairs.")
            boundary_pair_mode = False
    
    if not boundary_pair_mode:
        boundary_case = st.checkbox("Boundary case generation", value=False)
        st.caption("On: samples are written at the edge of the level (could sit between two levels), useful for practicing borderline decisions.")
        num_samples = st.slider("Number of samples", 1, 3, 1)
        st.caption("How many writing samples to generate at once (1–3).")

    if boundary_pair_mode and boundary_lower and boundary_higher:
        if st.button("Generate boundary pair"):
            if not task_prompt.strip():
                st.warning("Enter a task prompt.")
            else:
                try:
                    with st.spinner("Generating boundary pair..."):
                        sample_a, sample_b = generate_boundary_pair(
                            task_prompt, rubric_data, boundary_lower, boundary_higher,
                            student_context or "General", length_slug
                        )
                    st.session_state["writing_samples"] = [sample_a, sample_b]
                    st.session_state["scoring_outputs"] = []
                    st.session_state["feedback_outputs"] = []
                    st.session_state["teacher_training_scores"] = {}
                    # Store target levels for boundary pair (A = lower, B = higher)
                    st.session_state["sample_target_levels"] = [boundary_lower, boundary_higher]
                    # Store boundary pair metadata
                    bp_meta = create_boundary_pair_metadata(
                        "sample_0", "sample_1", boundary_lower, boundary_higher,
                        st.session_state["selected_rubric_id"], task_prompt
                    )
                    st.session_state["boundary_pair_metadata"] = bp_meta
                    st.rerun()
                except Exception as e:
                    st.error(str(e))
    elif not boundary_pair_mode:
        if st.button("Generate writing sample(s)"):
            if not task_prompt.strip():
                st.warning("Enter a task prompt.")
            else:
                try:
                    with st.spinner("Generating..."):
                        samples = generate_writing_sample(
                            task_prompt, rubric_data, target_level, student_context or "General",
                            length_slug, boundary_case, num_samples,
                        )
                    st.session_state["writing_samples"] = samples
                    st.session_state["scoring_outputs"] = []
                    st.session_state["feedback_outputs"] = []
                    st.session_state["teacher_training_scores"] = {}
                    # Store target level for each sample to ensure scoring alignment
                    st.session_state["sample_target_levels"] = [target_level] * len(samples)
                    st.rerun()
                except Exception as e:
                    st.error(str(e))

    samples_list = st.session_state.get("writing_samples") or []
    if samples_list:
        st.divider()
        st.subheader("Writing samples & actions")
        st.caption("For each sample you can: **Score writing** (AI scores against the rubric with evidence), **Generate feedback** (AfL strengths and next steps), **Regenerate sample** (new draft at same level), **Export sample** (download as .txt).")
        if len(samples_list) >= 2:
            st.info(f"💡 You have {len(samples_list)} samples. Go to **Comparison View** tab to compare them side-by-side with moderation prompts.")

    for i, sample in enumerate(samples_list):
        st.subheader(f"Sample {i+1}")
        current_sample = st.text_area("Writing", value=sample, height=200, key=f"sample_{i}")
        st.caption("You can edit the text above; scoring and feedback will use the current content.")
        if current_sample != sample:
            updated = list(st.session_state.get("writing_samples") or [])
            if i < len(updated):
                updated[i] = current_sample
                st.session_state["writing_samples"] = updated

        if teacher_training_mode:
            st.write("**Self-score (Teacher Training Mode)**")
            st.caption("Score this sample using the rubric and add notes. Then click “Reveal model scoring” to see the AI’s score and compare.")
            self_level = st.selectbox("Your overall level", level_ids, key=f"self_level_{i}")
            self_notes = st.text_area("Your notes", key=f"self_notes_{i}")
            # Store teacher's self-score immediately when selected
            if self_level:
                teacher_scores = st.session_state.get("teacher_training_scores") or {}
                teacher_scores[i] = {"level": self_level, "notes": self_notes}
                st.session_state["teacher_training_scores"] = teacher_scores
            if st.button("Reveal model scoring", key=f"reveal_{i}"):
                try:
                    with st.spinner("Scoring..."):
                        target_level_for_sample = None
                        if "sample_target_levels" in st.session_state and i < len(st.session_state["sample_target_levels"]):
                            target_level_for_sample = st.session_state["sample_target_levels"][i]
                        score_result = score_writing(current_sample, rubric_data, task_prompt, target_level_for_sample)
                    st.session_state["scoring_outputs"] = st.session_state.get("scoring_outputs", []) + [score_result]
                    with st.spinner("Feedback..."):
                        fb = generate_feedback(current_sample, rubric_data, score_result, task_prompt)
                    st.session_state["feedback_outputs"] = st.session_state.get("feedback_outputs", []) + [fb]
                    st.rerun()
                except Exception as e:
                    st.error(str(e))
        else:
            st.caption("Get an AI score against the rubric: overall level, per-criterion levels, evidence quotes, and rationale.")
            if st.button("Score writing", key=f"score_{i}"):
                try:
                    with st.spinner("Scoring..."):
                        target_level_for_sample = None
                        if "sample_target_levels" in st.session_state and i < len(st.session_state["sample_target_levels"]):
                            target_level_for_sample = st.session_state["sample_target_levels"][i]
                        score_result = score_writing(current_sample, rubric_data, task_prompt, target_level_for_sample)
                    st.session_state["scoring_outputs"] = st.session_state.get("scoring_outputs", []) + [score_result]
                    st.rerun()
                except Exception as e:
                    st.error(str(e))

        # Show scoring if already done for this sample (by index)
        scoring_list = st.session_state.get("scoring_outputs") or []
        feedback_list = st.session_state.get("feedback_outputs") or []
        if i < len(scoring_list):
            with st.expander("Model scoring", expanded=True):
                target_for_display = None
                if "sample_target_levels" in st.session_state and i < len(st.session_state["sample_target_levels"]):
                    target_for_display = st.session_state["sample_target_levels"][i]
                _render_scoring_result(scoring_list[i], target_for_display)
        if i < len(feedback_list):
            with st.expander("Feedback (AfL)", expanded=True):
                _render_feedback_result(feedback_list[i])

        if st.button("Generate feedback", key=f"fb_{i}") and i < len(scoring_list):
            try:
                with st.spinner("Generating feedback..."):
                    fb = generate_feedback(current_sample, rubric_data, scoring_list[i], task_prompt)
                while len(feedback_list) <= i:
                    feedback_list.append({})
                feedback_list[i] = fb
                st.session_state["feedback_outputs"] = feedback_list
                st.rerun()
            except Exception as e:
                st.error(str(e))

        st.caption("Replace this sample with a new AI-generated draft at the same level.")
        if st.button("Regenerate sample", key=f"regen_{i}"):
            try:
                with st.spinner("Regenerating..."):
                    # Use stored target level for this sample if available, otherwise use current target_level
                    regen_target = target_level
                    if "sample_target_levels" in st.session_state and i < len(st.session_state["sample_target_levels"]):
                        regen_target = st.session_state["sample_target_levels"][i]
                    new_one = generate_writing_sample(task_prompt, rubric_data, regen_target, student_context or "General", length_slug, boundary_case, 1)
                samples = list(st.session_state.get("writing_samples") or [])
                if i < len(samples):
                    samples[i] = new_one[0]
                    st.session_state["writing_samples"] = samples
                st.rerun()
            except Exception as e:
                st.error(str(e))

        st.caption("Download this sample as a .txt file.")
        st.download_button(
            "Export sample",
            current_sample,
            file_name=f"writing_sample_{i+1}.txt",
            mime="text/plain",
            key=f"export_{i}",
        )


# --- Tab F: Comparison View ---
def tab_comparison():
    st.header("🔍 Comparison View — Side-by-Side Calibration")
    st.caption("Compare multiple writing samples side-by-side with scoring, evidence, and moderation prompts.")
    
    rubric_data = st.session_state.get("selected_rubric_data")
    samples_list = st.session_state.get("writing_samples") or []
    scoring_list = st.session_state.get("scoring_outputs") or []
    
    if not rubric_data:
        st.warning("Select a rubric in the Rubric Library and generate samples in Training Lab first.")
        return
    
    if len(samples_list) < 2:
        st.warning("Generate at least 2 samples in Training Lab to use Comparison View.")
        return
    
    st.subheader("Select samples to compare")
    selected_indices = st.multiselect(
        "Choose 2 or more samples",
        range(len(samples_list)),
        format_func=lambda i: f"Sample {i+1}",
        default=list(range(min(2, len(samples_list)))),
        key="comp_select"
    )
    
    if len(selected_indices) < 2:
        st.info("Select at least 2 samples to compare.")
        return
    
    # Score any un-scored samples
    task_prompt = st.session_state.get("task_context", "")
    for idx in selected_indices:
        if idx >= len(scoring_list) or not scoring_list[idx]:
            if st.button(f"Score Sample {idx+1}", key=f"score_comp_{idx}"):
                try:
                    with st.spinner(f"Scoring Sample {idx+1}..."):
                        target_level_for_sample = None
                        if "sample_target_levels" in st.session_state and idx < len(st.session_state["sample_target_levels"]):
                            target_level_for_sample = st.session_state["sample_target_levels"][idx]
                        score_result = score_writing(samples_list[idx], rubric_data, task_prompt, target_level_for_sample)
                    while len(scoring_list) <= idx:
                        scoring_list.append({})
                    scoring_list[idx] = score_result
                    st.session_state["scoring_outputs"] = scoring_list
                    st.rerun()
                except Exception as e:
                    st.error(str(e))
    
    st.divider()
    
    # Side-by-side display
    cols = st.columns(len(selected_indices))
    sample_data = []
    for col_idx, sample_idx in enumerate(selected_indices):
        with cols[col_idx]:
            st.subheader(f"Sample {chr(65+col_idx)}")
            st.text_area("Writing", value=samples_list[sample_idx], height=200, key=f"comp_text_{sample_idx}", disabled=True)
            if sample_idx < len(scoring_list) and scoring_list[sample_idx]:
                with st.expander("Scoring"):
                    target_for_display = None
                    if "sample_target_levels" in st.session_state and sample_idx < len(st.session_state["sample_target_levels"]):
                        target_for_display = st.session_state["sample_target_levels"][sample_idx]
                    _render_scoring_result(scoring_list[sample_idx], target_for_display)
                sample_data.append({
                    "text": samples_list[sample_idx],
                    "label": f"Sample {chr(65+col_idx)}",
                    "scoring": scoring_list[sample_idx],
                })
            else:
                sample_data.append({
                    "text": samples_list[sample_idx],
                    "label": f"Sample {chr(65+col_idx)}",
                })
    
    # Moderation prompts
    st.divider()
    st.subheader("Moderation Prompts")
    if st.button("Generate Moderation Prompts"):
        try:
            with st.spinner("Generating prompts..."):
                prompts = generate_moderation_prompts(
                    rubric_data,
                    [samples_list[i] for i in selected_indices],
                    [scoring_list[i] for i in selected_indices if i < len(scoring_list) and scoring_list[i]],
                )
            st.session_state["comparison_prompts"] = prompts
            st.rerun()
        except Exception as e:
            st.error(str(e))
    
    if "comparison_prompts" in st.session_state:
        for i, prompt in enumerate(st.session_state["comparison_prompts"]):
            st.markdown(f"{i+1}. {prompt}")
    
    # Export calibration packet
    st.divider()
    st.subheader("Export Calibration Packet")
    task_prompt = st.session_state.get("task_context", "")
    packet_type = st.radio("Packet type", ["Teacher Packet (No Answers)", "Facilitator Packet (With Answers)"], horizontal=True)
    if st.button("Export Packet"):
        try:
            with st.spinner("Generating packet..."):
                packet_bytes = export_calibration_packet(
                    rubric_data,
                    task_prompt,
                    sample_data,
                    "teacher" if "Teacher" in packet_type else "facilitator",
                )
            st.download_button(
                "Download Packet",
                packet_bytes,
                file_name=f"calibration_packet_{packet_type.lower().replace(' ', '_')}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        except Exception as e:
            st.error(str(e))
            if "python-docx" in str(e):
                st.info("Install python-docx: pip install python-docx")


# --- Tab E: Teacher Coach ---
def tab_coach():
    st.header("🎓 Teacher Coach — Training Support")
    rubric_data = st.session_state.get("selected_rubric_data")
    task_context = st.session_state.get("task_context", "")
    writing_samples = st.session_state.get("writing_samples") or []
    scoring_outputs = st.session_state.get("scoring_outputs") or []
    feedback_outputs = st.session_state.get("feedback_outputs") or []
    teacher_training_scores = st.session_state.get("teacher_training_scores") or {}
    sample_target_levels = st.session_state.get("sample_target_levels") or []
    
    if not rubric_data:
        st.warning("Select a rubric in the Rubric Library first, then generate samples in **Training Lab**.")
        return

    # Show Training Lab context prominently
    st.subheader("📋 Current Training Lab Context")
    col_ctx1, col_ctx2 = st.columns(2)
    with col_ctx1:
        st.write(f"**Rubric:** {rubric_data.get('rubric_name', 'Unknown')}")
        st.write(f"**Task:** {task_context[:100] + '...' if task_context and len(task_context) > 100 else (task_context or 'Not set')}")
    with col_ctx2:
        st.write(f"**Samples:** {len(writing_samples)}")
        st.write(f"**Scored:** {len([s for s in scoring_outputs if s])}")
        st.write(f"**Feedback generated:** {len([f for f in feedback_outputs if f])}")
    
    if not writing_samples:
        st.info("💡 **Tip:** Go to **Training Lab** to generate writing samples, then return here for training support.")
        st.divider()
    
    if teacher_training_scores:
        st.info(f"📝 **Teacher Training Mode active:** You've self-scored {len(teacher_training_scores)} sample(s). Coach can help you compare your scores with model scores.")
        st.divider()
    
    # Phase 2A: Structured Coach Tools (aligned with Training Lab)
    st.subheader("🎯 Training Tools (Based on Your Training Lab Work)")
    criteria = rubric_data.get("criteria") or []
    levels = rubric_data.get("performance_levels") or []
    
    # Show which sample we're working with (if samples exist)
    sample_selector = None
    if writing_samples and len(writing_samples) > 0:
        sample_selector = st.selectbox(
            "Select sample to analyze",
            range(len(writing_samples)),
            format_func=lambda i: f"Sample {i+1}" + (f" (Target: {sample_target_levels[i]})" if i < len(sample_target_levels) else ""),
            key="coach_sample_sel"
        )
        if sample_selector < len(writing_samples):
            with st.expander("📄 View sample text"):
                st.text_area("Writing", value=writing_samples[sample_selector], height=150, key="coach_sample_view", disabled=True)
    
    # Tool selection and parameters
    tool_choice = st.radio(
        "Select training tool",
        ["Explain Score Decision", "Compare My Score vs Model", "One Level Up Plan", "Mini-Lesson Builder", "Feedback Starters", "Calibration Prompts"],
        horizontal=False,
        key="coach_tool"
    )
    
    # Parameters based on tool
    criterion_id = None
    level_id = None
    if tool_choice in ["Explain Score Decision", "Compare My Score vs Model", "One Level Up Plan", "Mini-Lesson Builder"]:
        if criteria:
            criterion_id = st.selectbox("Criterion", [c.get("id") or c.get("name") for c in criteria], key="coach_crit")
        if tool_choice == "Mini-Lesson Builder" and levels:
            level_id = st.selectbox("Target Level", [lev.get("id") or lev.get("name") for lev in levels], key="coach_level")
    
    # Generate button
    if st.button("Generate", key="coach_generate", type="primary"):
        try:
            with st.spinner("Generating training guidance..."):
                # Use selected sample index if available
                sample_idx = sample_selector if sample_selector is not None and writing_samples else 0
                
                if tool_choice == "Explain Score Decision":
                    if scoring_outputs and len(scoring_outputs) > sample_idx and scoring_outputs[sample_idx]:
                        result = explain_score_decision(rubric_data, scoring_outputs[sample_idx], criterion_id)
                        st.session_state["coach_explain"] = result
                        st.session_state["coach_explain_sample"] = sample_idx
                    else:
                        st.warning(f"Score Sample {sample_idx + 1} in Training Lab first.")
                elif tool_choice == "Compare My Score vs Model":
                    if sample_idx in teacher_training_scores and scoring_outputs and len(scoring_outputs) > sample_idx:
                        teacher_score = teacher_training_scores[sample_idx].get("level")
                        model_score = scoring_outputs[sample_idx].get("overall_level")
                        result = _compare_teacher_model_scores(
                            rubric_data,
                            writing_samples[sample_idx] if sample_idx < len(writing_samples) else "",
                            teacher_score,
                            scoring_outputs[sample_idx],
                            criterion_id
                        )
                        st.session_state["coach_compare"] = result
                        st.session_state["coach_compare_sample"] = sample_idx
                    else:
                        st.warning("Use Teacher Training Mode in Training Lab: self-score a sample, then reveal model scoring.")
                elif tool_choice == "One Level Up Plan":
                    if scoring_outputs and len(scoring_outputs) > sample_idx and scoring_outputs[sample_idx] and criterion_id:
                        result = one_level_up_plan(rubric_data, scoring_outputs[sample_idx], criterion_id)
                        st.session_state["coach_levelup"] = result
                        st.session_state["coach_levelup_sample"] = sample_idx
                    else:
                        st.warning(f"Score Sample {sample_idx + 1} and select a criterion first.")
                elif tool_choice == "Mini-Lesson Builder":
                    if criterion_id and level_id:
                        result = mini_lesson_builder(rubric_data, criterion_id, level_id)
                        st.session_state["coach_lesson"] = result
                    else:
                        st.warning("Select criterion and target level.")
                elif tool_choice == "Feedback Starters":
                    result = feedback_sentence_starters(rubric_data, criterion_id)
                    st.session_state["coach_starters"] = result
                elif tool_choice == "Calibration Prompts":
                    if writing_samples:
                        result = calibration_discussion_prompts(rubric_data)
                        st.session_state["coach_calibration"] = result
                    else:
                        st.warning("Generate samples in Training Lab first for calibration prompts.")
            st.rerun()
        except Exception as e:
            st.error(str(e))
    
    # Display structured tool outputs
    if "coach_explain" in st.session_state:
        st.divider()
        st.subheader(f"Explain Score Decision — Sample {st.session_state.get('coach_explain_sample', 0) + 1}")
        exp = st.session_state["coach_explain"]
        st.write("**Rubric phrase:**", exp.get("rubric_phrase", ""))
        st.write("**Evidence:**", exp.get("evidence", []))
        st.write("**Reasoning:**", exp.get("reasoning", ""))
        st.write("**Borderline notes:**", exp.get("borderline_notes", ""))
    
    if "coach_compare" in st.session_state:
        st.divider()
        st.subheader(f"Compare My Score vs Model — Sample {st.session_state.get('coach_compare_sample', 0) + 1}")
        comp = st.session_state["coach_compare"]
        agreement = comp.get("agreement", "")
        if agreement == "match":
            st.success("✅ **Agreement:** Your score matches the model's score!")
        elif agreement == "teacher_higher":
            st.info("📊 **Your score is higher** than the model's score.")
        elif agreement == "teacher_lower":
            st.info("📊 **Your score is lower** than the model's score.")
        else:
            st.warning("⚠️ **Different levels** — see guidance below.")
        st.write("**Difference explanation:**", comp.get("difference_explanation", ""))
        st.write("**Evidence alignment:**", comp.get("evidence_alignment", ""))
        st.write("**Calibration guidance:**", comp.get("calibration_guidance", ""))
        st.write("**Training next steps:**")
        for step in comp.get("training_next_steps", []):
            st.markdown(f"- {step}")
    
    if "coach_levelup" in st.session_state:
        st.divider()
        sample_num = st.session_state.get("coach_levelup_sample", 0) + 1
        st.subheader(f"One Level Up Plan — Sample {sample_num}")
        plan = st.session_state["coach_levelup"]
        st.write("**Revision moves:**")
        for move in plan.get("moves", []):
            st.markdown(f"- {move}")
        st.write("**Examples:**")
        for ex in plan.get("examples", []):
            st.markdown(f"- {ex}")
    
    if "coach_lesson" in st.session_state:
        st.divider()
        st.subheader("Mini-Lesson Plan")
        lesson = st.session_state["coach_lesson"]
        st.write("**Objective:**", lesson.get("objective", ""))
        st.write("**Model text:**", lesson.get("model_text", ""))
        st.write("**Guided practice:**", lesson.get("guided_practice", ""))
        st.write("**Independent practice:**", lesson.get("independent_practice", ""))
        st.write("**Formative check:**", lesson.get("formative_check", ""))
    
    if "coach_starters" in st.session_state:
        st.divider()
        st.subheader("Feedback Sentence Starters")
        for starter in st.session_state["coach_starters"]:
            st.markdown(f"- {starter}")
    
    if "coach_calibration" in st.session_state:
        st.divider()
        st.subheader("Calibration Discussion Prompts")
        for i, prompt in enumerate(st.session_state["coach_calibration"], 1):
            st.markdown(f"{i}. {prompt}")
    
    # Free-text Q&A (training-focused)
    st.divider()
    st.subheader("💬 Training Q&A")
    st.caption("Ask questions about your Training Lab work: scoring decisions, calibration, rubric application, or instruction planning.")
    
    # Suggested questions based on context
    suggested_questions = []
    if writing_samples and scoring_outputs:
        suggested_questions.append("Why did the model score this sample at this level?")
    if teacher_training_scores:
        suggested_questions.append("How can I improve my calibration with the rubric?")
    if writing_samples:
        suggested_questions.append("What should I teach to help students reach the next level?")
    if scoring_outputs:
        suggested_questions.append("How do I use this rubric for formative feedback?")
    
    if suggested_questions:
        st.write("**Suggested questions:**")
        for q in suggested_questions:
            if st.button(f"💡 {q}", key=f"suggest_q_{hash(q)}"):
                st.session_state["coach_question"] = q
                st.rerun()
        st.markdown("")
    
    question = st.text_area(
        "Ask your question",
        value=st.session_state.get("coach_question", ""),
        height=100,
        key="coach_question_input",
        placeholder="e.g., 'Why did I score this differently than the model?' or 'How can I use this rubric for calibration?'"
    )
    if st.button("Ask Coach", type="primary"):
        if not question.strip():
            st.warning("Type a question or click a suggested question above.")
        else:
            try:
                with st.spinner("Analyzing your Training Lab work..."):
                    # Enhanced context for training-focused responses
                    answer = coach_response(
                        question,
                        rubric_data=rubric_data,
                        task_context=task_context,
                        writing_samples=writing_samples,
                        scoring_outputs=scoring_outputs,
                        feedback_outputs=feedback_outputs,
                        teacher_training_scores=teacher_training_scores,
                        sample_target_levels=sample_target_levels,
                    )
                st.session_state["coach_last_answer"] = answer
                st.session_state["coach_last_question"] = question
                st.rerun()
            except Exception as e:
                st.error(str(e))
    
    if "coach_last_answer" in st.session_state:
        st.divider()
        st.write("**Your question:**", st.session_state.get("coach_last_question", ""))
        st.markdown("**Coach's response:**")
        st.markdown(st.session_state["coach_last_answer"])


# --- Tab G: Exemplar Bank ---
def tab_exemplar_bank():
    st.header("📚 Exemplar Bank")
    st.caption("Save, tag, annotate, and search writing samples from Training Lab for future reference and calibration.")
    
    rubric_data = st.session_state.get("selected_rubric_data")
    writing_samples = st.session_state.get("writing_samples") or []
    scoring_outputs = st.session_state.get("scoring_outputs") or []
    
    # Save current sample to exemplar bank
    st.subheader("Save Current Sample")
    if not rubric_data:
        st.warning("Select a rubric and generate samples in Training Lab first.")
    elif not writing_samples:
        st.info("Generate writing samples in Training Lab, then return here to save them to your Exemplar Bank.")
    else:
        sample_idx = st.selectbox(
            "Select sample to save",
            range(len(writing_samples)),
            format_func=lambda i: f"Sample {i+1}" + (f" — {scoring_outputs[i].get('overall_level', '')}" if i < len(scoring_outputs) and scoring_outputs[i] else ""),
            key="exemplar_sample_sel"
        )
        sample_text = writing_samples[sample_idx]
        scoring_snapshot = scoring_outputs[sample_idx] if sample_idx < len(scoring_outputs) and scoring_outputs[sample_idx] else None
        
        col_save1, col_save2 = st.columns([2, 1])
        with col_save1:
            tags_input = st.text_input("Tags (comma-separated)", key="exemplar_tags", placeholder="e.g., strong example, needs work, calibration")
        with col_save2:
            rubric_version = st.text_input("Rubric version/date", value="", key="exemplar_rubric_version", placeholder="optional")
        
        teacher_notes = st.text_area("Teacher notes", key="exemplar_notes", height=100, placeholder="Add annotations, observations, or teaching notes...")
        
        if st.button("💾 Save to Exemplar Bank", type="primary"):
            try:
                exemplar = create_exemplar_item(
                    sample_text=sample_text,
                    rubric_id=st.session_state.get("selected_rubric_id", ""),
                    rubric_version=rubric_version or "current",
                    scoring_snapshot=scoring_snapshot,
                    tags=[t.strip() for t in tags_input.split(",") if t.strip()] if tags_input else [],
                    annotations=[],
                    teacher_notes=teacher_notes,
                )
                exemplar_id = save_exemplar(exemplar)
                st.success(f"✅ Saved exemplar: {exemplar_id}")
                st.rerun()
            except Exception as e:
                st.error(str(e))
    
    st.divider()
    
    # Browse saved exemplars
    st.subheader("Browse Exemplar Bank")
    exemplars = list_exemplars()
    
    if not exemplars:
        st.info("No exemplars saved yet. Save samples from Training Lab above.")
    else:
        # Filter by rubric
        rubric_ids = list(set(e.get("rubric_id", "") for e in exemplars if e.get("rubric_id")))
        filter_rubric = st.selectbox("Filter by rubric", ["All"] + rubric_ids, key="exemplar_filter_rubric")
        
        # Filter by tags
        all_tags = set()
        for e in exemplars:
            all_tags.update(e.get("tags", []))
        filter_tags = st.multiselect("Filter by tags", sorted(all_tags), key="exemplar_filter_tags")
        
        # Apply filters
        filtered = exemplars
        if filter_rubric != "All":
            filtered = [e for e in filtered if e.get("rubric_id") == filter_rubric]
        if filter_tags:
            filtered = [e for e in filtered if any(tag in (e.get("tags") or []) for tag in filter_tags)]
        
        st.write(f"**{len(filtered)} exemplar(s)**")
        
        for exemplar in filtered:
            with st.expander(f"📄 {exemplar.get('exemplar_id', 'Unknown')} — {', '.join(exemplar.get('tags', [])) or 'No tags'}"):
                st.write(f"**Rubric:** {exemplar.get('rubric_id', 'Unknown')}")
                st.write(f"**Created:** {exemplar.get('created', 'Unknown')}")
                if exemplar.get("scoring_snapshot"):
                    st.write(f"**Score:** {exemplar['scoring_snapshot'].get('overall_level', 'N/A')}")
                if exemplar.get("teacher_notes"):
                    st.write("**Notes:**", exemplar["teacher_notes"])
                st.text_area("Sample text", value=exemplar.get("sample_text", ""), height=150, key=f"exemplar_view_{exemplar.get('exemplar_id')}", disabled=True)
                if st.button("🗑️ Delete", key=f"delete_exemplar_{exemplar.get('exemplar_id')}"):
                    delete_exemplar(exemplar.get("exemplar_id"))
                    st.rerun()


# --- Tab H: Quality & Consistency Dashboard ---
def tab_quality_dashboard():
    st.header("📊 Quality & Consistency Dashboard")
    st.caption("Monitor rubric reliability, scoring consistency, and diagnostic indicators.")
    
    # Log current scoring run
    st.subheader("Log Current Scoring Run")
    rubric_data = st.session_state.get("selected_rubric_data")
    scoring_outputs = st.session_state.get("scoring_outputs") or []
    writing_samples = st.session_state.get("writing_samples") or []
    
    if rubric_data and scoring_outputs:
        if st.button("📝 Log Scoring Run"):
            try:
                for i, score_result in enumerate(scoring_outputs):
                    if not score_result:
                        continue
                    per_crit_scores = {}
                    for crit in (score_result.get("per_criterion") or []):
                        crit_id = crit.get("criterion_id") or crit.get("criterion_name", "")
                        per_crit_scores[crit_id] = crit.get("level", "")
                    
                    log_entry = create_analytics_log(
                        rubric_id=st.session_state.get("selected_rubric_id", ""),
                        rubric_version="current",
                        model_name=OPENAI_MODEL,
                        temperature=0.4,  # Default from assessment_engine
                        seed=None,
                        writing_length=len(writing_samples[i]) if i < len(writing_samples) else 0,
                        per_criterion_scores=per_crit_scores,
                        overall_score=score_result.get("overall_level", ""),
                    )
                    save_analytics_log(log_entry)
                st.success(f"✅ Logged {len([s for s in scoring_outputs if s])} scoring run(s)")
                st.rerun()
            except Exception as e:
                st.error(str(e))
    else:
        st.info("Score samples in Training Lab first, then log them here.")
    
    st.divider()
    
    # View analytics logs
    st.subheader("Analytics Logs")
    logs = list_analytics_logs()
    
    if not logs:
        st.info("No analytics logs yet. Score samples and log them above.")
    else:
        # Summary statistics
        st.write(f"**Total runs logged:** {len(logs)}")
        
        # Group by rubric
        rubric_groups = {}
        for log in logs:
            rid = log.get("rubric_id", "unknown")
            if rid not in rubric_groups:
                rubric_groups[rid] = []
            rubric_groups[rid].append(log)
        
        st.write(f"**Rubrics tracked:** {len(rubric_groups)}")
        
        # Repeatability check: same writing, multiple scores
        st.subheader("Repeatability Check")
        st.caption("Check if the same writing sample gets consistent scores across multiple runs.")
        
        # For now, show a simple view of logs
        selected_rubric = st.selectbox("Select rubric", ["All"] + list(rubric_groups.keys()), key="analytics_rubric")
        logs_to_show = logs if selected_rubric == "All" else rubric_groups.get(selected_rubric, [])
        
        if logs_to_show:
            st.write(f"**{len(logs_to_show)} log entries**")
            for log in logs_to_show[:20]:  # Show last 20
                with st.expander(f"Run {log.get('log_id', 'Unknown')} — {log.get('timestamp', '')[:10]}"):
                    st.write(f"**Rubric:** {log.get('rubric_id', 'Unknown')}")
                    st.write(f"**Model:** {log.get('model_name', 'Unknown')}")
                    st.write(f"**Overall Score:** {log.get('overall_score', 'N/A')}")
                    st.write(f"**Writing Length:** {log.get('writing_length', 0)} chars")
                    st.write("**Per-Criterion Scores:**")
                    for crit, level in (log.get("per_criterion_scores") or {}).items():
                        st.write(f"- {crit}: {level}")
        
        # Diagnostic indicators
        st.subheader("Diagnostic Indicators")
        if len(logs) >= 2:
            # Check for score variation
            overall_scores = [log.get("overall_score") for log in logs if log.get("overall_score")]
            if overall_scores:
                unique_scores = len(set(overall_scores))
                st.write(f"**Score Variation:** {unique_scores} unique overall scores out of {len(overall_scores)} runs")
                if unique_scores == 1:
                    st.success("✅ Consistent scoring across runs")
                else:
                    st.warning(f"⚠️ Score variation detected — {unique_scores} different scores")
            
            # Length sensitivity
            lengths = [log.get("writing_length", 0) for log in logs]
            if lengths:
                avg_length = sum(lengths) / len(lengths)
                st.write(f"**Average Writing Length:** {avg_length:.0f} characters")
                st.write(f"**Length Range:** {min(lengths)} - {max(lengths)} characters")
        else:
            st.info("Need at least 2 logged runs for diagnostics.")


# --- Student-Facing Mode Helper Functions ---
def _format_rubric_for_copy(rubric_data: dict) -> str:
    """Format rubric as plain text for copying."""
    lines = []
    lines.append(rubric_data.get("rubric_name", "Rubric"))
    lines.append("=" * len(lines[0]))
    lines.append("")
    lines.append("Use this rubric to guide your writing and understand how your work will be evaluated.")
    lines.append("")
    
    criteria = rubric_data.get("criteria") or []
    levels = rubric_data.get("performance_levels") or []
    
    if not criteria or not levels:
        return "\n".join(lines) + "\n\nRubric structure incomplete."
    
    # Level headers
    level_names = [lev.get("name") or lev.get("id") for lev in levels]
    level_ids = [lev.get("id") or lev.get("name") for lev in levels]
    lines.append(" | ".join(level_names))
    lines.append("-" * (sum(len(n) for n in level_names) + 3 * (len(level_names) - 1)))
    lines.append("")
    
    # Criteria with descriptors
    for crit in criteria:
        lines.append("")
        lines.append(f"{crit.get('name', 'Criterion')}")
        if crit.get("description"):
            lines.append(f"  {crit.get('description')}")
        lines.append("")
        
        descriptors_dict = crit.get("descriptors") or {}
        if isinstance(descriptors_dict, dict):
            for level_id in level_ids:
                desc_text = descriptors_dict.get(level_id, "*No descriptor*")
                level_name = level_names[level_ids.index(level_id)]
                lines.append(f"  {level_name}: {desc_text}")
        elif isinstance(descriptors_dict, list):
            for i, level_name in enumerate(level_names):
                if i < len(descriptors_dict):
                    desc = descriptors_dict[i]
                    desc_text = desc.get("description", str(desc)) if isinstance(desc, dict) else str(desc)
                    lines.append(f"  {level_name}: {desc_text}")
                else:
                    lines.append(f"  {level_name}: *No descriptor*")
    
    return "\n".join(lines)


def _render_rubric_student_mode(rubric_data: dict):
    """Render rubric in student-friendly mode (simplified, rubric-faithful)."""
    st.subheader(rubric_data.get("rubric_name", "Rubric"))
    st.caption("Use this rubric to guide your writing and understand how your work will be evaluated.")
    
    # Copy button and text area
    rubric_text = _format_rubric_for_copy(rubric_data)
    col_copy1, col_copy2 = st.columns([1, 4])
    with col_copy1:
        copy_clicked = st.button("📋 Copy Rubric", key="copy_rubric_btn", type="primary")
    with col_copy2:
        st.caption("Click 'Copy Rubric' to copy the formatted rubric text to your clipboard.")
    
    if copy_clicked:
        # Use JavaScript to copy to clipboard
        escaped_text = json.dumps(rubric_text)
        components.html(
            f"""
            <script>
                navigator.clipboard.writeText({escaped_text}).then(function() {{
                    console.log('Copied to clipboard');
                }});
            </script>
            """,
            height=0,
        )
        st.success("✅ Copied to clipboard! You can now paste it anywhere (email, LMS, etc.).")
    
    st.text_area(
        "Rubric (formatted for copying)",
        value=rubric_text,
        height=400,
        key="rubric_copy_area",
        help="You can also manually select all text (Ctrl+A / Cmd+A) and copy (Ctrl+C / Cmd+C) to share with students."
    )
    
    st.divider()
    st.markdown("### Visual View")
    
    criteria = rubric_data.get("criteria") or []
    levels = rubric_data.get("performance_levels") or []
    
    if not criteria or not levels:
        st.warning("Rubric structure incomplete.")
        return
    
    # Show levels as columns
    level_names = [lev.get("name") or lev.get("id") for lev in levels]
    level_ids = [lev.get("id") or lev.get("name") for lev in levels]
    cols = st.columns(len(levels))
    for i, col in enumerate(cols):
        with col:
            st.markdown(f"**{level_names[i]}**")
    
    # Show criteria with descriptors
    for crit in criteria:
        st.markdown(f"### {crit.get('name', 'Criterion')}")
        if crit.get("description"):
            st.caption(crit.get("description"))
        
        crit_cols = st.columns(len(levels))
        descriptors_dict = crit.get("descriptors") or {}
        
        # Handle both dictionary format (level_id -> description) and list format
        if isinstance(descriptors_dict, dict):
            # Dictionary format: descriptors are keyed by level_id
            for i, col in enumerate(crit_cols):
                with col:
                    level_id = level_ids[i]
                    desc_text = descriptors_dict.get(level_id, "")
                    if desc_text:
                        st.write(desc_text)
                    else:
                        st.caption("*No descriptor*")
        elif isinstance(descriptors_dict, list):
            # List format: descriptors are in order
            for i, col in enumerate(crit_cols):
                with col:
                    if i < len(descriptors_dict):
                        desc = descriptors_dict[i]
                        if isinstance(desc, dict):
                            st.write(desc.get("description", ""))
                        else:
                            st.write(str(desc))
                    else:
                        st.caption("*No descriptor*")
        else:
            # Fallback: show empty cells
            for col in crit_cols:
                with col:
                    st.caption("*No descriptor*")


def _format_feedback_for_copy(fb: dict) -> str:
    """Format feedback as plain text for copying."""
    lines = []
    lines.append("Your Feedback")
    lines.append("=" * len(lines[0]))
    lines.append("")
    
    strengths = fb.get("strengths") or []
    if strengths:
        lines.append("✅ Strengths")
        for s in (strengths if isinstance(strengths, list) else [strengths]):
            lines.append(f"  • {s}")
        lines.append("")
    
    next_steps = fb.get("next_steps") or []
    if next_steps:
        lines.append("🎯 Next Steps")
        for i, step in enumerate((next_steps if isinstance(next_steps, list) else [next_steps]), 1):
            lines.append(f"  {i}. {step}")
        lines.append("")
    
    revision = fb.get("revision_suggestions") or []
    if revision:
        lines.append("📝 Revision Suggestions")
        for r in (revision if isinstance(revision, list) else [revision]):
            lines.append(f"  • {r}")
        lines.append("")
    
    return "\n".join(lines)


def _render_feedback_student_mode(fb: dict, sample_num: int = 1):
    """Render feedback in student-friendly mode (simplified, actionable)."""
    st.subheader(f"Your Feedback — Sample {sample_num}")
    
    # Copy button and text area
    feedback_text = _format_feedback_for_copy(fb)
    col_copy1, col_copy2 = st.columns([1, 4])
    with col_copy1:
        copy_clicked = st.button("📋 Copy Feedback", key=f"copy_feedback_btn_{sample_num}", type="primary")
    with col_copy2:
        st.caption("Click 'Copy Feedback' to copy the formatted feedback text to your clipboard.")
    
    if copy_clicked:
        # Use JavaScript to copy to clipboard
        escaped_text = json.dumps(feedback_text)
        components.html(
            f"""
            <script>
                navigator.clipboard.writeText({escaped_text}).then(function() {{
                    console.log('Copied to clipboard');
                }});
            </script>
            """,
            height=0,
        )
        st.success("✅ Copied to clipboard! You can now paste it anywhere (email, LMS, etc.).")
    
    st.text_area(
        f"Feedback (formatted for copying)",
        value=feedback_text,
        height=300,
        key=f"feedback_copy_area_{sample_num}",
        help="You can also manually select all text (Ctrl+A / Cmd+A) and copy (Ctrl+C / Cmd+C) to share with students."
    )
    
    st.divider()
    st.markdown("### Visual View")
    
    strengths = fb.get("strengths") or []
    if strengths:
        st.markdown("### ✅ Strengths")
        for s in (strengths if isinstance(strengths, list) else [strengths]):
            st.markdown(f"- {s}")
    
    next_steps = fb.get("next_steps") or []
    if next_steps:
        st.markdown("### 🎯 Next Steps")
        for i, step in enumerate((next_steps if isinstance(next_steps, list) else [next_steps]), 1):
            st.markdown(f"{i}. {step}")
    
    revision = fb.get("revision_suggestions") or []
    if revision:
        st.markdown("### 📝 Revision Suggestions")
        for r in (revision if isinstance(revision, list) else [revision]):
            st.markdown(f"- {r}")


# --- Main ---
def main():
    st.title("Assessment Literacy Lab")
    st.caption("AI-supported rubric design, writing samples, and feedback practice.")
    
    # Student-Facing Mode toggle
    student_mode = st.sidebar.checkbox("🎓 Student-Facing Mode", value=st.session_state.get("student_mode", False))
    st.session_state["student_mode"] = student_mode
    if student_mode:
        st.sidebar.info("**Student Mode Active**\n\nSimplified, student-friendly view. Teacher-only features are hidden.")
    
    try:
        get_openai_client()
    except ValueError as e:
        st.error(str(e))
        st.info("Copy `.env.example` to `.env` and set `OPENAI_API_KEY` and optionally `OPENAI_MODEL` (default: gpt-5.2).")
        return

    # Show different tabs based on mode
    if student_mode:
        # Simplified tabs for students
        tab_student_rubric, tab_student_feedback = st.tabs([
            "📋 Rubric",
            "💬 My Feedback",
        ])
        with tab_student_rubric:
            rubric_data = st.session_state.get("selected_rubric_data")
            if rubric_data:
                _render_rubric_student_mode(rubric_data)
            else:
                st.info("Select a rubric in Teacher Mode first.")
        with tab_student_feedback:
            feedback_outputs = st.session_state.get("feedback_outputs") or []
            if feedback_outputs:
                for i, fb in enumerate(feedback_outputs):
                    if fb:
                        _render_feedback_student_mode(fb, sample_num=i+1)
                        if i < len(feedback_outputs) - 1:
                            st.divider()
            else:
                st.info("No feedback available yet.")
    else:
        # Full teacher tabs
        tab_a, tab_b, tab_c, tab_d, tab_e, tab_f, tab_g, tab_h = st.tabs([
            "A — Rubric Library",
            "B — Create Your Own Rubric",
            "C — Rubric Upload Workflow",
            "D — Training Lab",
            "E — Teacher Coach",
            "F — Comparison View",
            "G — Exemplar Bank",
            "H — Quality & Consistency",
        ])
        with tab_a:
            tab_rubric_library()
        with tab_b:
            tab_create_rubric()
        with tab_c:
            tab_upload_workflow()
        with tab_d:
            tab_training_lab()
        with tab_e:
            tab_coach()
        with tab_f:
            tab_comparison()
        with tab_g:
            tab_exemplar_bank()
        with tab_h:
            tab_quality_dashboard()


if __name__ == "__main__":
    main()
