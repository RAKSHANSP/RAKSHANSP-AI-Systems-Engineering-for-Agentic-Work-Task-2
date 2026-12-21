"""Topic and heading extraction from uploaded study notes."""

from __future__ import annotations

import re
from typing import Any

from database import db
from prompts.prompt_templates import build_topic_extraction_prompt
from services.context_retriever import build_document_overview_excerpt, retrieve_relevant_context
from services.gemini_service import GeminiServiceError, generate_json, is_api_configured
from utils.helpers import extract_page_numbers, format_page_reference, truncate_text


def extract_topics_heuristic(document_text: str, max_topics: int = 12) -> list[dict[str, str]]:
    """Locally detect headings/sections when AI extraction is unavailable."""
    lines = (document_text or "").splitlines()
    topics: list[dict[str, str]] = []
    seen: set[str] = set()
    current_page = 1

    heading_patterns = [
        re.compile(r"^#{1,3}\s+(.+)$"),  # Markdown headings
        re.compile(r"^\d+(?:\.\d+)*[.)]\s+([A-Z][^\n:]{3,80})$"),  # Numbered headings
        re.compile(r"^(?:UNIT|CHAPTER|MODULE|SECTION|TOPIC)\s+[\w\d.]+[:\-–]\s*(.+)$", re.IGNORECASE),
    ]

    for idx, raw_line in enumerate(lines):
        line = raw_line.strip()
        if not line:
            continue
        page_nums = extract_page_numbers(line)
        if page_nums:
            current_page = page_nums[-1]
            continue

        candidate = ""
        for pattern in heading_patterns:
            match = pattern.match(line)
            if match:
                candidate = match.group(1).strip()
                break

        # Also recognize short ALL-CAPS headings
        if not candidate and 4 <= len(line) <= 65 and line.isupper() and any(c.isalpha() for c in line):
            candidate = line.title()

        # Or short colon-ended section headers
        if not candidate and line.endswith(":") and 4 <= len(line) <= 60 and len(line.split()) <= 7:
            candidate = line[:-1].strip()

        if candidate:
            norm = candidate.lower()
            if norm in seen or len(candidate) < 3:
                continue
            seen.add(norm)
            snippet_lines = []
            for follow in lines[idx + 1 : idx + 6]:
                f_clean = follow.strip()
                if f_clean and not f_clean.startswith("[Page "):
                    snippet_lines.append(f_clean)
                if len(" ".join(snippet_lines)) > 160:
                    break
            snippet = truncate_text(" ".join(snippet_lines), 180)
            topics.append(
                {
                    "topic_name": candidate[:120],
                    "summary_snippet": snippet or "Extracted from document heading.",
                    "page_reference": f"Page {current_page}",
                }
            )
            if len(topics) >= max_topics:
                break

    # Fallback if document has plain paragraphs without explicit headings
    if not topics and document_text.strip():
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", document_text) if len(p.strip()) > 40]
        for idx, para in enumerate(paragraphs[: min(5, max_topics)], start=1):
            clean_para = re.sub(r"\[Page\s+\d+\]\s*", "", para).strip()
            first_words = " ".join(clean_para.split()[:6]).rstrip(".,;:")
            topics.append(
                {
                    "topic_name": first_words or f"Section {idx}",
                    "summary_snippet": truncate_text(clean_para, 180),
                    "page_reference": format_page_reference(extract_page_numbers(para)),
                }
            )

    return topics


def analyze_and_save_topics(
    document_id: int,
    use_ai: bool = True,
) -> tuple[list[dict[str, Any]], str]:
    """Analyze a document, extract topics, save them in SQLite, and return (topics, source_label)."""
    doc = db.get_document(document_id)
    if not doc:
        return [], "missing"

    doc_text = doc["extracted_text"]
    doc_name = doc["filename"]
    extracted: list[dict[str, str]] = []
    source_label = "heuristic"

    if use_ai and is_api_configured():
        excerpt = build_document_overview_excerpt(doc_text, max_chars=9000)
        prompt = build_topic_extraction_prompt(doc_name, excerpt)
        try:
            payload = generate_json(prompt=prompt, temperature=0.2, use_cache=True)
            raw_list = payload.get("topics", []) if isinstance(payload, dict) else payload
            if isinstance(raw_list, list):
                for item in raw_list:
                    if not isinstance(item, dict):
                        continue
                    name = str(item.get("topic_name", "")).strip()
                    if not name:
                        continue
                    extracted.append(
                        {
                            "topic_name": name[:120],
                            "summary_snippet": str(item.get("summary_snippet", "")).strip()[:280],
                            "page_reference": str(item.get("page_reference", "")).strip() or "Document Notes",
                        }
                    )
            if extracted:
                source_label = "gemini"
        except GeminiServiceError:
            source_label = "heuristic_fallback"

    if not extracted:
        extracted = extract_topics_heuristic(doc_text)
        if source_label == "heuristic":
            source_label = "heuristic"

    for item in extracted:
        relevant_text, page_ref = retrieve_relevant_context(
            doc_text,
            item["topic_name"],
            max_chars=2400,
            top_k=2,
        )
        db.upsert_topic(
            document_id=document_id,
            topic_name=item["topic_name"],
            summary_snippet=item.get("summary_snippet", ""),
            source_excerpt=relevant_text,
            page_reference=item.get("page_reference") or page_ref,
        )

    db.log_activity(
        activity_type="topics_analyzed",
        activity_details=f"Extracted {len(extracted)} topic(s) from '{doc_name}' ({source_label})",
        document_id=document_id,
    )
    return db.list_topics(document_id=document_id), source_label
