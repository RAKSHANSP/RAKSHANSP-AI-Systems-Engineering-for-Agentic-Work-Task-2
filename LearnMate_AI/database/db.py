"""SQLite database connection and repository operations for LearnMate AI."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

from database.schema import SCHEMA_SQL

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class DatabaseError(Exception):
    """Raised when a database operation fails."""


def get_db_path() -> Path:
    """Resolve the SQLite database path from environment or default location."""
    configured = os.getenv("DB_PATH", "data/learnmate.db").strip()
    path = Path(configured)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _dict_factory(cursor: sqlite3.Cursor, row: sqlite3.Row) -> dict[str, Any]:
    return {col[0]: row[idx] for idx, col in enumerate(cursor.description)}


@contextmanager
def get_connection(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with foreign keys enabled and dict rows."""
    target = db_path or get_db_path()
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(str(target), timeout=15.0)
        conn.row_factory = _dict_factory
        conn.execute("PRAGMA foreign_keys = ON;")
        yield conn
        conn.commit()
    except sqlite3.Error as exc:
        if conn is not None:
            conn.rollback()
        raise DatabaseError(f"Database operation failed: {exc}") from exc
    finally:
        if conn is not None:
            conn.close()


def init_db(db_path: Path | None = None) -> Path:
    """Initialize database schema and return the resolved database path."""
    target = db_path or get_db_path()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(target), timeout=15.0)
        try:
            conn.executescript(SCHEMA_SQL)
            conn.commit()
        finally:
            conn.close()
        return target
    except sqlite3.Error as exc:
        raise DatabaseError(f"Could not initialize SQLite database: {exc}") from exc


def _now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ---------------------------------------------------------------------------
# Document operations
# ---------------------------------------------------------------------------

def insert_document(
    filename: str,
    file_type: str,
    extracted_text: str,
    file_size_bytes: int = 0,
    page_count: int = 1,
    word_count: int = 0,
    metadata: dict[str, Any] | None = None,
    db_path: Path | None = None,
) -> int:
    """Insert a newly uploaded document and log the activity."""
    metadata_json = json.dumps(metadata or {}, ensure_ascii=False)
    now = _now_iso()
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO documents (
                filename, file_type, file_size_bytes, page_count, word_count,
                upload_date, extracted_text, metadata_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                filename,
                file_type.lower(),
                int(file_size_bytes),
                int(page_count),
                int(word_count),
                now,
                extracted_text,
                metadata_json,
            ),
        )
        doc_id = int(cursor.lastrowid)
        conn.execute(
            """
            INSERT INTO learning_history (topic_id, document_id, activity_type, activity_details, created_at)
            VALUES (NULL, ?, 'document_uploaded', ?, ?)
            """,
            (doc_id, f"Uploaded '{filename}' ({word_count:,} words)", now),
        )
        return doc_id


def list_documents(db_path: Path | None = None) -> list[dict[str, Any]]:
    """Return all uploaded documents ordered by most recent first."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT d.id, d.filename, d.file_type, d.file_size_bytes, d.page_count,
                   d.word_count, d.upload_date, d.metadata_json,
                   LENGTH(d.extracted_text) AS char_count,
                   COUNT(t.id) AS topic_count
            FROM documents d
            LEFT JOIN topics t ON t.document_id = d.id
            GROUP BY d.id
            ORDER BY d.id DESC
            """
        ).fetchall()
    return rows


def get_document(document_id: int, db_path: Path | None = None) -> dict[str, Any] | None:
    """Fetch a single document including its extracted text."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM documents WHERE id = ?",
            (int(document_id),),
        ).fetchone()
    if row:
        try:
            row["metadata"] = json.loads(row.get("metadata_json") or "{}")
        except json.JSONDecodeError:
            row["metadata"] = {}
    return row


def delete_document(document_id: int, db_path: Path | None = None) -> bool:
    """Delete a document and cascade delete its topics, explanations, and feedback."""
    with get_connection(db_path) as conn:
        doc = conn.execute(
            "SELECT filename FROM documents WHERE id = ?",
            (int(document_id),),
        ).fetchone()
        if not doc:
            return False
        conn.execute("DELETE FROM documents WHERE id = ?", (int(document_id),))
        conn.execute(
            """
            INSERT INTO learning_history (topic_id, document_id, activity_type, activity_details, created_at)
            VALUES (NULL, NULL, 'document_deleted', ?, ?)
            """,
            (f"Deleted document '{doc['filename']}'", _now_iso()),
        )
        return True


# ---------------------------------------------------------------------------
# Topic operations
# ---------------------------------------------------------------------------

def upsert_topic(
    document_id: int,
    topic_name: str,
    summary_snippet: str = "",
    source_excerpt: str = "",
    page_reference: str = "",
    db_path: Path | None = None,
) -> int:
    """Create a topic if it does not exist, or refresh its metadata without overriding human status."""
    cleaned_name = topic_name.strip()[:160]
    if not cleaned_name:
        raise DatabaseError("Topic name cannot be empty.")
    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT id FROM topics WHERE document_id = ? AND LOWER(topic_name) = LOWER(?)",
            (int(document_id), cleaned_name),
        ).fetchone()
        if existing:
            topic_id = int(existing["id"])
            conn.execute(
                """
                UPDATE topics
                SET summary_snippet = CASE WHEN ? != '' THEN ? ELSE summary_snippet END,
                    source_excerpt = CASE WHEN ? != '' THEN ? ELSE source_excerpt END,
                    page_reference = CASE WHEN ? != '' THEN ? ELSE page_reference END
                WHERE id = ?
                """,
                (
                    summary_snippet,
                    summary_snippet,
                    source_excerpt,
                    source_excerpt,
                    page_reference,
                    page_reference,
                    topic_id,
                ),
            )
            return topic_id
        cursor = conn.execute(
            """
            INSERT INTO topics (
                document_id, topic_name, summary_snippet, source_excerpt,
                page_reference, learning_status, is_difficult, created_at
            )
            VALUES (?, ?, ?, ?, ?, 'not_started', 0, ?)
            """,
            (int(document_id), cleaned_name, summary_snippet, source_excerpt, page_reference, _now_iso()),
        )
        return int(cursor.lastrowid)


def list_topics(document_id: int | None = None, db_path: Path | None = None) -> list[dict[str, Any]]:
    """List topics, optionally filtered by document."""
    with get_connection(db_path) as conn:
        if document_id is not None:
            return conn.execute(
                """
                SELECT t.*, d.filename
                FROM topics t
                JOIN documents d ON d.id = t.document_id
                WHERE t.document_id = ?
                ORDER BY t.id ASC
                """,
                (int(document_id),),
            ).fetchall()
        return conn.execute(
            """
            SELECT t.*, d.filename
            FROM topics t
            JOIN documents d ON d.id = t.document_id
            ORDER BY COALESCE(t.last_studied_at, t.created_at) DESC, t.id DESC
            """
        ).fetchall()


def get_topic(topic_id: int, db_path: Path | None = None) -> dict[str, Any] | None:
    """Fetch a single topic with its parent document name."""
    with get_connection(db_path) as conn:
        return conn.execute(
            """
            SELECT t.*, d.filename
            FROM topics t
            JOIN documents d ON d.id = t.document_id
            WHERE t.id = ?
            """,
            (int(topic_id),),
        ).fetchone()


def update_topic_status(
    topic_id: int,
    learning_status: str,
    is_difficult: bool | None = None,
    db_path: Path | None = None,
) -> None:
    """Update a topic's learning status and optional difficulty flag."""
    valid_statuses = {"not_started", "in_progress", "needs_revision", "understood"}
    if learning_status not in valid_statuses:
        raise DatabaseError(f"Invalid learning status: {learning_status}")
    now = _now_iso()
    with get_connection(db_path) as conn:
        if is_difficult is None:
            conn.execute(
                """
                UPDATE topics
                SET learning_status = ?, last_studied_at = ?
                WHERE id = ?
                """,
                (learning_status, now, int(topic_id)),
            )
        else:
            conn.execute(
                """
                UPDATE topics
                SET learning_status = ?, is_difficult = ?, last_studied_at = ?
                WHERE id = ?
                """,
                (learning_status, 1 if is_difficult else 0, now, int(topic_id)),
            )


# ---------------------------------------------------------------------------
# Explanations & Human-in-the-Loop Feedback operations
# ---------------------------------------------------------------------------

def save_explanation(
    topic_id: int,
    content: str,
    explanation_type: str = "structured",
    revision_note: str = "",
    approval_status: str = "pending",
    db_path: Path | None = None,
) -> int:
    """Save a generated or revised explanation awaiting student review."""
    now = _now_iso()
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO explanations (topic_id, explanation_type, content, revision_note, approval_status, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (int(topic_id), explanation_type, content, revision_note, approval_status, now),
        )
        explanation_id = int(cursor.lastrowid)
        conn.execute(
            """
            UPDATE topics
            SET learning_status = CASE
                    WHEN learning_status = 'not_started' THEN 'in_progress'
                    ELSE learning_status
                END,
                last_studied_at = ?
            WHERE id = ?
            """,
            (now, int(topic_id)),
        )
        return explanation_id


def get_latest_explanation(topic_id: int, db_path: Path | None = None) -> dict[str, Any] | None:
    """Return the most recent explanation saved for a topic."""
    with get_connection(db_path) as conn:
        return conn.execute(
            """
            SELECT * FROM explanations
            WHERE topic_id = ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (int(topic_id),),
        ).fetchone()


def list_explanations(topic_id: int, db_path: Path | None = None) -> list[dict[str, Any]]:
    """Return explanation revision history for a topic."""
    with get_connection(db_path) as conn:
        return conn.execute(
            """
            SELECT * FROM explanations
            WHERE topic_id = ?
            ORDER BY id DESC
            """,
            (int(topic_id),),
        ).fetchall()


def update_explanation_approval(
    explanation_id: int,
    approval_status: str,
    db_path: Path | None = None,
) -> None:
    """Update approval status on a specific explanation record."""
    valid = {"pending", "approved", "rejected", "needs_revision"}
    if approval_status not in valid:
        raise DatabaseError(f"Invalid approval status: {approval_status}")
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE explanations SET approval_status = ? WHERE id = ?",
            (approval_status, int(explanation_id)),
        )


def insert_feedback(
    topic_id: int,
    feedback_type: str,
    approval_status: str = "pending",
    feedback_text: str = "",
    db_path: Path | None = None,
) -> int:
    """Record student feedback and HITL approval status."""
    valid = {"pending", "approved", "rejected", "needs_revision"}
    if approval_status not in valid:
        raise DatabaseError(f"Invalid approval status: {approval_status}")
    now = _now_iso()
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO feedback (topic_id, feedback_type, feedback_text, approval_status, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (int(topic_id), feedback_type, feedback_text.strip(), approval_status, now),
        )
        return int(cursor.lastrowid)


def list_feedback(topic_id: int | None = None, limit: int = 100, db_path: Path | None = None) -> list[dict[str, Any]]:
    """Return student feedback entries joined with topic & document info."""
    with get_connection(db_path) as conn:
        if topic_id is not None:
            return conn.execute(
                """
                SELECT f.*, t.topic_name, d.filename
                FROM feedback f
                JOIN topics t ON t.id = f.topic_id
                JOIN documents d ON d.id = t.document_id
                WHERE f.topic_id = ?
                ORDER BY f.id DESC
                LIMIT ?
                """,
                (int(topic_id), int(limit)),
            ).fetchall()
        return conn.execute(
            """
            SELECT f.*, t.topic_name, d.filename
            FROM feedback f
            JOIN topics t ON t.id = f.topic_id
            JOIN documents d ON d.id = t.document_id
            ORDER BY f.id DESC
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()


# ---------------------------------------------------------------------------
# Quiz results operations
# ---------------------------------------------------------------------------

def insert_quiz_result(
    topic_id: int | None,
    document_id: int | None,
    difficulty: str,
    question_type: str,
    total_questions: int,
    correct_answers: int,
    score: float,
    weak_topics: list[str] | None = None,
    answers: list[dict[str, Any]] | None = None,
    db_path: Path | None = None,
) -> int:
    """Save a completed quiz result."""
    now = _now_iso()
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO quiz_results (
                topic_id, document_id, difficulty, question_type,
                total_questions, correct_answers, score,
                weak_topics_json, answers_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                int(topic_id) if topic_id is not None else None,
                int(document_id) if document_id is not None else None,
                difficulty,
                question_type,
                int(total_questions),
                int(correct_answers),
                float(score),
                json.dumps(weak_topics or [], ensure_ascii=False),
                json.dumps(answers or [], ensure_ascii=False),
                now,
            ),
        )
        result_id = int(cursor.lastrowid)
        conn.execute(
            """
            INSERT INTO learning_history (topic_id, document_id, activity_type, activity_details, created_at)
            VALUES (?, ?, 'quiz_completed', ?, ?)
            """,
            (
                int(topic_id) if topic_id is not None else None,
                int(document_id) if document_id is not None else None,
                f"Completed {question_type} quiz ({correct_answers}/{total_questions}, {score:.1f}%)",
                now,
            ),
        )
        return result_id


def list_quiz_results(limit: int = 100, db_path: Path | None = None) -> list[dict[str, Any]]:
    """List quiz results with topic and document names."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT q.*, t.topic_name, d.filename
            FROM quiz_results q
            LEFT JOIN topics t ON t.id = q.topic_id
            LEFT JOIN documents d ON d.id = q.document_id
            ORDER BY q.id DESC
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()
    for row in rows:
        try:
            row["weak_topics"] = json.loads(row.get("weak_topics_json") or "[]")
        except json.JSONDecodeError:
            row["weak_topics"] = []
        try:
            row["answers"] = json.loads(row.get("answers_json") or "[]")
        except json.JSONDecodeError:
            row["answers"] = []
    return rows


# ---------------------------------------------------------------------------
# Learning history & settings operations
# ---------------------------------------------------------------------------

def log_activity(
    activity_type: str,
    activity_details: str,
    topic_id: int | None = None,
    document_id: int | None = None,
    db_path: Path | None = None,
) -> int:
    """Append an entry to the learning_history table."""
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO learning_history (topic_id, document_id, activity_type, activity_details, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                int(topic_id) if topic_id is not None else None,
                int(document_id) if document_id is not None else None,
                activity_type,
                activity_details,
                _now_iso(),
            ),
        )
        return int(cursor.lastrowid)


def list_learning_history(limit: int = 100, db_path: Path | None = None) -> list[dict[str, Any]]:
    """Return recent learning activities with topic and document context."""
    with get_connection(db_path) as conn:
        return conn.execute(
            """
            SELECT h.*, t.topic_name, d.filename
            FROM learning_history h
            LEFT JOIN topics t ON t.id = h.topic_id
            LEFT JOIN documents d ON d.id = h.document_id
            ORDER BY h.id DESC
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()


def set_setting(key: str, value: str, db_path: Path | None = None) -> None:
    """Persist a non-secret user preference."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO app_settings (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (key, value, _now_iso()),
        )


def get_setting(key: str, default: str = "", db_path: Path | None = None) -> str:
    """Read a non-secret user preference."""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def get_dashboard_metrics(db_path: Path | None = None) -> dict[str, Any]:
    """Compute real-time dashboard metrics strictly from SQLite."""
    with get_connection(db_path) as conn:
        doc_count = conn.execute("SELECT COUNT(*) AS cnt FROM documents").fetchone()["cnt"]
        topics_studied = conn.execute(
            "SELECT COUNT(*) AS cnt FROM topics WHERE learning_status != 'not_started'"
        ).fetchone()["cnt"]
        topics_total = conn.execute("SELECT COUNT(*) AS cnt FROM topics").fetchone()["cnt"]
        topics_understood = conn.execute(
            "SELECT COUNT(*) AS cnt FROM topics WHERE learning_status = 'understood'"
        ).fetchone()["cnt"]
        topics_revision = conn.execute(
            "SELECT COUNT(*) AS cnt FROM topics WHERE learning_status = 'needs_revision' OR is_difficult = 1"
        ).fetchone()["cnt"]
        quiz_stats = conn.execute(
            "SELECT COUNT(*) AS cnt, COALESCE(AVG(score), 0.0) AS avg_score FROM quiz_results"
        ).fetchone()
        difficult_topics = conn.execute(
            """
            SELECT t.id, t.topic_name, t.learning_status, t.page_reference, d.filename, d.id AS document_id
            FROM topics t
            JOIN documents d ON d.id = t.document_id
            WHERE t.is_difficult = 1 OR t.learning_status = 'needs_revision'
            ORDER BY COALESCE(t.last_studied_at, t.created_at) DESC
            LIMIT 8
            """
        ).fetchall()
        recent_topics = conn.execute(
            """
            SELECT t.id, t.topic_name, t.learning_status, t.last_studied_at, d.filename, d.id AS document_id
            FROM topics t
            JOIN documents d ON d.id = t.document_id
            WHERE t.learning_status != 'not_started'
            ORDER BY COALESCE(t.last_studied_at, t.created_at) DESC
            LIMIT 8
            """
        ).fetchall()
    return {
        "total_documents": int(doc_count),
        "topics_total": int(topics_total),
        "topics_studied": int(topics_studied),
        "topics_understood": int(topics_understood),
        "topics_revision": int(topics_revision),
        "quizzes_completed": int(quiz_stats["cnt"]),
        "average_quiz_score": round(float(quiz_stats["avg_score"]), 1),
        "difficult_topics": difficult_topics,
        "recent_topics": recent_topics,
    }
