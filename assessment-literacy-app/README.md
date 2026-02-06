# Assessment Literacy Lab

A Python + Streamlit web application for **higher education** assessment literacy, rubric design, and feedback practice. Uses **GPT-5.2** for all AI features (rubric creation, writing generation, scoring, feedback, coach) and **OpenAI Vision** for PDF OCR.

## Features

**Phase 1 (Core):**
- **Tab A — Rubric Library**: Browse 25+ built-in higher-ed rubrics and custom rubrics; preview, use, duplicate, rename, delete (custom only).
- **Tab B — Create Your Own Rubric**: Build from scratch, paste text, or upload file; AI draft, validate (linter), improve, save.
- **Tab C — Rubric Upload Workflow**: Upload PDF/DOCX/TXT/Images (PNG, JPG, JPEG) → extract text (PDF/Images via OpenAI Vision OCR) → edit → structure with GPT-5.2 → edit table → validate → save.
- **Tab D — Training Lab**: Select rubric, set task and context, generate writing samples, score with evidence, generate AfL feedback; Teacher Training Mode (self-score then reveal model).
- **Tab E — Teacher Coach**: Q&A with context from selected rubric, task, and (optionally) writing samples and scoring/feedback.

**Phase 2A (Calibration & Instruction Planning):**
- **Boundary Pair Generation**: Generate calibration pairs (high lower level + low higher level) for rubric calibration practice.
- **Tab F — Comparison View**: Side-by-side comparison of multiple samples with scoring, evidence, and moderation prompts; export calibration packets (Teacher/Facilitator).
- **Structured Coach Tools**: Explain Score Decision, One Level Up Plan, Mini-Lesson Builder, Feedback Sentence Starters, Calibration Discussion Prompts.

## Requirements

- Python 3.10+
- OpenAI API key with access to **GPT-5.2**
- For PDF OCR: PDFs are processed with **OpenAI Vision** (no local OCR required). For best results with scanned PDFs, ensure the PDF is converted to images (e.g. via `pdf2image`); install `poppler` if you use `pdf2image` for multi-page PDFs.

## Setup

1. **Clone or copy the project** into a folder.

2. **Create a virtual environment** (recommended):
   ```bash
   cd assessment-literacy-app
   python3 -m venv .venv
   source .venv/bin/activate   # Windows: .venv\Scripts\activate
   ```

3. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure API key** (required):
   - Copy `.env.example` to `.env`:
     ```bash
     cp .env.example .env
     ```
   - Edit `.env` and set your OpenAI API key and model:
     ```
     OPENAI_API_KEY=your_key_here
     OPENAI_MODEL=gpt-5.2
     ```
   - **Do not commit `.env`**; it is listed in `.gitignore`.

5. **Run the app**:
   ```bash
   streamlit run app.py
   ```
   Open the URL shown in the terminal (e.g. http://localhost:8501).

**Keeping the project folder tidy:** `__pycache__/` is in `.gitignore` and the app sets `PYTHONDONTWRITEBYTECODE=1` so Python won’t create new bytecode folders when you run it. To remove any existing `__pycache__` dirs:  
`find . -type d -name __pycache__ -exec rm -rf {} +` (run from the project root).

## Project structure

- `app.py` — Streamlit multi-tab UI (Rubric Library, Create Rubric, Upload Workflow, Training Lab, Teacher Coach)
- `rubric_engine.py` — Rubric creation, structuring, improvement (theory-grounded)
- `rubric_theory.py` — Theoretical anchors (Sadler, Brookhart, Dawson, Jonsson & Svingby, Popham) and internal validation
- `rubric_linter.py` — Validation, quality checks, and internal validation (observability, progression, reliability)
- `generation_engine.py` — Writing sample generation
- `assessment_engine.py` — Scoring with evidence
- `feedback_engine.py` — AfL feedback
- `coach_engine.py` — Teacher Q&A (theory-aware)
- `coach_tools.py` — Structured coach tools (Phase 2A)
- `comparison_engine.py` — Comparison view and moderation prompts (Phase 2A)
- `calibration_export.py` — Calibration packet export (DOCX) (Phase 2A)
- `phase2_schemas.py` — Phase 2 data schemas (boundary pairs, exemplars, analytics)
- `ocr_engine.py` — PDF/Images (OpenAI Vision OCR), DOCX (python-docx), TXT
- `storage_engine.py` — Built-in and custom rubric storage (JSON)
- `utils.py` — Config, PII scrubber, logging
- `rubrics/built_in/` — 25+ built-in higher-ed rubrics (discipline-aligned level names)
- `rubrics/custom/` — Custom rubrics (persist across restarts)

## Security and privacy

- API key is read from environment variables only (`.env`); never hardcode keys.
- Upload warning is shown for personal student data; do not upload documents with real student names.
- Basic PII scrubber is available in `utils.scrub_pii`; no permanent storage of student names.

## Optional export

- Writing samples can be exported as text from the Training Lab.
- Rubric JSON can be saved from the library or create/upload flows.

## Demo

1. Open **Rubric Library** and select a built-in rubric (e.g. "Research Paper — College / Higher Ed").
2. Click **Use this rubric**, then go to **Training Lab**.
3. Enter a task prompt (e.g. "Write an argument for or against a given policy") and click **Generate writing sample(s)**.
4. Click **Score writing**, then **Generate feedback** to see evidence-based scoring and AfL feedback.
5. In **Teacher Coach**, ask a question (e.g. "How can I use this rubric for calibration?") to get grounded guidance.

Acceptance criteria covered: built-in and custom rubrics, upload with OpenAI OCR, writing generation, evidence-based scoring, AfL feedback, Teacher Training Mode, Coach, linter, persistence, and all AI calls use GPT-5.2.
