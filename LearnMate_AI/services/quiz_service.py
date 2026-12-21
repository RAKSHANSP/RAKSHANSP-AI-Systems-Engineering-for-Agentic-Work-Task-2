"""Quiz generation, validation, and evaluation service."""

from __future__ import annotations

import re
from typing import Any

from database import db
from prompts.prompt_templates import build_quiz_generation_prompt
from services.context_retriever import retrieve_relevant_context
from services.gemini_service import GeminiServiceError, generate_json
from utils.validators import validate_quiz_payload


def generate_quiz(
    document_name: str,
    document_text: str,
    topic_name: str,
    num_questions: int = 5,
    difficulty: str = "Intermediate",
    question_type: str = "Multiple-choice questions",
) -> tuple[list[dict[str, Any]], str]:
    """Generate and strictly validate a quiz grounded in uploaded notes.

    Returns (validated_questions, page_reference).
    """
    context_text, page_ref = retrieve_relevant_context(
        document_text,
        topic_name,
        max_chars=8500,
        top_k=5,
    )
    if not context_text.strip():
        raise GeminiServiceError(
            "No text content was found in the selected document to generate a quiz.",
            category="empty_document",
        )

    prompt = build_quiz_generation_prompt(
        document_name=document_name,
        topic_name=topic_name,
        context_text=context_text,
        page_reference=page_ref,
        num_questions=num_questions,
        difficulty=difficulty,
        question_type=question_type,
    )

    last_error = ""
    # Try up to 2 times in case the first JSON response fails strict validation
    for attempt in range(2):
        payload = generate_json(
            prompt=prompt,
            temperature=0.3 if attempt == 0 else 0.15,
            use_cache=False,
        )
        is_valid, questions, err = validate_quiz_payload(
            payload,
            question_type=question_type,
            expected_count=num_questions,
        )
        if is_valid:
            return questions, page_ref
        last_error = err

    raise GeminiServiceError(
        f"Could not produce a valid structured quiz after retrying ({last_error}). "
        "Please try again or choose a different topic.",
        category="invalid_json",
    )


def _evaluate_short_answer(user_answer: str, model_answer: str, key_points: list[str]) -> tuple[bool, float]:
    """Evaluate a short-answer response using keyword and token overlap."""
    ua = (user_answer or "").strip().lower()
    if not ua:
        return False, 0.0

    # Check key points first if provided
    if key_points:
        hits = 0
        for kp in key_points:
            kp_words = [w for w in re.findall(r"[a-z0-9]+", kp.lower()) if len(w) > 2]
            if not kp_words:
                continue
            if all(w in ua for w in kp_words) or any(w in ua for w in kp_words if len(w) >= 5):
                hits += 1
        ratio = hits / max(len(key_points), 1)
        return ratio >= 0.5, round(ratio * 100, 1)

    model_words = {w for w in re.findall(r"[a-z0-9]+", (model_answer or "").lower()) if len(w) > 3}
    user_words = {w for w in re.findall(r"[a-z0-9]+", ua) if len(w) > 3}
    if not model_words:
        return bool(user_words), 100.0 if user_words else 0.0
    overlap = len(model_words & user_words) / len(model_words)
    return overlap >= 0.4, round(overlap * 100, 1)


def evaluate_quiz_answers(
    questions: list[dict[str, Any]],
    user_answers: dict[int, str],
    question_type: str,
) -> dict[str, Any]:
    """Grade all quiz answers and identify weak concepts."""
    is_short = "short" in question_type.lower()
    graded: list[dict[str, Any]] = []
    correct_count = 0
    weak_topics: list[str] = []

    for q in questions:
        qid = q["id"]
        given = str(user_answers.get(qid, "") or "").strip()
        expected = str(q["correct_answer"]).strip()

        if is_short:
            is_correct, match_pct = _evaluate_short_answer(given, expected, q.get("key_points", []))
        else:
            is_correct = given.lower() == expected.lower()
            match_pct = 100.0 if is_correct else 0.0

        if is_correct:
            correct_count += 1
        else:
            concept = q.get("concept") or f"Question {qid}"
            if concept not in weak_topics:
                weak_topics.append(concept)

        graded.append(
            {
                "id": qid,
                "question": q["question"],
                "concept": q.get("concept", ""),
                "user_answer": given or "(No answer submitted)",
                "correct_answer": expected,
                "is_correct": is_correct,
                "match_pct": match_pct,
                "explanation": q.get("explanation", ""),
                "page_reference": q.get("page_reference", ""),
            }
        )

    total = len(questions)
    score = round((correct_count / total) * 100.0, 1) if total > 0 else 0.0
    return {
        "total_questions": total,
        "correct_answers": correct_count,
        "score": score,
        "weak_topics": weak_topics,
        "details": graded,
    }


def save_quiz_attempt(
    topic_id: int | None,
    document_id: int | None,
    difficulty: str,
    question_type: str,
    evaluation: dict[str, Any],
) -> int:
    """Persist quiz results in SQLite and flag weak topics for revision (never auto-understood)."""
    result_id = db.insert_quiz_result(
        topic_id=topic_id,
        document_id=document_id,
        difficulty=difficulty,
        question_type=question_type,
        total_questions=evaluation["total_questions"],
        correct_answers=evaluation["correct_answers"],
        score=evaluation["score"],
        weak_topics=evaluation["weak_topics"],
        answers=evaluation["details"],
    )

    # Flag topic for revision if student scored below 60% — NEVER auto-mark as understood
    if topic_id is not None and evaluation["score"] < 60.0:
        db.update_topic_status(topic_id, learning_status="needs_revision", is_difficult=True)

    return result_id
