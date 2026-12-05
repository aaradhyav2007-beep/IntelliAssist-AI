# IntelliAssist AI (Atlas) — Multi-Document AI Research Assistant

## Original problem statement
Capstone brief "IntelliAssist AI: Smart Document AI Assistant": upload PDF/TXT/DOCX, AI chatbot with RAG, semantic search using embeddings, text summarisation, sentiment & intent analysis, source citation display, conversation history, Streamlit web interface. Named stack: Streamlit, Python, LangChain, Hugging Face, OpenAI/Gemini, TF-IDF, BERT embeddings, FAISS/ChromaDB, Streamlit Cloud/Render. Deliverables: GitHub repo, PPT, 3–5 min demo video, evaluation report, final report.
User instruction (2026-11-30): use everything the brief names; where not possible use an equivalent.

## Architecture
- React frontend (`frontend/src/App.js`) + FastAPI backend (`backend/server.py`, `backend/rag.py`) + MongoDB. No login.
- Upload → extract (pypdf per page, python-docx incl. tables, UTF-8) → LangChain RecursiveCharacterTextSplitter (900/150) → all-MiniLM-L6-v2 embeddings via fastembed → chunks + vectors stored in Mongo `chunks`.
- In-memory LangChain FAISS index (cosine) rebuilt from Mongo whenever `meta.rag.version` changes.
- Search: FAISS semantic score blended 70/30 with scikit-learn TF-IDF; shown only if semantic ≥ 0.2 or keyword > 0.
- Chat: top 6 passages + last 3 turns → LangChain PromptTemplate → Gemini 3.1 Pro Preview (emergentintegrations, Emergent key) streamed over SSE (`sources`, `delta`, `done` with cited sources only).
- Summary: `POST /api/documents/{id}/summary?refresh=` saved on the document. Insights: `POST /api/analyze` (summary, sentiment, score, intent, themes, citations, TF-IDF key terms), 75s timeout → 504 with retry state.
- Documents and chunks are soft-deleted (`deleted_at`).
- `streamlit_app/app.py`: Streamlit UI over the same API (needs `BACKEND_URL`); own requirements file, tested in a separate venv (Streamlit conflicts with the backend's Starlette version, keep it out of backend requirements).
- Embedding model cache: `backend/.model_cache` (git-ignored, downloads on first start).

## Implemented
- 2026-11-30: First build (UI, upload, keyword search, context-stuffed chat, insights).
- 2026-11-30: Real RAG rebuild: embeddings, FAISS, LangChain, TF-IDF, per-passage citations with page numbers, saved summaries, history with answers and citations, Streamlit UI, soft delete. Tested: iteration_2 (backend 14/14, frontend flows pass), PDF/DOCX/TXT uploads verified.

## Differences from the brief
- Main hosted UI is React; Streamlit UI exists as code but is not hosted on this platform.
- Embeddings run through fastembed (ONNX) rather than the transformers/torch runtime.
- LLM call goes through emergentintegrations, not LangChain's chat model class.
- Not deployed to Streamlit Cloud/Render.

## Backlog
- P1: Deliverables — final report, evaluation report (retrieval/answer quality on sample questions), PPT outline, demo script.
- P1: Host the Streamlit UI (Streamlit Cloud) against a deployed backend.
- P2: Render markdown in answers; delete conversations; OCR for scanned PDFs.
- P2: Accounts, sharing, export, more formats.

## Open review notes (iteration_2)
- Summary for >30k-char documents has no guard if the index has no chunks for it.
