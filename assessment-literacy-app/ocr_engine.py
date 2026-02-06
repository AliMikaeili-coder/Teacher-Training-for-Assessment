"""
OCR engine: PDF via OpenAI Vision (required for scanned/image/mixed PDFs).
Images (PNG, JPG, JPEG) via OpenAI Vision OCR.
DOCX via python-docx, TXT direct read. Extracted text shown for editing before structuring.
"""
import base64
from pathlib import Path
from typing import BinaryIO

from openai import OpenAI

from utils import get_openai_client, OPENAI_MODEL


def extract_from_txt(path: Path | str) -> str:
    """Read plain text file."""
    path = Path(path)
    return path.read_text(encoding="utf-8", errors="replace")


def extract_from_docx(path: Path | str) -> str:
    """Extract text from DOCX using python-docx."""
    from docx import Document
    path = Path(path)
    doc = Document(path)
    return "\n".join(p.text for p in doc.paragraphs)


def pdf_to_images(path: Path) -> list[bytes]:
    """Convert PDF pages to PNG bytes for Vision API. Returns [] if pdf2image unavailable."""
    try:
        import pdf2image
        images = pdf2image.convert_from_path(path, dpi=150)
    except Exception:
        return []
    out = []
    try:
        import io
        for img in images:
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            out.append(buf.getvalue())
    except Exception:
        pass
    return out


def extract_from_pdf_pypdf(path: Path) -> str:
    """Extract text from PDF using PyPDF2 (digital PDFs with embedded text)."""
    try:
        from PyPDF2 import PdfReader
        reader = PdfReader(path)
        parts = []
        for p in reader.pages:
            t = p.extract_text()
            if t:
                parts.append(t)
        return "\n\n".join(parts) if parts else ""
    except Exception:
        return ""


def extract_from_pdf_openai_vision(path: Path | str) -> str:
    """
    Extract text from PDF using OpenAI Vision (required for scanned/image/mixed PDFs).
    """
    path = Path(path)
    client = get_openai_client()
    images = pdf_to_images(path)
    if not images:
        # Alternative: send PDF as base64 image if API supports file upload
        # OpenAI Vision accepts image URLs or base64. Try uploading PDF as file and use vision.
        # Actually for PDF we need to convert to images. If pdf2image not available, read bytes and try one-page assumption.
        try:
            from pypdf import PdfReader
            reader = PdfReader(path)
            # Last resort: use first page as image if we can render, else return placeholder
            images = pdf_to_images(path)
        except Exception:
            pass
    if not images:
        # Fallback: digital PDF with embedded text (PyPDF2)
        text = extract_from_pdf_pypdf(path)
        if text.strip():
            return text
        return "[PDF could not be converted to images. For scanned PDFs, install pdf2image and poppler. This PDF may have no extractable text.]"

    all_text = []
    for page_num, img_bytes in enumerate(images):
        b64 = base64.standard_b64encode(img_bytes).decode("ascii")
        response = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": "Extract all text from this image exactly as it appears. Preserve structure (tables, lists, headings) using newlines and spacing. Output only the extracted text, no commentary.",
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{b64}"},
                        },
                    ],
                }
            ],
            max_completion_tokens=4096,
        )
        part = (response.choices[0].message.content or "").strip()
        if part:
            all_text.append(f"--- Page {page_num + 1} ---\n{part}")
    return "\n\n".join(all_text) if all_text else ""


def extract_from_image_openai_vision(path: Path | str) -> str:
    """
    Extract text from image (PNG, JPG, JPEG) using OpenAI Vision OCR.
    """
    path = Path(path)
    client = get_openai_client()
    # Read image bytes
    img_bytes = path.read_bytes()
    b64 = base64.standard_b64encode(img_bytes).decode("ascii")
    
    # Determine image format from extension
    ext = path.suffix.lower()
    mime_type = "image/png"
    if ext in [".jpg", ".jpeg"]:
        mime_type = "image/jpeg"
    elif ext == ".png":
        mime_type = "image/png"
    
    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": "Extract all text from this image exactly as it appears. Preserve structure (tables, lists, headings) using newlines and spacing. Output only the extracted text, no commentary.",
                    },
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime_type};base64,{b64}"},
                    },
                ],
            }
        ],
        max_completion_tokens=4096,
    )
    return (response.choices[0].message.content or "").strip()


def extract_text(file_path: str | Path, filename: str | None = None) -> str:
    """
    Dispatch by extension: TXT direct, DOCX python-docx, PDF OpenAI Vision, Images OpenAI Vision.
    Returns extracted text for preview/editing before rubric structuring.
    """
    path = Path(file_path)
    name = (filename or path.name).lower()
    if name.endswith(".txt"):
        return extract_from_txt(path)
    if name.endswith(".docx"):
        return extract_from_docx(path)
    if name.endswith(".pdf"):
        return extract_from_pdf_openai_vision(path)
    # Image formats
    if name.endswith((".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")):
        return extract_from_image_openai_vision(path)
    # Default: try text
    return extract_from_txt(path)
