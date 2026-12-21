"""Input and output validation utilities for LearnMate AI."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt"}
DEFAULT_MAX_UPLOAD_MB = 20


def get_max_upload_bytes() -> int:
    """Read maximum allowed file upload size in bytes from env."""
    raw = os.getenv("MAX_UPLOAD_SIZE_MB", str(DEFAULT_MAX_UPLOAD_MB)).strip()
    try:
        mb = max(1, int(raw))
    except ValueError:
        mb = DEFAULT_MAX_UPLOAD_MB
    return mb * 1024 * 1024


def validate_uploaded_file(filename: str, size_bytes: int) -> tuple[bool, str]:
    """Validate uploaded file extension and size."""
    if not filename or not filename.strip():
        return False, "Invalid filename. Please select a valid study note file."

    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        allowed = ", ".join(sorted(e.upper().lstrip(".") for e in SUPPORTED_EXTENSIONS))
        return (
            False,
            f"Unsupported file format '{ext or 'unknown'}'. Please upload a {allowed} file.",
        )

    if size_bytes <= 0:
        return False, "The uploaded file is empty (0 bytes). Please upload a file with content."

    max_bytes = get_max_upload_bytes()
    if size_bytes > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        return (
            False,
            f"File is too large ({size_bytes / (1024 * 1024):.1f} MB). "
            f"Maximum allowed size is {max_mb} MB.",
        )

    return True, ""


def validate_quiz_payload(
    payload: Any,
    question_type: str,
    expected_count: int | None = None,
) -> tuple[bool, list[dict[str, Any]], str]:
    """Validate structured quiz JSON returned by Gemini.

    Returns (is_valid, normalized_questions, error_message).
    """
    raw_questions: Any = None
    if isinstance(payload, dict):
        raw_questions = payload.get("questions")
    elif isinstance(payload, list):
        raw_questions = payload

    if not isinstance(raw_questions, list) or not raw_questions:
        return False, [], "Quiz output did not contain a valid list of questions."

    normalized: list[dict[str, Any]] = []
    is_mcq = "multiple" in question_type.lower() or "mcq" in question_type.lower()
    is_tf = "true" in question_type.lower() or "false" in question_type.lower()

    for idx, item in enumerate(raw_questions, start=1):
        if not isinstance(item, dict):
            return False, [], f"Question {idx} is not a valid JSON object."

        question_text = str(item.get("question", "")).strip()
        correct_answer = str(item.get("correct_answer", "")).strip()
        explanation = str(item.get("explanation", "")).strip()
        concept = str(item.get("concept", "")).strip() or f"Concept {idx}"
        page_ref = str(item.get("page_reference", "")).strip()

        if not question_text:
            return False, [], f"Question {idx} is missing question text."
        if not correct_answer:
            return False, [], f"Question {idx} is missing the correct answer."
        if not explanation:
            explanation = "Review the corresponding section in your uploaded notes."

        options: list[str] = []
        if is_mcq:
            raw_opts = item.get("options")
            if not isinstance(raw_opts, list) or len(raw_opts) != 4:
                return False, [], f"MCQ Question {idx} must have exactly 4 options."
            options = [str(opt).strip() for opt in raw_opts]
            if any(not opt for opt in options):
                return False, [], f"MCQ Question {idx} contains an empty option."
            if len({opt.lower() for opt in options}) < 4:
                return False, [], f"MCQ Question {idx} contains duplicate options."

            # Resolve answer letter (A/B/C/D) or exact option match
            if correct_answer.upper() in {"A", "B", "C", "D"} and correct_answer not in options:
                letter_idx = ord(correct_answer.upper()) - ord("A")
                correct_answer = options[letter_idx]
            else:
                matched = next((o for o in options if o.lower() == correct_answer.lower()), None)
                if matched is None:
                    # Try prefix stripping like "A) foo"
                    matched = next(
                        (o for o in options if correct_answer.lower() in o.lower() or o.lower() in correct_answer.lower()),
                        None,
                    )
                if matched is None:
                    return False, [], f"MCQ Question {idx}'s correct answer does not match any of its 4 options."
                correct_answer = matched

        elif is_tf:
            options = ["True", "False"]
            norm = correct_answer.lower()
            if norm in {"true", "t", "yes", "1"}:
                correct_answer = "True"
            elif norm in {"false", "f", "no", "0"}:
                correct_answer = "False"
            else:
                return False, [], f"True/False Question {idx} has an invalid answer '{correct_answer}'."

        key_points = item.get("key_points", [])
        if isinstance(key_points, str):
            key_points = [p.strip() for p in key_points.split(",") if p.strip()]
        elif not isinstance(key_points, list):
            key_points = []
        else:
            key_points = [str(p).strip() for p in key_points if str(p).strip()]

        normalized.append(
            {
                "id": idx,
                "question": question_text,
                "options": options,
                "correct_answer": correct_answer,
                "explanation": explanation,
                "concept": concept,
                "page_reference": page_ref,
                "key_points": key_points,
            }
        )

    if expected_count is not None and len(normalized) < 1:
        return False, [], "No valid questions were produced."

    return True, normalized, ""
