"""Text chunking and lightweight relevance-based context retrieval."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

from utils.helpers import extract_page_numbers, format_page_reference

STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for", "of",
    "with", "by", "from", "as", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "can", "could", "will", "would",
    "shall", "should", "may", "might", "must", "this", "that", "these", "those",
    "it", "its", "they", "them", "their", "we", "our", "you", "your", "he", "she",
    "what", "which", "who", "whom", "whose", "where", "when", "why", "how", "about",
    "explain", "tell", "give", "me", "please", "notes", "note", "document", "concept",
}


@dataclass
class TextChunk:
    """A bounded slice of document text with optional page metadata."""

    index: int
    text: str
    pages: list[int]


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-zA-Z0-9]+", (text or "").lower())
    return [t for t in tokens if len(t) > 1 and t not in STOPWORDS]


def chunk_text(
    text: str,
    chunk_size: int = 1600,
    overlap: int = 220,
) -> list[TextChunk]:
    """Split text into overlapping chunks while tracking [Page N] markers."""
    cleaned = (text or "").strip()
    if not cleaned:
        return []

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", cleaned) if p.strip()]
    chunks: list[TextChunk] = []
    current_parts: list[str] = []
    current_len = 0
    current_page: int | None = None
    chunk_idx = 0

    def _flush() -> None:
        nonlocal chunk_idx, current_parts, current_len
        if not current_parts:
            return
        combined = "\n\n".join(current_parts).strip()
        pages = extract_page_numbers(combined)
        if not pages and current_page is not None:
            pages = [current_page]
        chunks.append(TextChunk(index=chunk_idx, text=combined, pages=pages))
        chunk_idx += 1

        if overlap > 0 and len(combined) > overlap:
            tail = combined[-overlap:].strip()
            # Keep sentence/word boundary tidy
            first_space = tail.find(" ")
            if first_space != -1 and first_space < 40:
                tail = tail[first_space + 1 :].strip()
            current_parts = [tail] if tail else []
            current_len = len(tail)
        else:
            current_parts = []
            current_len = 0

    for para in paragraphs:
        marker_pages = extract_page_numbers(para)
        if marker_pages:
            current_page = marker_pages[-1]

        # Handle single extremely long paragraph
        if len(para) > chunk_size:
            if current_parts:
                _flush()
            start = 0
            while start < len(para):
                end = min(len(para), start + chunk_size)
                piece = para[start:end].strip()
                if piece:
                    piece_pages = extract_page_numbers(piece)
                    if not piece_pages and current_page is not None:
                        piece_pages = [current_page]
                    chunks.append(TextChunk(index=chunk_idx, text=piece, pages=piece_pages))
                    chunk_idx += 1
                if end >= len(para):
                    break
                start = max(end - overlap, start + 1)
            continue

        if current_len + len(para) + 2 > chunk_size and current_parts:
            _flush()

        current_parts.append(para)
        current_len += len(para) + 2

    if current_parts:
        _flush()

    return chunks


def retrieve_relevant_context(
    document_text: str,
    query: str,
    max_chars: int = 8500,
    top_k: int = 5,
    chunk_size: int = 1600,
    overlap: int = 200,
) -> tuple[str, str]:
    """Retrieve the most relevant excerpts and formatted page references for a query.

    Returns (context_text, page_reference).
    """
    cleaned = (document_text or "").strip()
    if not cleaned:
        return "", "Document Notes"

    # Small documents fit completely within budget — keep exact ordering
    if len(cleaned) <= max_chars:
        pages = extract_page_numbers(cleaned)
        return cleaned, format_page_reference(pages)

    chunks = chunk_text(cleaned, chunk_size=chunk_size, overlap=overlap)
    if not chunks:
        return cleaned[:max_chars], "Document Notes"

    query_tokens = _tokenize(query)
    if not query_tokens:
        # Take evenly spaced overview chunks if query is blank
        selected = chunks[:top_k]
        context = "\n\n---\n\n".join(c.text for c in selected)[:max_chars]
        pages = sorted({p for c in selected for p in c.pages})
        return context, format_page_reference(pages)

    query_lower = query.lower().strip()
    query_counts = Counter(query_tokens)

    # Compute document frequency for simple IDF weighting
    doc_freq: Counter[str] = Counter()
    chunk_tokens_list: list[list[str]] = []
    for chunk in chunks:
        tokens = _tokenize(chunk.text)
        chunk_tokens_list.append(tokens)
        for tok in set(tokens):
            doc_freq[tok] += 1

    total_chunks = len(chunks)
    scored: list[tuple[float, TextChunk]] = []
    for chunk, tokens in zip(chunks, chunk_tokens_list):
        if not tokens:
            continue
        tf = Counter(tokens)
        score = 0.0
        for qtok, qfreq in query_counts.items():
            if qtok in tf:
                idf = math.log((total_chunks + 1) / (doc_freq[qtok] + 0.5)) + 1.0
                score += (1.0 + math.log(tf[qtok])) * idf * qfreq
        # Exact phrase bonus
        if len(query_lower) >= 4 and query_lower in chunk.text.lower():
            score += 6.0
        scored.append((score, chunk))

    scored.sort(key=lambda pair: (-pair[0], pair[1].index))

    # Pick top scoring chunks; if none matched strongly, include opening chunks as fallback
    selected_chunks: list[TextChunk] = []
    used_chars = 0
    for score, chunk in scored:
        if len(selected_chunks) >= top_k:
            break
        if score <= 0 and selected_chunks:
            break
        if used_chars + len(chunk.text) + 7 > max_chars and selected_chunks:
            continue
        selected_chunks.append(chunk)
        used_chars += len(chunk.text) + 7

    if not selected_chunks:
        selected_chunks = chunks[: min(top_k, len(chunks))]

    # Restore original document order for coherent reading
    selected_chunks.sort(key=lambda c: c.index)
    context = "\n\n---\n\n".join(c.text for c in selected_chunks)
    if len(context) > max_chars:
        context = context[:max_chars].rstrip() + "..."
    pages = sorted({p for c in selected_chunks for p in c.pages})
    return context, format_page_reference(pages)


def build_document_overview_excerpt(document_text: str, max_chars: int = 9000) -> str:
    """Build a representative bounded excerpt across start, middle, and end of a large document."""
    cleaned = (document_text or "").strip()
    if len(cleaned) <= max_chars:
        return cleaned

    third = max_chars // 3
    start = cleaned[:third].strip()
    mid_point = len(cleaned) // 2
    mid_start = max(0, mid_point - third // 2)
    middle = cleaned[mid_start : mid_start + third].strip()
    end = cleaned[-third:].strip()
    return f"{start}\n\n[...middle section...]\n\n{middle}\n\n[...later section...]\n\n{end}"
