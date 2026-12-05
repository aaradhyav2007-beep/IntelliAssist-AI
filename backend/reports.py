from datetime import datetime
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt
from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ASSETS = Path(__file__).parent / "report_assets"
GREEN = colors.HexColor("#2f6a55")
INK = colors.HexColor("#1e2522")
SOFT = colors.HexColor("#eaf2ec")
LINE = colors.HexColor("#d9ddd5")

TITLE = "IntelliAssist AI: Smart Document AI Assistant"
COVER_FIELDS = [("name", "Student name"), ("roll_number", "Roll number"), ("college", "College"), ("course", "Course"), ("guide", "Project guide")]

PROBLEM = ("Students and businesses keep important information spread across PDFs, notes and office documents. "
           "Finding one fact means opening and reading several files, and keyword search fails when the reader does not know the exact words the author used. "
           "General AI assistants can answer questions, but they do not know the contents of a user's own documents and may give confident answers that no source supports.")
SOLUTION = ("IntelliAssist AI lets a user upload PDF, TXT and DOCX documents and then question them in plain language. "
            "The system follows a retrieval-augmented generation (RAG) design: documents are split into passages, each passage is converted to a BERT embedding and stored in a FAISS vector index, "
            "and for every question the most relevant passages are retrieved and given to a Gemini language model, which answers only from those passages and marks which passage supports each statement.")
FEATURES = [
    ("Document upload", "PDF, TXT and DOCX files are read on the server; PDF text is kept per page so citations can show page numbers."),
    ("AI chatbot with RAG", "Each question retrieves the six most relevant passages and Gemini answers from them, with follow-up questions using the previous turns."),
    ("Semantic search", "Passages are ranked by embedding similarity blended with TF-IDF keyword weight, so a query can match text that shares no words with it."),
    ("Text summarisation", "One click produces an overview paragraph and key points for a document; the summary is saved with the document."),
    ("Sentiment and intent analysis", "A workspace analysis reports overall tone with a 0-100 score, the likely purpose of the material, recurring themes and TF-IDF key terms."),
    ("Source citation display", "Answers carry numbered markers; each marker opens the exact passage with its document name and page."),
    ("Conversation history", "Every question, answer and its citations are stored and can be reopened later."),
    ("Evaluation page", "A set of test questions with expected answers is run through the pipeline and scored for retrieval and answer accuracy."),
    ("Streamlit interface", "A Streamlit front end offers the same features through the same backend; a React interface is also provided."),
]
STACK = [
    ("Interface", "Streamlit (streamlit_app/app.py) and React"),
    ("Backend", "Python, FastAPI"),
    ("Text extraction", "pypdf, python-docx"),
    ("Chunking and RAG pipeline", "LangChain (RecursiveCharacterTextSplitter, FAISS vector store, PromptTemplate)"),
    ("Embeddings", "Hugging Face sentence-transformers/all-MiniLM-L6-v2 (BERT family, 384 dimensions), run with fastembed"),
    ("Vector database", "FAISS, cosine similarity"),
    ("Keyword model", "TF-IDF (scikit-learn)"),
    ("Language model", "Google Gemini 3.1 Pro (preview)"),
    ("Storage", "MongoDB for documents, passages, vectors, summaries, conversations and evaluation runs"),
]
STEPS = [
    "Collect sample documents: three fictional documents (a PDF study, a DOCX handbook and a TXT feedback summary) ship with the app, and users upload their own.",
    "Extract and preprocess text: files are parsed, then split into passages of about 900 characters with 150 characters of overlap.",
    "Generate embeddings and store them: every passage is embedded with all-MiniLM-L6-v2; passages and vectors are saved in MongoDB and loaded into a FAISS index.",
    "Build the RAG pipeline: the question is embedded, FAISS returns candidate passages, TF-IDF adjusts the ranking, and a LangChain prompt template combines the question with the top passages.",
    "Implement chatbot and summarisation: Gemini streams the answer with citation markers; separate prompts produce summaries and the sentiment and intent analysis.",
    "Create the interface: document library, chat, search, summaries, insights, history, evaluation and reports screens.",
    "Test the application: automated API tests, interface tests, and the built-in evaluation run described in this report.",
]
LIMITATIONS = [
    "Scanned or image-only PDFs contain no extractable text and are rejected; optical character recognition is not included.",
    "The embedding model is trained mainly on English text, so retrieval quality in other languages is lower.",
    "Answer accuracy in the evaluation is judged by the same family of language model against an expected answer written by a person; it is an estimate, not a human grade.",
    "The FAISS index is held in memory and rebuilt from MongoDB when documents change, which suits a personal library but not millions of passages.",
    "The application has no user accounts; everyone who opens it shares one document library.",
]
FUTURE = [
    "User accounts with private libraries and sharing.",
    "Optical character recognition for scanned documents and support for spreadsheets and slides.",
    "Side-by-side comparison of two documents with contradictions highlighted.",
    "Export of answers and summaries to a formatted brief.",
]
REFERENCES = [
    "Lewis, P. et al. (2020). Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks. NeurIPS 2020.",
    "Devlin, J. et al. (2019). BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding. NAACL 2019.",
    "Reimers, N. and Gurevych, I. (2019). Sentence-BERT: Sentence Embeddings using Siamese BERT-Networks. EMNLP 2019.",
    "Johnson, J., Douze, M. and Jegou, H. (2019). Billion-scale similarity search with GPUs. IEEE Transactions on Big Data.",
    "Project documentation of LangChain, FAISS, scikit-learn, Streamlit and FastAPI.",
]
SCREENS = [
    ("chat.jpg", "Chat: an answer with numbered citations and one cited passage opened."),
    ("search.jpg", "Semantic search: passages ranked by meaning and keyword weight."),
    ("summaries.jpg", "Summaries: a generated summary saved with each document."),
    ("insights.jpg", "Insights: sentiment, intent, themes and TF-IDF key terms."),
    ("history.jpg", "History: a past question reopened with its answer and sources."),
    ("evaluation.jpg", "Evaluation: test questions scored for retrieval and answer accuracy."),
    ("streamlit.jpg", "Streamlit interface: the same assistant through Streamlit."),
]
METRICS = [
    ("answer_accuracy", "Answer accuracy", "Average judge score: 1 for an answer that matches the expected answer, 0.5 for partly, 0 for wrong."),
    ("hit_rate", "Retrieval hit rate (top 6)", "Share of answerable questions where a passage from the expected document was among the six retrieved."),
    ("top1_rate", "Top-1 retrieval", "Share of answerable questions where the first retrieved passage came from the expected document."),
    ("mrr", "Mean reciprocal rank", "Average of 1 / rank of the first passage from the expected document (0 when it was not retrieved)."),
    ("citation_accuracy", "Citation accuracy", "Share of answerable questions where the answer cited the expected document."),
]
DEMO = [
    ("0:00 - 0:25", "Title slide, then the empty app.", "Introduce yourself and the problem: information is scattered across documents and keyword search misses what you mean."),
    ("0:25 - 0:55", "Add sources: upload a PDF, a DOCX and a TXT (or load the sample set). Point at the passage counts.", "Explain that each file is read, split into passages and embedded into a FAISS vector index."),
    ("0:55 - 1:40", "Ask Atlas: 'How will the microgrid's capital cost be paid for?' Click a citation chip.", "Explain RAG: the six closest passages are retrieved and Gemini answers only from them. Show that the citation opens the exact passage and page."),
    ("1:40 - 2:00", "Ask a follow-up, then a question the documents cannot answer (the chief executive's salary).", "Show that follow-ups keep context and that the assistant says when the sources do not contain an answer."),
    ("2:00 - 2:30", "Semantic search: 'What could reduce solar generation during the rainy season?'", "Point out that the query and the passage share almost no words; the match comes from BERT embeddings, blended with TF-IDF."),
    ("2:30 - 2:55", "Summaries: summarise the handbook.", "Explain that the summary is generated once and saved with the document."),
    ("2:55 - 3:25", "Insights: run the analysis with the customer feedback selected.", "Read out sentiment, intent, themes and key terms."),
    ("3:25 - 3:45", "History: reopen an earlier question.", "Show that answers and their sources are kept."),
    ("3:45 - 4:15", "Evaluation: show the scored test questions and the metrics.", "State the measured retrieval hit rate and answer accuracy and how they are calculated."),
    ("4:15 - 4:30", "Streamlit interface, then the closing slide.", "Mention the technology stack, limitations and future work. Thank the audience."),
]

_base = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=_base["Heading1"], textColor=GREEN, fontSize=17, spaceBefore=14, spaceAfter=8)
H2 = ParagraphStyle("H2", parent=_base["Heading2"], textColor=INK, fontSize=12.5, spaceBefore=10, spaceAfter=5)
BODY = ParagraphStyle("Body", parent=_base["BodyText"], fontSize=10.5, leading=15.5, textColor=INK, spaceAfter=6)
SMALL = ParagraphStyle("Small", parent=BODY, fontSize=8.5, leading=11.5, spaceAfter=0)
CAPTION = ParagraphStyle("Caption", parent=SMALL, textColor=colors.HexColor("#78807b"), alignment=TA_CENTER, spaceBefore=4, spaceAfter=12)
COVER_TITLE = ParagraphStyle("CoverTitle", parent=_base["Title"], fontSize=26, leading=32, textColor=INK, alignment=TA_CENTER)
COVER_SUB = ParagraphStyle("CoverSub", parent=BODY, fontSize=13, alignment=TA_CENTER, textColor=GREEN)


def P(text: str, style=BODY) -> Paragraph:
    return Paragraph(escape(str(text)), style)


def bullets(items: list[str]) -> list:
    return [Paragraph("&bull;&nbsp;&nbsp;" + escape(item), ParagraphStyle("Bullet", parent=BODY, leftIndent=14, firstLineIndent=-10)) for item in items]


def table(rows: list[list], widths: list[float], header: bool = True, style=SMALL) -> Table:
    data = [[cell if hasattr(cell, "wrap") else P(cell, style) for cell in row] for row in rows]
    result = Table(data, colWidths=[w * mm for w in widths], repeatRows=1 if header else 0)
    commands = [("GRID", (0, 0), (-1, -1), 0.5, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]
    if header:
        commands.append(("BACKGROUND", (0, 0), (-1, 0), SOFT))
    result.setStyle(TableStyle(commands))
    return result


def percent(value) -> str:
    return "n/a" if value is None else f"{value:.0f}%"


def metric_value(metrics: dict, key: str) -> str:
    value = metrics.get(key)
    if key == "mrr":
        return "n/a" if value is None else f"{value:.2f}"
    return percent(value)


def cover(story: list, subtitle: str, details: dict) -> None:
    story += [Spacer(1, 55 * mm), P(TITLE, COVER_TITLE), Spacer(1, 6 * mm), P(subtitle, COVER_SUB),
              Spacer(1, 4 * mm), P("Major Project - Artificial Intelligence", COVER_SUB), Spacer(1, 30 * mm)]
    rows = [[label, details.get(key) or "______________________________"] for key, label in COVER_FIELDS]
    rows.append(["Date", datetime.now().strftime("%d %B %Y")])
    story += [table(rows, [45, 100], header=False, style=BODY), PageBreak()]


def build(story: list, title: str) -> bytes:
    buffer = BytesIO()

    def footer(canvas, doc):
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#78807b"))
        canvas.drawString(20 * mm, 12 * mm, title)
        canvas.drawRightString(190 * mm, 12 * mm, f"Page {doc.page}")

    SimpleDocTemplate(buffer, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=20 * mm, bottomMargin=22 * mm, title=title).build(
        story, onFirstPage=lambda canvas, doc: None, onLaterPages=footer)
    return buffer.getvalue()


def architecture() -> Drawing:
    drawing = Drawing(480, 190)

    def box(x, y, label, sub, fill=SOFT):
        drawing.add(Rect(x, y, 104, 46, rx=5, ry=5, fillColor=fill, strokeColor=GREEN, strokeWidth=0.8))
        drawing.add(String(x + 52, y + 27, label, textAnchor="middle", fontName="Helvetica-Bold", fontSize=8.5, fillColor=INK))
        drawing.add(String(x + 52, y + 13, sub, textAnchor="middle", fontName="Helvetica", fontSize=7, fillColor=INK))

    def arrow(x1, y1, x2, y2):
        drawing.add(Line(x1, y1, x2, y2, strokeColor=GREEN, strokeWidth=1))
        drawing.add(Rect(x2 - 2.5, y2 - 2.5, 5, 5, fillColor=GREEN, strokeColor=GREEN))

    drawing.add(String(0, 178, "Indexing (when a document is uploaded)", fontName="Helvetica-Bold", fontSize=8, fillColor=GREEN))
    top = [("Upload", "PDF / TXT / DOCX"), ("Extract text", "pypdf, python-docx"), ("Split", "LangChain splitter"), ("Embed", "MiniLM (BERT)")]
    for i, (label, sub) in enumerate(top):
        box(i * 125, 122, label, sub)
        if i:
            arrow(i * 125 - 21, 145, i * 125 - 3, 145)
    arrow(427, 122, 427, 99)
    drawing.add(String(0, 82, "Answering (for every question)", fontName="Helvetica-Bold", fontSize=8, fillColor=GREEN))
    bottom = [("Question", "chat or search"), ("Retrieve", "FAISS + TF-IDF"), ("Generate", "Gemini + prompt"), ("Vector store", "FAISS / MongoDB")]
    for i, (label, sub) in enumerate(bottom):
        box(i * 125, 26, label, sub, fill=colors.HexColor("#fbf1d3") if i == 3 else SOFT)
    arrow(104, 49, 122, 49)
    arrow(229, 49, 247, 49)
    arrow(375, 60, 232, 60)
    drawing.add(String(250, 6, "Answer with numbered citations, saved to history", fontName="Helvetica", fontSize=7.5, fillColor=INK))
    return drawing


def screenshots() -> list:
    story = []
    for filename, caption in SCREENS:
        path = ASSETS / filename
        if path.exists():
            picture = Image(str(path))
            ratio = picture.imageHeight / picture.imageWidth
            picture.drawWidth, picture.drawHeight = 170 * mm, 170 * mm * ratio
            story += [picture, P(caption, CAPTION)]
    return story or [P("Screenshots were not available when this report was generated.")]


def evaluation_summary(run: dict | None) -> list:
    if not run or run.get("status") != "completed":
        return [P("No completed evaluation run has been recorded yet. Run the evaluation in the application and download this report again to include the measured results.")]
    metrics = run["metrics"]
    rows = [["Metric", "Result", "How it is calculated"]] + [[label, metric_value(metrics, key), note] for key, label, note in METRICS]
    rows.append(["Average time per question", f"{metrics['avg_seconds']:.1f} s", "Retrieval, answer generation and scoring together."])
    intro = (f"The evaluation ran {metrics['total']} test questions over {len(run.get('documents', []))} documents on "
             f"{run['finished_at'][:10]}. {metrics['correct']} answers were judged correct, {metrics['partial']} partly correct, "
             f"{metrics['incorrect']} incorrect and {metrics['failed']} could not be evaluated.")
    return [P(intro), table(rows, [45, 22, 103])]


def final_report(details: dict, run: dict | None) -> bytes:
    story = []
    cover(story, "Final Project Report", details)
    story += [P("1. Abstract", H1), P(SOLUTION), P("This report describes the problem, the design of the system, the features delivered, the test results and the limitations of the current version.")]
    story += [P("2. Problem statement", H1), P(PROBLEM)]
    story += [P("3. Objectives", H1)] + bullets([
        "Let a user build a library of PDF, TXT and DOCX documents and question it in plain language.",
        "Ground every answer in retrieved passages and show which passage supports it.",
        "Provide search by meaning, summaries, and sentiment and intent analysis over the same library.",
        "Measure retrieval and answer quality with a repeatable evaluation."])
    story += [P("4. System architecture", H1), P("The system has two flows. Indexing runs once per uploaded document. Answering runs for every question and for every search."), architecture(), Spacer(1, 8)]
    story += [P("5. Technology stack", H1), table([["Layer", "Technology"]] + [list(row) for row in STACK], [50, 120])]
    story += [P("6. Features", H1), table([["Feature", "What it does"]] + [list(row) for row in FEATURES], [45, 125])]
    story += [P("7. Implementation steps", H1)] + [P(f"{number}. {step}") for number, step in enumerate(STEPS, 1)]
    story += [P("8. Retrieval and answering in detail", H1),
              P("The question is embedded with the same model as the passages. FAISS returns up to thirty candidate passages by cosine similarity, restricted to the documents the user has selected. "
                "A TF-IDF model fitted on those documents scores keyword overlap, and the final score is 70 percent semantic similarity plus 30 percent keyword score. "
                "The six best passages are numbered and placed in a prompt that tells the model to answer only from them, to cite the numbers it relies on, and to say so when the passages do not contain an answer. "
                "After the answer is generated the cited numbers are read from the text, and only those passages are shown and stored as sources.")]
    story += [PageBreak(), P("9. Screenshots", H1)] + screenshots()
    story += [P("10. Testing and evaluation", H1), P("The backend is covered by automated API tests for upload, search, summary, analysis, chat streaming, history and removal, and the interface flows were tested in a browser at desktop and mobile sizes.")]
    story += evaluation_summary(run) + [P("The full per-question results are in the separate Evaluation Report.")]
    story += [P("11. Limitations", H1)] + bullets(LIMITATIONS)
    story += [P("12. Future scope", H1)] + bullets(FUTURE)
    story += [P("13. Conclusion", H1), P("IntelliAssist AI delivers an end-to-end retrieval-augmented document assistant: documents are indexed with BERT embeddings in FAISS, questions are answered by Gemini from retrieved passages with visible citations, and the same index powers search, summaries and analysis. The project covers the full workflow from text extraction to evaluation.")]
    story += [P("14. References", H1)] + [P(f"[{number}] {item}") for number, item in enumerate(REFERENCES, 1)]
    return build(story, f"{TITLE} - Final Project Report")


def evaluation_report(details: dict, run: dict) -> bytes:
    metrics = run["metrics"]
    story = []
    cover(story, "Evaluation Report", details)
    story += [P("1. Purpose", H1), P("This report measures how well the assistant retrieves the right passages and how accurately it answers, using a fixed set of test questions with expected answers.")]
    story += [P("2. Method", H1)] + bullets([
        "Each test question has an expected answer and, when it can be answered, the document that contains the answer.",
        "The question is run through the same pipeline as the chat: the six best passages are retrieved from all documents in the library and Gemini answers from them.",
        "Retrieval is scored by checking whether, and at what position, a passage from the expected document was retrieved.",
        "The answer is scored by a separate Gemini call that compares it with the expected answer and returns 1, 0.5 or 0 with a one-sentence reason.",
        "A question whose expected answer is that the documents do not contain the information is scored correct only when the assistant says so. Such questions are left out of the retrieval and citation metrics."])
    story += [P("3. Test data", H1), P(f"Documents in the library during the run ({len(run.get('documents', []))}):")] + bullets(run.get("documents", []))
    story += [P(f"Test questions: {metrics['total']}, of which {metrics['answerable']} can be answered from the documents.")]
    story += [P("4. Results", H1)] + evaluation_summary(run)
    story += [PageBreak(), P("5. Results per question", H1)]
    rows = [["#", "Question", "Expected document", "Rank", "Score", "Judge's reason"]]
    for number, item in enumerate(run["results"], 1):
        rank = "n/a" if not item.get("expected_document") else (str(item["rank"]) if item.get("rank") else "not found")
        score = "error" if item.get("error") or item.get("score") is None else f"{item['score']:g}"
        rows.append([str(number), item["question"], item.get("expected_document") or "none (should decline)", rank, score, item.get("error") or item.get("reason", "")])
    story.append(table(rows, [8, 50, 36, 15, 12, 49]))
    weak = [item for item in run["results"] if item.get("error") or (item.get("score") or 0) < 1]
    story += [P("6. Observations", H1)]
    if weak:
        story += [P(f"{len(weak)} of {metrics['total']} questions did not receive a full score:")] + bullets([f"{item['question']} - {item.get('error') or item.get('reason', '')}" for item in weak])
    else:
        story.append(P("Every question received a full score in this run."))
    story += [P("7. Limitations of this evaluation", H1)] + bullets([
        "The test set is small, so the percentages move in large steps and should not be read as precise.",
        "The sample documents are short and cover different topics, which makes retrieval easier than in a large library of similar documents.",
        "Answer scores come from a language model, not from human graders.",
        "Language model output varies between runs, so repeating the evaluation can change individual scores."])
    story += [PageBreak(), P("Appendix: answers given", H1)]
    for number, item in enumerate(run["results"], 1):
        story += [P(f"{number}. {item['question']}", H2), P(f"Expected: {item['expected_answer']}", SMALL), Spacer(1, 3),
                  P(f"Answer: {item.get('answer') or item.get('error') or ''}", SMALL), Spacer(1, 3),
                  P("Cited: " + (", ".join(item.get("cited_documents") or []) or "no document"), SMALL)]
    return build(story, f"{TITLE} - Evaluation Report")


def demo_script() -> bytes:
    story = [P("Demo Video Script", H1), P(f"{TITLE}. Target length: 4 minutes 30 seconds. Load the sample set before recording so the questions below work as written.")]
    story.append(table([["Time", "Show on screen", "Say"]] + [list(row) for row in DEMO], [24, 68, 78]))
    story += [P("Before you record", H2)] + bullets([
        "Run the evaluation once so the Evaluation tab shows results.",
        "Use a 1920 x 1080 window and zoom the browser to 110 percent so text is readable in the video.",
        "Rehearse once with a timer; the language model takes several seconds per answer, so keep talking while it streams."])
    return build(story, "Demo Video Script")


def presentation(details: dict, run: dict | None) -> bytes:
    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(13.333), Inches(7.5)
    green, ink = RGBColor(0x2F, 0x6A, 0x55), RGBColor(0x1E, 0x25, 0x22)

    def slide(title, points=(), image=None, notes="", size=20):
        page = deck.slides.add_slide(deck.slide_layouts[6])
        page.background.fill.solid()
        page.background.fill.fore_color.rgb = RGBColor(0xFB, 0xFB, 0xF7)
        bar = page.shapes.add_shape(1, 0, 0, Inches(0.3), deck.slide_height)
        bar.fill.solid()
        bar.fill.fore_color.rgb = green
        bar.line.fill.background()
        heading = page.shapes.add_textbox(Inches(0.9), Inches(0.5), Inches(11.6), Inches(1)).text_frame
        heading.word_wrap = True
        heading.paragraphs[0].text = title
        heading.paragraphs[0].font.size, heading.paragraphs[0].font.bold, heading.paragraphs[0].font.color.rgb = Pt(34), True, ink
        picture = ASSETS / image if image else None
        has_picture = bool(picture and picture.exists())
        if points:
            body = page.shapes.add_textbox(Inches(0.9), Inches(1.8), Inches(5.4 if has_picture else 11.6), Inches(5.2)).text_frame
            body.word_wrap = True
            for number, point in enumerate(points):
                paragraph = body.paragraphs[0] if number == 0 else body.add_paragraph()
                paragraph.text = "\u2022  " + point
                paragraph.font.size, paragraph.font.color.rgb, paragraph.space_after = Pt(size), ink, Pt(10)
        if has_picture:
            page.shapes.add_picture(str(picture), Inches(6.6 if points else 2.3), Inches(1.9), width=Inches(6.3 if points else 8.7))
        if notes:
            page.notes_slide.notes_text_frame.text = notes

    filled = [f"{label}: {details[key]}" for key, label in COVER_FIELDS if details.get(key)]
    slide(TITLE, ["Major Project - Artificial Intelligence"] + (filled or ["Student name, roll number and college: add on the Reports page or type here"]),
          notes="Introduce yourself and state the project title.")
    slide("Problem", ["Information is spread across PDFs, notes and office documents", "Keyword search fails when you do not know the author's exact words",
                      "General AI assistants do not know your documents and can answer without any source"], notes=PROBLEM)
    slide("Solution", ["Upload documents and ask questions in plain language", "Retrieval-augmented generation: find the relevant passages first, then answer from them",
                       "Every answer shows the passages it was built on"], image="chat.jpg", notes=SOLUTION)
    slide("Features", [name for name, _ in FEATURES], size=18, notes=" ".join(f"{name}: {text}" for name, text in FEATURES))
    slide("Architecture", ["Indexing: upload, extract text, split into passages, embed, store in FAISS", "Answering: embed the question, retrieve six passages (FAISS + TF-IDF), prompt Gemini, return answer with citations",
                           "MongoDB keeps documents, passages, vectors, summaries and history"], notes="Walk through the two flows: indexing happens once per document, answering happens for every question.")
    slide("Technology stack", [f"{layer}: {tech}" for layer, tech in STACK], size=16, notes="Name each tool and the job it does in the pipeline.")
    slide("Semantic search", ["Passages ranked by BERT embedding similarity", "Blended 70 / 30 with TF-IDF keyword weight", "Matches text that shares no words with the query"],
          image="search.jpg", notes="Use the rainy season example: the query says rainy season and reduced generation, the passage says monsoon cloud cover and lower output.")
    slide("Summaries and insights", ["One-click summary saved with each document", "Sentiment with a 0-100 score", "Likely intent, recurring themes, TF-IDF key terms"],
          image="insights.jpg", notes="Show the customer feedback sample: mixed sentiment, intent is to report on customer satisfaction and recommend actions.")
    if run and run.get("status") == "completed":
        metrics = run["metrics"]
        results = [f"{metrics['total']} test questions over {len(run.get('documents', []))} documents"] + [f"{label}: {metric_value(metrics, key)}" for key, label, _ in METRICS]
        note = "State how each number is calculated. Answer accuracy is judged by Gemini against expected answers written by hand."
    else:
        results, note = ["Run the evaluation in the app, then download this deck again to fill in the measured results"], "No evaluation run was recorded when this deck was generated."
    slide("Evaluation results", results, image="evaluation.jpg", notes=note, size=18)
    slide("Limitations", LIMITATIONS, size=17, notes="Be direct about what the current version does not do.")
    slide("Future scope", FUTURE, notes="Pick one or two to expand on.")
    slide("Thank you", ["Questions?"], notes="Offer a live demo if time allows.")
    buffer = BytesIO()
    deck.save(buffer)
    return buffer.getvalue()
