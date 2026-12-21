"""Human-in-the-Loop (HITL) learning workflow and explanation orchestration."""

from __future__ import annotations

from typing import Any

from database import db
from prompts.prompt_templates import (
    build_feedback_revision_prompt,
    build_structured_explanation_prompt,
)
from services.context_retriever import retrieve_relevant_context
from services.gemini_service import generate_text

HITL_FEEDBACK_OPTIONS = [
    "Explanation is clear",
    "Explain in simpler words",
    "Give another example",
    "Explain step by step",
    "I have not understood",
    "This explanation is incorrect",
    "I understood this topic",
]


def generate_topic_explanation(
    topic_id: int,
    document_name: str,
    document_text: str,
    topic_name: str,
    mode_instruction: str = "",
    explanation_type: str = "structured",
    use_cache: bool = True,
) -> dict[str, Any]:
    """Generate a grounded A-G explanation and save it as PENDING human review.

    NOTE: This function NEVER marks a topic as 'understood'. Only explicit
    student approval does.
    """
    context_text, page_ref = retrieve_relevant_context(
        document_text,
        topic_name,
        max_chars=8500,
        top_k=5,
    )
    prompt = build_structured_explanation_prompt(
        document_name=document_name,
        topic_name=topic_name,
        context_text=context_text,
        page_reference=page_ref,
        mode_instruction=mode_instruction,
    )
    content = generate_text(
        prompt=prompt,
        temperature=0.45 if mode_instruction else 0.35,
        use_cache=use_cache,
    )
    explanation_id = db.save_explanation(
        topic_id=topic_id,
        content=content,
        explanation_type=explanation_type,
        revision_note=mode_instruction,
        approval_status="pending",
    )
    db.log_activity(
        activity_type="explanation_generated",
        activity_details=f"Generated {explanation_type} explanation for '{topic_name}' (pending review)",
        topic_id=topic_id,
    )
    return {
        "id": explanation_id,
        "content": content,
        "page_reference": page_ref,
        "approval_status": "pending",
    }


def revise_explanation_from_feedback(
    topic_id: int,
    document_name: str,
    document_text: str,
    topic_name: str,
    previous_explanation: str,
    feedback_type: str,
    student_feedback_text: str = "",
    previous_explanation_id: int | None = None,
) -> dict[str, Any]:
    """Record negative/modification feedback and generate a revised explanation via Gemini."""
    approval_status = "rejected" if feedback_type == "This explanation is incorrect" else "needs_revision"
    db.insert_feedback(
        topic_id=topic_id,
        feedback_type=feedback_type,
        approval_status=approval_status,
        feedback_text=student_feedback_text,
    )
    if previous_explanation_id is not None:
        db.update_explanation_approval(previous_explanation_id, approval_status)

    if feedback_type in {"I have not understood", "This explanation is incorrect"}:
        db.update_topic_status(topic_id, learning_status="needs_revision", is_difficult=True)
    else:
        db.update_topic_status(topic_id, learning_status="in_progress")

    context_text, page_ref = retrieve_relevant_context(
        document_text,
        topic_name,
        max_chars=8500,
        top_k=5,
    )
    prompt = build_feedback_revision_prompt(
        document_name=document_name,
        topic_name=topic_name,
        context_text=context_text,
        page_reference=page_ref,
        previous_explanation=previous_explanation,
        feedback_type=feedback_type,
        student_feedback_text=student_feedback_text,
    )
    revised_content = generate_text(
        prompt=prompt,
        temperature=0.4,
        use_cache=False,
    )
    explanation_id = db.save_explanation(
        topic_id=topic_id,
        content=revised_content,
        explanation_type="revised",
        revision_note=f"{feedback_type}: {student_feedback_text}".strip(": "),
        approval_status="pending",
    )
    db.log_activity(
        activity_type="explanation_revised",
        activity_details=f"Revised '{topic_name}' after feedback: {feedback_type}",
        topic_id=topic_id,
    )
    return {
        "id": explanation_id,
        "content": revised_content,
        "page_reference": page_ref,
        "approval_status": "pending",
    }


def record_student_decision(
    topic_id: int,
    topic_name: str,
    decision: str,
    feedback_type: str,
    feedback_text: str = "",
    explanation_id: int | None = None,
    confirmed_understanding: bool = False,
) -> tuple[bool, str]:
    """Apply explicit human-in-the-loop approval, rejection, or revision status.

    Returns (success, status_message).
    """
    if decision == "approve_understood":
        if not confirmed_understanding:
            return (
                False,
                "Please confirm that you understand this topic before marking it as Understood.",
            )
        db.insert_feedback(
            topic_id=topic_id,
            feedback_type=feedback_type or "I understood this topic",
            approval_status="approved",
            feedback_text=feedback_text,
        )
        if explanation_id is not None:
            db.update_explanation_approval(explanation_id, "approved")
        db.update_topic_status(topic_id, learning_status="understood", is_difficult=False)
        db.log_activity(
            activity_type="topic_approved",
            activity_details=f"Student explicitly approved & marked '{topic_name}' as Understood",
            topic_id=topic_id,
        )
        return True, f"'{topic_name}' has been marked as Understood after your confirmation."

    if decision == "approve_explanation_only":
        db.insert_feedback(
            topic_id=topic_id,
            feedback_type=feedback_type or "Explanation is clear",
            approval_status="approved",
            feedback_text=feedback_text,
        )
        if explanation_id is not None:
            db.update_explanation_approval(explanation_id, "approved")
        db.update_topic_status(topic_id, learning_status="in_progress")
        db.log_activity(
            activity_type="explanation_approved",
            activity_details=f"Student approved explanation quality for '{topic_name}' (still studying)",
            topic_id=topic_id,
        )
        return True, "Explanation approved. Take a quiz or confirm understanding when ready."

    if decision == "mark_difficult":
        db.insert_feedback(
            topic_id=topic_id,
            feedback_type=feedback_type or "I have not understood",
            approval_status="needs_revision",
            feedback_text=feedback_text,
        )
        if explanation_id is not None:
            db.update_explanation_approval(explanation_id, "needs_revision")
        db.update_topic_status(topic_id, learning_status="needs_revision", is_difficult=True)
        db.log_activity(
            activity_type="marked_difficult",
            activity_details=f"Flagged '{topic_name}' as difficult / needs revision",
            topic_id=topic_id,
        )
        return True, f"'{topic_name}' has been added to your revision list."

    if decision == "reject":
        db.insert_feedback(
            topic_id=topic_id,
            feedback_type=feedback_type or "This explanation is incorrect",
            approval_status="rejected",
            feedback_text=feedback_text,
        )
        if explanation_id is not None:
            db.update_explanation_approval(explanation_id, "rejected")
        db.update_topic_status(topic_id, learning_status="needs_revision", is_difficult=True)
        db.log_activity(
            activity_type="explanation_rejected",
            activity_details=f"Rejected explanation for '{topic_name}': {feedback_text or feedback_type}",
            topic_id=topic_id,
        )
        return True, "Explanation rejected and logged for review."

    return False, "Unknown review action."
