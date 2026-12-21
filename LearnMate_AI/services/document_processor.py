"""Document ingestion and text extraction for PDF, DOCX, and TXT files."""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from utils.helpers import count_words
from utils.validators import validate_uploaded_file


class DocumentProcessingError(Exception):
    """Raised when an uploaded study document cannot be processed."""


@dataclass
class ProcessedDocument:
    """Structured result returned after extracting text from an uploaded file."""

    filename: str
    file_type: str
    file_size_bytes: int
    extracted_text: str
    page_count: int
    word_count: int
    char_count: int
    line_count: int
    warnings: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


def extract_text_from_pdf(file_bytes: bytes) -> tuple[str, int, list[str], dict[str, Any]]:
    """Extract text page-by-page from a PDF using PyMuPDF (fitz)."""
    try:
        import fitz  # PyMuPDF
    except ImportError as exc:
        raise DocumentProcessingError(
            "PyMuPDF (fitz) is not installed. Run `pip install PyMuPDF` to process PDF files."
        ) from exc

    warnings: list[str] = []
    try:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        raise DocumentProcessingError(
            "Could not open this PDF file. It may be corrupted, incomplete, or password-protected."
        ) from exc

    try:
        if doc.is_encrypted:
            raise DocumentProcessingError(
                "This PDF is password-protected. Please upload an unlocked PDF."
            )

        page_count = len(doc)
        if page_count == 0:
            raise DocumentProcessingError("This PDF contains no pages.")

        page_blocks: list[str] = []
        pages_with_text = 0
        total_chars = 0

        for idx, page in enumerate(doc, start=1):
            text = (page.get_text("text") or "").strip()
            if text:
                pages_with_text += 1
                total_chars += len(text)
                page_blocks.append(f"[Page {idx}]\n{text}")

        avg_chars_per_page = total_chars / max(page_count, 1)
        if total_chars == 0 or (pages_with_text == 0):
            raise DocumentProcessingError(
                "No selectable text was found in this PDF. It appears to be a scanned or image-only PDF. "
                "OCR (Optical Character Recognition) may be required before uploading it to LearnMate AI."
            )
        if avg_chars_per_page < 25 and page_count >= 1:
            warnings.append(
                "Very little selectable text was detected on some pages. "
                "If this document contains scanned images, OCR may be required for complete extraction."
            )

        empty_pages = page_count - pages_with_text
        if empty_pages > 0:
            warnings.append(
                f"{empty_pages} of {page_count} page(s) contained no extractable text (possibly images or scanned pages)."
            )

        raw_meta = doc.metadata or {}
        metadata = {
            "pdf_title": str(raw_meta.get("title") or "").strip(),
            "pdf_author": str(raw_meta.get("author") or "").strip(),
            "pages_with_text": pages_with_text,
            "extraction_engine": "PyMuPDF",
        }
        return "\n\n".join(page_blocks), page_count, warnings, metadata
    finally:
        doc.close()


def extract_text_from_docx(file_bytes: bytes) -> tuple[str, int, list[str], dict[str, Any]]:
    """Extract paragraph and table text from a DOCX file using python-docx."""
    try:
        from docx import Document
    except ImportError as exc:
        raise DocumentProcessingError(
            "python-docx is not installed. Run `pip install python-docx` to process DOCX files."
        ) from exc

    warnings: list[str] = []
    try:
        document = Document(io.BytesIO(file_bytes))
    except Exception as exc:
        raise DocumentProcessingError(
            "Could not open this DOCX file. Please ensure it is a valid Word (.docx) document."
        ) from exc

    sections: list[str] = []
    heading_count = 0
    for para in document.paragraphs:
        text = (para.text or "").strip()
        if not text:
            continue
        style_name = (para.style.name if para.style else "") or ""
        if "heading" in style_name.lower():
            heading_count += 1
            sections.append(f"## {text}")
        else:
            sections.append(text)

    # Also extract table contents cleanly
    table_rows_added = 0
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
            if any(cells):
                sections.append(" | ".join(cells))
                table_rows_added += 1

    full_text = "\n\n".join(sections).strip()
    if not full_text:
        raise DocumentProcessingError(
            "This DOCX file appears to contain no readable text. Please upload a document with study notes."
        )

    estimated_pages = max(1, (count_words(full_text) + 299) // 300)
    metadata = {
        "paragraphs": len(document.paragraphs),
        "headings_detected": heading_count,
        "table_rows_extracted": table_rows_added,
        "extraction_engine": "python-docx",
    }
    return full_text, estimated_pages, warnings, metadata


def extract_text_from_txt(file_bytes: bytes) -> tuple[str, int, list[str], dict[str, Any]]:
    """Decode TXT bytes using UTF-8 with graceful legacy encoding fallbacks."""
    warnings: list[str] = []
    decoded_text: str | None = None
    used_encoding = "utf-8"

    for encoding in ("utf-8", "utf-8-sig", "cp1252", "latin-1"):
        try:
            decoded_text = file_bytes.decode(encoding)
            used_encoding = encoding
            break
        except UnicodeDecodeError:
            continue

    if decoded_text is None:
        decoded_text = file_bytes.decode("utf-8", errors="replace")
        used_encoding = "utf-8 (with replacement)"
        warnings.append("Some unusual characters could not be decoded cleanly and were replaced.")

    if used_encoding not in ("utf-8", "utf-8-sig"):
        warnings.append(f"File was decoded using fallback encoding ({used_encoding}).")

    cleaned = decoded_text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not cleaned:
        raise DocumentProcessingError(
            "This TXT file is empty or contains only whitespace. Please upload a file with study notes."
        )

    estimated_pages = max(1, (count_words(cleaned) + 299) // 300)
    metadata = {
        "encoding_used": used_encoding,
        "extraction_engine": "Python text decoder",
    }
    return cleaned, estimated_pages, warnings, metadata


def process_uploaded_file(filename: str, file_bytes: bytes) -> ProcessedDocument:
    """Validate and extract text & statistics from an uploaded PDF, DOCX, or TXT file."""
    size_bytes = len(file_bytes or b"")
    is_valid, error_msg = validate_uploaded_file(filename, size_bytes)
    if not is_valid:
        raise DocumentProcessingError(error_msg)

    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        text, page_count, warnings, metadata = extract_text_from_pdf(file_bytes)
    elif ext == ".docx":
        text, page_count, warnings, metadata = extract_text_from_docx(file_bytes)
    elif ext == ".txt":
        text, page_count, warnings, metadata = extract_text_from_txt(file_bytes)
    else:
        raise DocumentProcessingError(f"Unsupported file type: {ext}")

    text = text.strip()
    if not text:
        raise DocumentProcessingError("Extracted text is empty. Nothing could be saved from this document.")

    word_count = count_words(text)
    char_count = len(text)
    line_count = len(text.splitlines())

    return ProcessedDocument(
        filename=Path(filename).name,
        file_type=ext.lstrip("."),
        file_size_bytes=size_bytes,
        extracted_text=text,
        page_count=page_count,
        word_count=word_count,
        char_count=char_count,
        line_count=line_count,
        warnings=warnings,
        metadata=metadata,
    )
