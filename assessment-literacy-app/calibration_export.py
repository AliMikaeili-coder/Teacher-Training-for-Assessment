"""
Calibration packet export: Teacher Packet (no answers) and Facilitator Packet (with answers).
Exports to DOCX format.
"""
from pathlib import Path
from typing import Any
from datetime import datetime

try:
    from docx import Document
    from docx.shared import Inches, Pt
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False


def export_calibration_packet(
    rubric_data: dict,
    task_prompt: str,
    samples: list[dict],  # [{text, label, scoring?, feedback?}]
    packet_type: str,  # "teacher" or "facilitator"
    output_path: str | None = None,
) -> bytes:
    """
    Export calibration packet as DOCX.
    Returns bytes of DOCX file.
    """
    if not DOCX_AVAILABLE:
        raise ImportError("python-docx required for calibration packet export. Install: pip install python-docx")
    
    doc = Document()
    
    # Title
    title = doc.add_heading("Rubric Calibration Packet", 0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph(f"Packet Type: {packet_type.title()}")
    doc.add_paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    doc.add_paragraph("")
    
    # Task prompt
    doc.add_heading("Task Prompt", level=1)
    doc.add_paragraph(task_prompt)
    doc.add_paragraph("")
    
    # Rubric summary
    doc.add_heading("Rubric Summary", level=1)
    doc.add_paragraph(f"Rubric: {rubric_data.get('rubric_name', 'Unknown')}")
    levels = rubric_data.get("performance_levels") or []
    doc.add_paragraph(f"Levels: {', '.join([lev.get('name') or lev.get('id') for lev in levels])}")
    doc.add_paragraph("")
    
    # Samples
    doc.add_heading("Writing Samples", level=1)
    for i, sample in enumerate(samples):
        label = sample.get("label", f"Sample {chr(65+i)}")
        doc.add_heading(f"{label}", level=2)
        doc.add_paragraph(sample.get("text", ""))
        doc.add_paragraph("")
    
    # Scoring table (blank for teacher, filled for facilitator)
    doc.add_heading("Scoring Table", level=1)
    criteria = rubric_data.get("criteria") or []
    levels = rubric_data.get("performance_levels") or []
    
    # Create table
    table = doc.add_table(rows=len(criteria) + 1, cols=len(levels) + 1)
    table.style = "Light Grid Accent 1"
    
    # Header row
    header_cells = table.rows[0].cells
    header_cells[0].text = "Criterion"
    for j, lev in enumerate(levels):
        header_cells[j + 1].text = lev.get("name") or lev.get("id")
    
    # Criteria rows
    for i, cr in enumerate(criteria):
        row = table.rows[i + 1]
        row.cells[0].text = cr.get("name") or cr.get("id")
        for j, lev in enumerate(levels):
            lev_id = lev.get("id") or lev.get("name")
            if packet_type == "facilitator" and i < len(samples):
                # Fill with scoring if available
                sample_scoring = samples[i].get("scoring")
                if sample_scoring:
                    per_crit = sample_scoring.get("per_criterion") or []
                    for pc in per_crit:
                        if pc.get("criterion_id") == cr.get("id") or pc.get("criterion_id") == cr.get("name"):
                            if pc.get("level") == lev_id:
                                row.cells[j + 1].text = "✓"
                                break
            else:
                row.cells[j + 1].text = ""  # Blank for teacher
    
    doc.add_paragraph("")
    
    # Teacher notes section
    doc.add_heading("Notes", level=1)
    doc.add_paragraph("Use this space for your scoring notes and observations:")
    doc.add_paragraph("")
    doc.add_paragraph("_" * 50)
    doc.add_paragraph("")
    
    # Facilitator-only sections
    if packet_type == "facilitator":
        doc.add_page_break()
        doc.add_heading("Answer Key & Discussion Guide", level=1)
        
        # Scoring results
        for i, sample in enumerate(samples):
            label = sample.get("label", f"Sample {chr(65+i)}")
            doc.add_heading(f"{label} — Scoring", level=2)
            scoring = sample.get("scoring")
            if scoring:
                doc.add_paragraph(f"Overall Level: {scoring.get('overall_level', 'N/A')}")
                doc.add_paragraph("")
                per_crit = scoring.get("per_criterion") or []
                for pc in per_crit:
                    doc.add_paragraph(f"**{pc.get('criterion_id')}**: {pc.get('level')}")
                    if pc.get("rationale"):
                        doc.add_paragraph(f"Rationale: {pc.get('rationale')}")
                    if pc.get("evidence_quotes"):
                        doc.add_paragraph(f"Evidence: {', '.join(pc.get('evidence_quotes', []))}")
                    doc.add_paragraph("")
        
        # Moderation prompts
        prompts = sample.get("moderation_prompts", [])
        if prompts:
            doc.add_heading("Suggested Moderation Prompts", level=2)
            for p in prompts:
                doc.add_paragraph(f"• {p}", style="List Bullet")
            doc.add_paragraph("")
    
    # Save to bytes
    if output_path:
        doc.save(output_path)
        return Path(output_path).read_bytes()
    else:
        import io
        buffer = io.BytesIO()
        doc.save(buffer)
        return buffer.getvalue()
