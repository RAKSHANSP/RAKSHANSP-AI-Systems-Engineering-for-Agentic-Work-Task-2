"""Basic automated test suite for LearnMate AI.

Covers document processing, context retrieval, database operations,
Human-in-the-Loop rules, quiz validation/evaluation, and API key error handling.
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from database import db
from services.context_retriever import chunk_text, retrieve_relevant_context
from services.document_processor import DocumentProcessingError, process_uploaded_file
from services.gemini_service import GeminiServiceError, generate_text
from services.learning_service import record_student_decision
from services.quiz_service import evaluate_quiz_answers, save_quiz_attempt
from services.topic_extractor import extract_topics_heuristic
from utils.validators import validate_quiz_payload, validate_uploaded_file


@pytest.fixture()
def temp_db(tmp_path: Path) -> Path:
    db_file = tmp_path / "test_learnmate.db"
    db.init_db(db_file)
    return db_file


# ---------------------------------------------------------------------------
# Document Validation & Processing Tests
# ---------------------------------------------------------------------------

def test_validate_uploaded_file_rules() -> None:
    ok, _ = validate_uploaded_file("notes.pdf", 1024)
    assert ok is True

    ok, msg = validate_uploaded_file("slides.pptx", 1024)
    assert ok is False
    assert "Unsupported file format" in msg

    ok, msg = validate_uploaded_file("empty.txt", 0)
    assert ok is False
    assert "empty" in msg.lower()


def test_txt_extraction_utf8_and_fallback() -> None:
    content = "Supervised Learning\nLearns from labeled examples.\n".encode("utf-8")
    doc = process_uploaded_file("ml_notes.txt", content)
    assert doc.file_type == "txt"
    assert doc.word_count >= 5
    assert "Supervised Learning" in doc.extracted_text

    # Latin-1 fallback check (e.g. smart quote / accented char)
    latin_bytes = "Café theorem: Résumé of algorithms.".encode("latin-1")
    doc_latin = process_uploaded_file("latin.txt", latin_bytes)
    assert "Caf" in doc_latin.extracted_text
    assert any("fallback" in w.lower() for w in doc_latin.warnings)


def test_txt_empty_rejected() -> None:
    with pytest.raises(DocumentProcessingError):
        process_uploaded_file("blank.txt", b"   \n\t  ")


def test_docx_extraction() -> None:
    docx_mod = pytest.importorskip("docx")
    document = docx_mod.Document()
    document.add_heading("Database Management Systems", level=1)
    document.add_paragraph("A DBMS organizes, stores, and retrieves structured data efficiently.")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Term"
    table.cell(0, 1).text = "Meaning"
    table.cell(1, 0).text = "Primary Key"
    table.cell(1, 1).text = "Uniquely identifies each row"

    buf = io.BytesIO()
    document.save(buf)
    processed = process_uploaded_file("dbms_notes.docx", buf.getvalue())
    assert processed.file_type == "docx"
    assert "Database Management Systems" in processed.extracted_text
    assert "Primary Key" in processed.extracted_text


def test_pdf_extraction_and_scanned_detection() -> None:
    fitz = pytest.importorskip("fitz")

    # 1. Valid text PDF
    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "Supervised learning uses labeled training data with known outputs.")
    pdf_bytes = pdf.tobytes()
    pdf.close()

    processed = process_uploaded_file("lecture1.pdf", pdf_bytes)
    assert processed.file_type == "pdf"
    assert processed.page_count == 1
    assert "[Page 1]" in processed.extracted_text
    assert "Supervised learning" in processed.extracted_text

    # 2. Blank / scanned image-only PDF
    blank_pdf = fitz.open()
    blank_pdf.new_page()
    blank_bytes = blank_pdf.tobytes()
    blank_pdf.close()

    with pytest.raises(DocumentProcessingError) as exc_info:
        process_uploaded_file("scanned.pdf", blank_bytes)
    assert "OCR" in str(exc_info.value)

    # 3. Corrupted PDF
    with pytest.raises(DocumentProcessingError):
        process_uploaded_file("broken.pdf", b"%PDF-1.4 corrupted garbage bytes")


# ---------------------------------------------------------------------------
# Context Retrieval & Topic Extraction Tests
# ---------------------------------------------------------------------------

def test_chunking_and_context_retrieval() -> None:
    long_text = (
        "[Page 1]\nIntroduction to operating systems and process scheduling.\n\n"
        + ("Filler overview text about history. " * 120)
        + "\n\n[Page 2]\nDeadlock happens when processes wait forever for locked resources. "
        "The four Coffman conditions are mutual exclusion, hold and wait, no preemption, and circular wait.\n\n"
        + ("Additional unrelated chapter content. " * 120)
    )
    chunks = chunk_text(long_text, chunk_size=1200, overlap=150)
    assert len(chunks) >= 3

    context, page_ref = retrieve_relevant_context(long_text, "Coffman conditions deadlock", max_chars=2500)
    assert "Coffman conditions" in context
    assert "Page 2" in page_ref


def test_topic_extraction_heuristic() -> None:
    sample = (
        "[Page 1]\n"
        "## Supervised Learning\n"
        "Learns from labeled input-output pairs.\n\n"
        "[Page 2]\n"
        "2. Unsupervised Learning\n"
        "Discovers hidden patterns in unlabeled data.\n"
    )
    topics = extract_topics_heuristic(sample)
    names = [t["topic_name"] for t in topics]
    assert any("Supervised Learning" in n for n in names)
    assert any("Unsupervised Learning" in n for n in names)


# ---------------------------------------------------------------------------
# SQLite Persistence & HITL Rules Tests
# ---------------------------------------------------------------------------

def test_database_persistence_and_hitl_gate(temp_db: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(db, "get_db_path", lambda: temp_db)

    doc_id = db.insert_document(
        filename="ml.txt",
        file_type="txt",
        extracted_text="Supervised learning uses labeled data.",
        file_size_bytes=42,
        page_count=1,
        word_count=5,
    )
    topic_id = db.upsert_topic(doc_id, "Supervised Learning", "Uses labeled examples", page_reference="Page 1")

    # Saving an explanation MUST NOT mark topic as understood
    exp_id = db.save_explanation(topic_id, "### A. Original Concept\nLabeled data.")
    topic = db.get_topic(topic_id)
    assert topic is not None
    assert topic["learning_status"] == "in_progress"

    # Explicit confirmation is REQUIRED before marking understood
    ok, _ = record_student_decision(
        topic_id=topic_id,
        topic_name="Supervised Learning",
        decision="approve_understood",
        feedback_type="I understood this topic",
        explanation_id=exp_id,
        confirmed_understanding=False,
    )
    assert ok is False
    assert db.get_topic(topic_id)["learning_status"] == "in_progress"

    ok, _ = record_student_decision(
        topic_id=topic_id,
        topic_name="Supervised Learning",
        decision="approve_understood",
        feedback_type="I understood this topic",
        explanation_id=exp_id,
        confirmed_understanding=True,
    )
    assert ok is True
    assert db.get_topic(topic_id)["learning_status"] == "understood"

    # Dashboard metrics reflect real SQLite values
    metrics = db.get_dashboard_metrics()
    assert metrics["total_documents"] == 1
    assert metrics["topics_studied"] == 1
    assert metrics["topics_understood"] == 1

    # Cascade delete works cleanly
    assert db.delete_document(doc_id) is True
    assert db.list_documents() == []
    assert db.list_topics() == []


# ---------------------------------------------------------------------------
# Quiz Validation & Evaluation Tests
# ---------------------------------------------------------------------------

def test_quiz_validation_and_evaluation(temp_db: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(db, "get_db_path", lambda: temp_db)

    valid_payload = {
        "questions": [
            {
                "question": "Which type of ML uses labeled data?",
                "options": ["Supervised Learning", "Unsupervised Learning", "Clustering", "PCA"],
                "correct_answer": "Supervised Learning",
                "explanation": "Supervised learning trains on input-output pairs.",
                "concept": "Supervised Learning",
                "page_reference": "Page 1",
            },
            {
                "question": "Overfitting happens when a model memorizes training noise.",
                "options": ["True", "False", "Maybe", "Never"],
                "correct_answer": "True",
                "explanation": "Memorizing noise hurts test performance.",
                "concept": "Overfitting",
                "page_reference": "Page 2",
            },
        ]
    }
    ok, questions, err = validate_quiz_payload(valid_payload, "Multiple-choice questions")
    assert ok is True, err
    assert len(questions) == 2

    # Duplicate options should fail validation
    bad_payload = {
        "questions": [
            {
                "question": "Bad question?",
                "options": ["Same", "Same", "C", "D"],
                "correct_answer": "Same",
                "explanation": "Dupes.",
            }
        ]
    }
    ok, _, _ = validate_quiz_payload(bad_payload, "Multiple-choice questions")
    assert ok is False

    # Evaluation identifies weak concepts
    ev = evaluate_quiz_answers(
        questions,
        user_answers={1: "Supervised Learning", 2: "False"},
        question_type="Multiple-choice questions",
    )
    assert ev["total_questions"] == 2
    assert ev["correct_answers"] == 1
    assert ev["score"] == 50.0
    assert "Overfitting" in ev["weak_topics"]

    doc_id = db.insert_document("ml.txt", "txt", "ML notes", 10, 1, 2)
    topic_id = db.upsert_topic(doc_id, "Overfitting")
    save_quiz_attempt(topic_id, doc_id, "Intermediate", "Multiple-choice questions", ev)
    # Score < 60% flags topic as needs_revision
    assert db.get_topic(topic_id)["learning_status"] == "needs_revision"
    assert db.get_dashboard_metrics()["quizzes_completed"] == 1


# ---------------------------------------------------------------------------
# Gemini Error Handling Test (No real key required)
# ---------------------------------------------------------------------------

def test_gemini_missing_key_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    with pytest.raises(GeminiServiceError) as exc_info:
        generate_text("Explain recursion", use_cache=False)
    assert exc_info.value.category == "missing_key"
