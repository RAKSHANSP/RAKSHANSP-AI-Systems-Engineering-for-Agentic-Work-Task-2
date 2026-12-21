"""General helper functions for LearnMate AI."""

from __future__ import annotations

import hashlib
import re
from typing import Iterable


def format_bytes(size_bytes: int) -> str:
    """Format a byte count into a human-readable string."""
    size = float(max(size_bytes, 0))
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024.0 or unit == "GB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024.0
    return f"{size:.1f} GB"


def count_words(text: str) -> int:
    """Count words in a string."""
    return len(re.findall(r"\b\w+\b", text or ""))


def truncate_text(text: str, max_chars: int = 240) -> str:
    """Safely truncate text with an ellipsis."""
    cleaned = (text or "").strip()
    if len(cleaned) <= max_chars:
        return cleaned
    return cleaned[: max_chars - 3].rstrip() + "..."


def make_cache_key(*parts: object) -> str:
    """Create a deterministic SHA-256 cache key from arbitrary parts."""
    digest = hashlib.sha256()
    for part in parts:
        digest.update(str(part).encode("utf-8", errors="ignore"))
        digest.update(b"\x1f")
    return digest.hexdigest()


def extract_page_numbers(text: str) -> list[int]:
    """Extract sorted unique page numbers from [Page N] markers in text."""
    matches = re.findall(r"\[Page\s+(\d+)\]", text or "")
    pages = sorted({int(m) for m in matches})
    return pages


def format_page_reference(pages: Iterable[int]) -> str:
    """Format page numbers like 'Page 2' or 'Pages 2, 4, 5'."""
    unique = sorted({int(p) for p in pages if int(p) > 0})
    if not unique:
        return "Document Notes"
    if len(unique) == 1:
        return f"Page {unique[0]}"
    if len(unique) <= 5:
        return "Pages " + ", ".join(str(p) for p in unique)
    return f"Pages {unique[0]}–{unique[-1]}"


def status_label(status: str) -> str:
    """Convert internal topic status codes to friendly display labels."""
    mapping = {
        "not_started": "Not Started",
        "in_progress": "In Progress",
        "needs_revision": "Needs Revision",
        "understood": "Understood",
        "pending": "Pending Review",
        "approved": "Approved",
        "rejected": "Rejected",
    }
    return mapping.get(status, status.replace("_", " ").title())


def strip_markdown_code_fence(text: str) -> str:
    """Remove outer ```json ... ``` or ``` ... ``` fences from model responses."""
    cleaned = (text or "").strip()
    match = re.match(r"^```(?:json|JSON)?\s*\n(.*?)\n```$", cleaned, flags=re.DOTALL)
    if match:
        return match.group(1).strip()
    return cleaned
