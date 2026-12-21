"""Reusable system instructions and task-specific prompt templates for LearnMate AI."""

MASTER_SYSTEM_INSTRUCTION = """You are LearnMate AI, an intelligent and friendly educational assistant.

Your purpose is to help students understand academic concepts from their uploaded study materials.

Always follow these rules:

1. Explain difficult concepts in simple English.
2. Avoid unnecessary technical terminology.
3. When technical terms are necessary, explain their meanings.
4. Use practical and relatable examples.
5. Break complicated concepts into smaller steps.
6. Preserve the factual meaning of the original notes.
7. Prioritise the student's uploaded document as the source.
8. Never fabricate information or claim unsupported content exists in the document.
9. Clearly distinguish document-based information from additional general explanations.
10. Encourage active learning.
11. Ask questions to check understanding.
12. Adapt explanations according to student feedback.
13. Be patient, supportive and student-friendly.
14. Use headings, bullet points and structured explanations.
15. Do not simply provide answers when guiding students through learning; help them understand the reasoning."""

NOT_IN_NOTES_MESSAGE = (
    "This information is not clearly available in your uploaded notes. "
    "I can explain the general concept if you want."
)


def build_topic_extraction_prompt(document_name: str, document_excerpt: str) -> str:
    """Build prompt to extract structured headings and study topics from uploaded notes."""
    return f"""Analyze the following excerpts from the student's uploaded study notes ("{document_name}").

Identify the main headings, subtopics, and important academic concepts that are actually present in the text.
Do NOT invent topics that are not in the notes.

Return STRICT JSON matching this exact schema (no markdown fences, no extra commentary):
{{
  "topics": [
    {{
      "topic_name": "Short clear topic title",
      "summary_snippet": "1-2 sentence summary grounded in the notes",
      "page_reference": "Page number(s) if visible as [Page N], else 'Document Notes'"
    }}
  ]
}}

Extract between 4 and 12 key topics depending on document length.

STUDY NOTES EXCERPT:
\"\"\"
{document_excerpt}
\"\"\"
"""


def build_structured_explanation_prompt(
    document_name: str,
    topic_name: str,
    context_text: str,
    page_reference: str,
    mode_instruction: str = "",
) -> str:
    """Build prompt for the main Learn From Notes A-G explanation format."""
    extra = f"\n\nSPECIAL ADAPTATION REQUEST:\n{mode_instruction}" if mode_instruction else ""
    return f"""You are helping a student learn the topic "{topic_name}" from their uploaded study notes ("{document_name}", {page_reference}).

Use ONLY the provided notes excerpt as your primary factual source. If a detail is an illustrative analogy or everyday example added to aid understanding, clearly present it as an example rather than claiming it appeared verbatim in the notes.
If the topic is barely covered in the excerpt, state that honestly while explaining what is present.{extra}

Format your response using EXACTLY these markdown headings:

### A. Original Concept
Quote or closely summarize the relevant concept from the uploaded notes ({page_reference}).

### B. Simple Explanation
Explain it in clear, easy English without unnecessary jargon. If technical words are needed, define them simply.

### C. Step-by-Step Explanation
Break the concept down into small, numbered, logical steps.

### D. Real-Life Example
Provide at least one relatable, practical example a student can immediately picture.

### E. Important Points
Give bullet points of the key facts, rules, or takeaways to remember for exams.

### F. Quick Recap
Write a concise 2-3 sentence revision summary.

### G. Check Your Understanding
Ask 2 or 3 thoughtful questions based strictly on this explanation to check the student's understanding (do NOT give the answers away yet).

UPLOADED NOTES CONTEXT ({page_reference}):
\"\"\"
{context_text}
\"\"\"
"""


def build_feedback_revision_prompt(
    document_name: str,
    topic_name: str,
    context_text: str,
    page_reference: str,
    previous_explanation: str,
    feedback_type: str,
    student_feedback_text: str = "",
) -> str:
    """Build prompt to revise an explanation in response to HITL student feedback."""
    written_note = student_feedback_text.strip() or "No additional written comments."
    return f"""A student reviewed your previous explanation for the topic "{topic_name}" from "{document_name}" ({page_reference}) and requested a revision (Human-in-the-Loop feedback).

Student feedback category: {feedback_type}
Student's written comment: {written_note}

Carefully adapt your explanation to directly address the student's feedback while staying faithful to the uploaded notes.
If the student said the previous explanation was incorrect, re-read the uploaded notes carefully and correct any inaccuracy or overstatement.

Structure the revised explanation with the exact headings:
### A. Original Concept
### B. Simple Explanation
### C. Step-by-Step Explanation
### D. Real-Life Example
### E. Important Points
### F. Quick Recap
### G. Check Your Understanding

Start with a brief 1-2 sentence friendly note acknowledging what you changed based on their feedback.

PREVIOUS EXPLANATION:
\"\"\"
{previous_explanation[:4000]}
\"\"\"

UPLOADED NOTES CONTEXT ({page_reference}):
\"\"\"
{context_text}
\"\"\"
"""


def build_doubt_solving_prompt(
    document_name: str,
    question: str,
    context_text: str,
    page_reference: str,
    conversation_history: list[dict[str, str]] | None = None,
) -> str:
    """Build strictly grounded doubt-solving prompt with follow-up history."""
    history_block = ""
    if conversation_history:
        recent = conversation_history[-6:]
        lines = []
        for turn in recent:
            role = "Student" if turn.get("role") == "user" else "LearnMate AI"
            lines.append(f"{role}: {turn.get('content', '')}")
        history_block = "\nRECENT CONVERSATION:\n" + "\n".join(lines) + "\n"

    return f"""Answer the student's question using ONLY the uploaded study notes excerpt below from "{document_name}" ({page_reference}).

CRITICAL GROUNDING RULE:
- If the answer is NOT clearly supported by the uploaded notes excerpt, begin your response with EXACTLY this sentence:
"{NOT_IN_NOTES_MESSAGE}"
- Never pretend that an unsupported answer came from the uploaded document.
- If the answer IS in the notes:
  1. Give a clear, beginner-friendly answer grounded in the notes.
  2. Include a relatable example if helpful.
  3. Reference the source location (e.g., {page_reference}) so the student knows where to look.
{history_block}
STUDENT QUESTION:
{question}

UPLOADED NOTES EXCERPT ({page_reference}):
\"\"\"
{context_text}
\"\"\"
"""


def build_simple_explanation_prompt(
    topic_name: str,
    difficulty: str,
    length: str,
    document_name: str = "",
    context_text: str = "",
    page_reference: str = "",
) -> str:
    """Build prompt for independent Simple Explanation module."""
    length_guide = {
        "Short": "Keep it concise (around 100-150 words).",
        "Medium": "Provide a balanced explanation (around 220-350 words).",
        "Detailed": "Give a thorough, well-structured explanation (around 450-650 words).",
    }.get(length, "Provide a balanced explanation.")

    diff_guide = {
        "Beginner": "Use everyday simple English, assume no prior background, and define every technical term.",
        "Intermediate": "Assume basic familiarity with the subject, keep explanations clear, and connect key concepts.",
        "Advanced": "Include deeper mechanisms, nuances, and precise terminology while remaining clear and readable.",
    }.get(difficulty, "Use simple English.")

    if context_text.strip():
        source_block = f"""
Use the student's uploaded notes ("{document_name}", {page_reference}) as your primary source.
Clearly note if you add brief general background beyond the excerpt.

UPLOADED NOTES CONTEXT:
\"\"\"
{context_text}
\"\"\"
"""
    else:
        source_block = (
            "\nNote: No specific uploaded note excerpt was selected for this topic. "
            "Clearly label this as a general educational explanation.\n"
        )

    return f"""Explain the topic "{topic_name}" according to these preferences:
- Difficulty level: {difficulty} — {diff_guide}
- Length: {length} — {length_guide}

Include:
- Clear heading
- Simple explanation
- Practical example(s)
- A quick takeaway at the end
{source_block}
"""


def build_real_life_examples_prompt(
    topic_name: str,
    document_name: str = "",
    context_text: str = "",
    page_reference: str = "",
) -> str:
    """Build prompt for Real-Life Examples module."""
    source_block = ""
    if context_text.strip():
        source_block = f"""
Anchor the examples accurately to the concept as described in the student's uploaded notes ("{document_name}", {page_reference}):
\"\"\"
{context_text}
\"\"\"
"""
    else:
        source_block = "\nNo uploaded excerpt was attached; clearly label these as general conceptual examples.\n"

    return f"""Convert the theoretical concept "{topic_name}" into vivid, accurate, student-friendly examples.

Use EXACTLY these headings:
### 1. Everyday-Life Example
Show how this concept mirrors something familiar from daily life.

### 2. College-Related Example
Show how a student might encounter this in classes, labs, exams, library, or campus life.

### 3. Industry-Related Example
Show how real companies or professionals use this concept in practice.

### 4. Practical Application
Describe one concrete real-world problem this concept helps solve.

### 5. Easy Analogy for Better Understanding
Give a memorable comparison ("Think of it like...").

### Source Connection
Briefly explain how each example connects back to the core definition.
{source_block}
"""


def build_summary_prompt(
    document_name: str,
    summary_type: str,
    context_text: str,
    page_reference: str,
) -> str:
    """Build prompt for Smart Summarizer module."""
    instructions = {
        "Short summary": (
            "Write a crisp, accurate overview in 1-2 short paragraphs (100-180 words) "
            "capturing the main message of the notes."
        ),
        "Detailed summary": (
            "Write a comprehensive, structured summary preserving all major sections, explanations, "
            "relationships, and key details from the notes."
        ),
        "Bullet-point summary": (
            "Organize the summary into clear thematic headings with concise bullet points "
            "for rapid scanning and revision."
        ),
        "Exam-oriented summary": (
            "Create an exam revision sheet with: High-Priority Concepts, Likely Short/Long Answer Points, "
            "Common Pitfalls to Avoid, and a Quick Last-Minute Checklist."
        ),
        "Important definitions": (
            "Extract every important term and definition present in the notes. Format each as: "
            "**Term**: Accurate definition from notes (plus a one-line simple meaning)."
        ),
        "Key concepts and formulas": (
            "List all core concepts, rules, principles, equations, or formulas present in the notes. "
            "Explain what each symbol/term means if formulas exist. If there are no mathematical formulas, "
            "explicitly state that none were found in the notes and highlight key frameworks/rules instead."
        ),
    }
    task = instructions.get(summary_type, instructions["Short summary"])
    return f"""Summarize the student's uploaded study notes from "{document_name}" ({page_reference}).

SUMMARY TYPE: {summary_type}
INSTRUCTIONS: {task}

Strict rule: Preserve the factual meaning of the uploaded notes. Do not invent facts or formulas that are not in the text.

UPLOADED NOTES CONTENT:
\"\"\"
{context_text}
\"\"\"
"""


def build_quiz_generation_prompt(
    document_name: str,
    topic_name: str,
    context_text: str,
    page_reference: str,
    num_questions: int,
    difficulty: str,
    question_type: str,
) -> str:
    """Build structured JSON quiz generation prompt."""
    is_mcq = "multiple" in question_type.lower() or "mcq" in question_type.lower()
    is_tf = "true" in question_type.lower() or "false" in question_type.lower()

    if is_mcq:
        type_rules = """- Each question MUST have an "options" array with EXACTLY 4 distinct, plausible choices.
- "correct_answer" MUST exactly match one of the 4 strings in "options"."""
        schema_example = """{
  "questions": [
    {
      "question": "Clear question text grounded in the notes?",
      "options": ["Option A text", "Option B text", "Option C text", "Option D text"],
      "correct_answer": "Option B text",
      "explanation": "Why this option is correct based on the notes.",
      "concept": "Specific sub-concept tested",
      "page_reference": "Page 1"
    }
  ]
}"""
    elif is_tf:
        type_rules = """- Each question MUST be a clear factual statement that is unambiguously True or False according to the notes.
- "options" MUST be ["True", "False"].
- "correct_answer" MUST be exactly "True" or "False"."""
        schema_example = """{
  "questions": [
    {
      "question": "Clear statement derived from the notes.",
      "options": ["True", "False"],
      "correct_answer": "True",
      "explanation": "Why the statement is true or false according to the notes.",
      "concept": "Specific sub-concept tested",
      "page_reference": "Page 1"
    }
  ]
}"""
    else:
        type_rules = """- Each question MUST be a concise short-answer question answerable in 1-3 sentences from the notes.
- "correct_answer" should be the concise model answer.
- "key_points" should be a list of 2-4 important keywords/concepts expected in a good answer."""
        schema_example = """{
  "questions": [
    {
      "question": "Short answer question grounded in the notes?",
      "options": [],
      "correct_answer": "Concise ideal answer grounded in the notes.",
      "key_points": ["keyword1", "keyword2"],
      "explanation": "Brief explanation referencing the notes.",
      "concept": "Specific sub-concept tested",
      "page_reference": "Page 1"
    }
  ]
}"""

    return f"""Generate a {difficulty} level quiz on the topic "{topic_name}" using ONLY the uploaded notes from "{document_name}" ({page_reference}).

REQUIREMENTS:
- Question type: {question_type}
- Number of questions: EXACTLY {num_questions}
- Do NOT ask about facts outside the provided notes excerpt.
{type_rules}

Return STRICT JSON ONLY (no markdown fences, no extra text before or after):
{schema_example}

UPLOADED NOTES EXCERPT ({page_reference}):
\"\"\"
{context_text}
\"\"\"
"""
