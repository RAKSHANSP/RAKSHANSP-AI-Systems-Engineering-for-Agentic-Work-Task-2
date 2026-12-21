# LearnMate AI

**Tagline:** *Understand Better. Learn Smarter. Remember Longer.*

A **Human-in-the-Loop Intelligent Learning Assistant** for personalised, document-based studying built with **Python, Streamlit, SQLite, Plotly, PyMuPDF, python-docx**, and the official **Google Gen AI SDK (`google-genai`)**.

---

## 1. Introduction & Problem Statement

Students frequently struggle with dense lecture notes, technical PDFs, and textbook definitions that are hard to revise quickly. Generic AI chatbots can hallucinate facts unrelated to a student's syllabus and often let students passively skim answers without verifying real understanding.

**LearnMate AI** solves this by grounding every explanation, doubt answer, summary, and quiz strictly in the student's uploaded study notes — and putting the **student in the loop** to review, critique, request revisions, and explicitly confirm understanding before any topic is marked complete.

---

## 2. Objectives

- Extract and index text from student-uploaded **PDF, DOCX, and TXT** study materials.
- Explain difficult concepts in **simple English** using a structured **A–G** learning format.
- Answer doubts strictly from uploaded notes with page/source citations and honest fallbacks.
- Generate relatable **real-life examples**, **smart summaries**, and **validated quizzes**.
- Implement a genuine **Human-in-the-Loop (HITL)** feedback, revision, and explicit approval workflow.
- Persist all documents, topics, feedback, quiz results, and study activity in **SQLite**.

---

## 3. Key Features (10 Modules)

1. **Dashboard** — Real SQLite metrics (documents, studied topics, quizzes, average score, difficult topics, progress & activity charts) and quick-access actions.
2. **Upload Study Notes** — Upload & validate PDF (`PyMuPDF`), DOCX (`python-docx`), and TXT (UTF-8 + fallback encodings), scanned PDF OCR warning, text preview, and delete controls.
3. **Learn From Notes (Main Feature)** — Extracts headings/topics and generates **A–G structured explanations** (Original Concept, Simple Explanation, Step-by-Step, Real-Life Example, Important Points, Quick Recap, Check Your Understanding) with working adaptation buttons.
4. **Ask AI Doubts** — Chat interface with conversation history, bounded relevance retrieval, page citations, and strict grounding rule (*"This information is not clearly available in your uploaded notes. I can explain the general concept if you want."*).
5. **Simple Explanation** — Independent explanation tool with **Beginner / Intermediate / Advanced** difficulty and **Short / Medium / Detailed** length controls.
6. **Real-Life Examples** — Everyday, college, industry, practical application, and analogy generator.
7. **Smart Summarizer** — Short, detailed, bullet-point, exam-oriented, important definitions, and key concepts/formulas summaries with `.txt` download and copy view.
8. **Quiz Generator** — MCQ, True/False, and Short-Answer quizzes with strict JSON schema validation, hidden answers until submission, grading, explanations, weak-topic detection, and SQLite persistence.
9. **Human-in-the-Loop System** — Embedded inside Learn From Notes: feedback categories, written comments, Approve / Reject / Revise actions, explicit confirmation checkbox before marking a topic as *Understood*, and full audit history.
10. **My Learning Progress & Settings** — Plotly analytics, revision filters, quiz/feedback/activity tables, Gemini API health check, cache clearing, and user preferences.

---

## 4. Technology Stack

| Layer | Technology |
|---|---|
| Language | Python 3 |
| Frontend | Streamlit |
| AI SDK | `google-genai` (official Google Gen AI Python SDK) |
| AI Model | Configurable via `GEMINI_MODEL` in `.env` (default `gemini-3.5-flash-lite`) |
| PDF Extraction | PyMuPDF (`fitz`) |
| DOCX Extraction | `python-docx` |
| Data & Charts | Pandas, Plotly |
| Database | SQLite (with foreign keys enabled) |
| Config | `python-dotenv` |
| Testing | `pytest` |

---

## 5. System Architecture

```text
Student Uploads PDF / DOCX / TXT
        │
        ▼
Document Processor (PyMuPDF / python-docx / UTF-8 fallback)
        │
        ▼
SQLite Database (documents, topics, explanations, feedback, quiz_results, learning_history)
        │
        ▼
Context Retriever (chunking + TF-IDF style relevance scoring + [Page N] tracking)
        │
        ▼
Gemini Service (google-genai SDK, caching, JSON validation, friendly error handling)
        │
        ▼
Human-in-the-Loop Review (Approve / Reject / Revise / Explicit Confirmation)
        │
        ▼
Updated Learning Progress & Plotly Dashboard
```

---

## 6. Folder Structure

```text
LearnMate_AI/
├── app.py                        # Main Streamlit entry point & sidebar router
├── .streamlit/
│   └── config.toml               # Blue/white/purple theme & custom nav config
├── pages/
│   ├── dashboard.py
│   ├── upload_notes.py
│   ├── learn_from_notes.py
│   ├── ask_doubts.py
│   ├── simple_explanation.py
│   ├── real_life_examples.py
│   ├── summarizer.py
│   ├── quiz_generator.py
│   ├── learning_progress.py
│   └── settings.py
├── services/
│   ├── gemini_service.py
│   ├── document_processor.py
│   ├── topic_extractor.py
│   ├── context_retriever.py
│   ├── quiz_service.py
│   └── learning_service.py
├── prompts/
│   └── prompt_templates.py
├── database/
│   ├── db.py
│   └── schema.py
├── utils/
│   ├── helpers.py
│   ├── validators.py
│   └── ui.py
├── data/
│   └── sample_ml_notes.txt       # Ready-to-upload sample academic notes
├── tests/
│   └── test_learnmate.py
├── .env                          # Local API config (git-ignored)
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

---

## 7. Installation & Gemini API Setup (Linux / Kali)

```bash
cd LearnMate_AI
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Configure your Gemini API key in `.env`:

```env
GEMINI_API_KEY=your_real_gemini_api_key
GEMINI_MODEL=gemini-3.5-flash-lite
```

Get a key from Google AI Studio: https://aistudio.google.com/

Run the application:

```bash
streamlit run app.py
```

Open the local URL printed by Streamlit (typically `http://localhost:8501`).

---

## 8. Running Tests

```bash
pytest -v
```

---

## 9. Demonstration Workflow

1. Open **Settings** and click **Test Gemini Connection** to confirm your API key and model work.
2. Go to **Upload Study Notes** and upload `data/sample_ml_notes.txt` (or your own PDF/DOCX/TXT notes).
3. Navigate to **Learn From Notes**, click **Analyze & Extract Topics**, pick **Supervised Learning**, and click **Generate Structured Explanation (A–G)**.
4. Try **Make It Simpler**, **Give Another Example**, or enter written feedback and click **Revise Explanation Using Feedback**.
5. Click **I Understood**, tick the explicit HITL confirmation checkbox, and approve the topic.
6. Test **Ask AI Doubts** with both a question inside the notes (*"What is supervised learning?"*) and a question outside them (*"What is the capital of Mars?"*).
7. Try **Smart Summarizer**, **Real-Life Examples**, and **Quiz Generator**, then view live charts in **My Learning Progress** and **Dashboard**.

---

## 10. Screenshots

- *Dashboard Overview:* `<!-- Add screenshot here -->`
- *Upload Study Notes:* `<!-- Add screenshot here -->`
- *Learn From Notes (A–G + HITL Review):* `<!-- Add screenshot here -->`
- *Ask AI Doubts:* `<!-- Add screenshot here -->`
- *Quiz Generator & Progress Charts:* `<!-- Add screenshot here -->`

---

## 11. Future Enhancements

- Optional OCR integration (Tesseract) for scanned image-only PDFs.
- Semantic vector embeddings for very large textbook collections.
- Multi-user authentication and cloud-synced study spaces.
- Flashcard generation and spaced-repetition revision reminders.
