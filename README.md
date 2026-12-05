# IntelliAssist AI — Smart Document AI Assistant

Upload PDF, TXT and DOCX documents, then chat with them, search them by meaning, summarise them, and read their sentiment and intent. Every answer shows the passages it was built from.
<img width="1466" height="835" alt="Screenshot 2026-12-05 at 4 10 16 PM" src="https://github.com/user-attachments/assets/ef2032de-4c7d-42f4-8c23-c3eee8340c9b" />.   <img width="1463" height="827" alt="Screenshot 2026-12-05 at 4 12 22 PM" src="https://github.com/user-attachments/assets/0d4687d2-e107-4718-9fe3-46a455d07635" />.  <img width="1469" height="835" alt="Screenshot 2026-12-05 at 4 12 03 PM" src="https://github.com/user-attachments/assets/f9ee20b0-d1f2-40ca-ac69-5f64d329a981" />.  <img width="1470" height="839" alt="Screenshot 2026-12-05 at 4 13 14 PM" src="https://github.com/user-attachments/assets/c88c2d40-f8d8-4197-8c7f-4969c3e860b8" />
<img width="1470" height="833" alt="Screenshot 2026-12-05 at 4 13 23 PM" src="https://github.com/user-attachments/assets/c122af71-3ccd-489e-8a7c-d704fe5e6891" />



## How it maps to the project brief

| Brief | Implementation |
|---|---|
| Document upload (PDF/TXT/DOCX) | `pypdf`, `python-docx`, UTF-8 text (`backend/server.py`) |
| Extract and preprocess text | LangChain `RecursiveCharacterTextSplitter`, 900-character passages with 150 overlap (`backend/rag.py`) |
| BERT embeddings (Hugging Face) | `sentence-transformers/all-MiniLM-L6-v2`, run locally through `fastembed` (ONNX) |
| Vector DB | FAISS via LangChain's `FAISS` vector store; passages and vectors are persisted in MongoDB and the index is rebuilt from them |
| TF-IDF | scikit-learn `TfidfVectorizer`: blended into search ranking (70% meaning, 30% keywords) and used for key terms |
| RAG pipeline using LangChain | retrieve top passages → LangChain `PromptTemplate` → Gemini, streamed |
| LLM | Gemini (configurable model) |
| Summarisation, sentiment and intent | `/api/documents/{id}/summary`, `/api/analyze` |
| Source citation display | numbered passages with document name and page |
| Conversation history | stored in MongoDB with answers and citations |
| Streamlit web interface | `streamlit_app/app.py` (calls the same backend). A React interface in `frontend/` offers the same features |

## Run the Streamlit interface

```
pip install -r streamlit_app/requirements.txt
BACKEND_URL=<backend address> streamlit run streamlit_app/app.py
```

On Streamlit Cloud, set `BACKEND_URL` as a secret and point the app at `streamlit_app/app.py`.

## Backend

FastAPI + MongoDB. Needs `MONGO_URL`, `DB_NAME` and `GEMINI_API_KEY` in the environment. The embedding model (about 90 MB) downloads on first start.

## Local setup (MacBook, Python 3.11 and Node 22)

Install and start MongoDB locally, or use a MongoDB Atlas connection URI. Get a Gemini API key from Google AI Studio. Open a terminal in this project folder.

```bash
cd backend
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit backend/.env and enter your GEMINI_API_KEY and MongoDB URI if needed. GEMINI_MODEL is configurable; choose a model available to your account.

```bash
python -m uvicorn server:app --host 127.0.0.1 --port 8000
```

In another terminal, from the project folder:

```bash
cd frontend
cp .env.example .env
corepack enable
yarn install
yarn start
```

Open http://localhost:3000. The embedding model downloads on first use. For Streamlit, use the instructions above with BACKEND_URL=http://localhost:8000.

Run integration tests with the backend running and a configured API key: `cd backend && python -m pytest backend_test.py`. Use a disposable database for tests.

## Revision notes and limitations

Fixed import casing, health plugin paths, environment defaults, Gemini SDK integration, upload size limits, indexing failure handling, search filtering and test fixtures. Removed frontend telemetry scripts and duplicate root package files. The existing UI design is retained. No authentication is implemented: keep this application local and do not expose it publicly. Documents and excerpts sent to Gemini are processed by the external AI service.

Validation: Python syntax compilation, CRACO JavaScript syntax check and collection of 14 integration tests passed. Dependency installation, React build, MongoDB, Gemini calls and live integration tests have not been verified in this environment. Dependency ranges and model availability may require adjustment.

## Submission revision

The shared Gemini helper now handles streaming and non-streaming requests, retries transient errors and falls back before any output is emitted. Empty source selections are rejected; prior conversation context is limited to the same selected documents. Keyword-only matches can enter hybrid ranking. Invalid AI insights return a retryable error rather than fabricated neutral scores.

The ZIP excludes local environments, credentials, installed dependencies, model caches and historical automation logs. Copy the example environment files as described above. Rotate any previously exposed Gemini key. The application remains a local single-user demo without authentication; do not publish it as a multi-user service.

First run requires internet access for dependency installation, model download and Gemini. Use a fresh disposable MongoDB database for integration tests. Historical test reports are not evidence of this revision passing.
