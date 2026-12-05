import asyncio
import json
import re
from contextlib import suppress
from io import BytesIO
from fastapi import FastAPI, APIRouter, Query, UploadFile, File, HTTPException
from fastapi.responses import StreamingResponse
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ASCENDING, DESCENDING, IndexModel
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional
import uuid
from datetime import datetime, timezone
from pypdf import PdfReader
from docx import Document
from ai_server import generate_ai_response, stream_ai_response

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

import rag  # noqa: E402

# MongoDB connection
mongo_url = os.getenv('MONGO_URL', 'mongodb://localhost:27017')
client = AsyncIOMotorClient(mongo_url)
db = client[os.getenv('DB_NAME', 'intelliassist')]

# One entry per collection: every field a route filters, sorts or dedupes on. Add the index in the same edit as the query.
INDEXES: dict[str, list[IndexModel]] = {
    "status_checks": [
        IndexModel([("id", ASCENDING)], name="id", unique=True),
        IndexModel([("timestamp", DESCENDING)], name="timestamp_desc"),
    ],
    "documents": [
        IndexModel([("id", ASCENDING)], name="id", unique=True),
        IndexModel([("created_at", DESCENDING)], name="created_at_desc"),
    ],
    "chunks": [
        IndexModel([("document_id", ASCENDING), ("index", ASCENDING)], name="document_index"),
    ],
    "conversations": [
        IndexModel([("created_at", DESCENDING)], name="created_at_desc"),
        IndexModel([("conversation_id", ASCENDING), ("created_at", DESCENDING)], name="conversation_created"),
    ],
    "meta": [
        IndexModel([("id", ASCENDING)], name="id", unique=True),
    ],
}


async def ensure_indexes() -> None:
    for collection, models in INDEXES.items():
        for model in models:  # one at a time so a bad spec skips only itself
            try:
                await db[collection].create_indexes([model])
            except Exception as exc:  # never block boot on an index; the log line names what to fix
                logging.getLogger(__name__).error("ensure_indexes(%s.%s): %s", collection, model.document["name"], exc)

# Create the main app without a prefix
app = FastAPI()

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")


# Define Models
class StatusCheck(BaseModel):
    model_config = ConfigDict(extra="ignore")  # Ignore MongoDB's _id field
    
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    client_name: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class StatusCheckCreate(BaseModel):
    client_name: str

class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=10000)
    document_ids: List[str] = Field(default_factory=list)
    conversation_id: Optional[str] = None

class AnalyzeRequest(BaseModel):
    document_ids: List[str] = Field(default_factory=list)

# Add your routes to the router instead of directly to app
@api_router.get("/")
async def root():
    return {"message": "Research workspace API online"}

def extract_sections(filename: str, raw: bytes) -> list[tuple[Optional[int], str]]:
    suffix = filename.lower().rsplit(".", 1)[-1]
    if suffix == "pdf":
        pages = [(number, (page.extract_text() or "").strip()) for number, page in enumerate(PdfReader(BytesIO(raw)).pages, 1)]
        return [(number, text) for number, text in pages if text]
    if suffix == "docx":
        doc = Document(BytesIO(raw))
        lines = [p.text for p in doc.paragraphs if p.text.strip()]
        lines += [" | ".join(cell.text.strip() for cell in row.cells) for table in doc.tables for row in table.rows]
        text = "\n".join(lines).strip()
    else:
        text = raw.decode("utf-8", errors="ignore").strip()
    return [(None, text)] if text else []

def public_document(doc: dict) -> dict:
    return {"id": doc["id"], "name": doc["name"], "type": doc["type"], "size": doc["size"],
            "characters": doc["characters"], "chunks": doc.get("chunks", 0), "summary": doc.get("summary"),
            "created_at": doc["created_at"], "status": doc.get("status", "ready")}

def citation(number: int, chunk: dict) -> dict:
    return {"n": number, "document_id": chunk["document_id"], "document": chunk["document"],
            "location": chunk["location"], "text": chunk["text"], "score": chunk.get("score")}

def excerpts(chunks: list[dict]) -> str:
    return "\n\n".join(f"[{n}] {chunk['document']} · {chunk['location']}\n{chunk['text']}" for n, chunk in enumerate(chunks, 1))

async def resolve_ids(document_ids: List[str]) -> List[str]:
    query = {"deleted_at": None, "status": {"$nin": ["failed", "processing"]}}
    if not document_ids:
        return []
    query["id"] = {"$in": document_ids}
    return [doc["id"] for doc in await db.documents.find(query, {"_id": 0, "id": 1}).to_list(500)]

async def bump_index() -> None:
    await db.meta.update_one({"id": "rag"}, {"$inc": {"version": 1}}, upsert=True)

async def index_document(doc: dict, sections: list[tuple[Optional[int], str]]) -> int:
    chunks = await asyncio.to_thread(rag.build_chunks, doc, sections)
    if chunks:
        await db.chunks.insert_many(chunks)
    await db.documents.update_one({"id": doc["id"]}, {"$set": {"chunks": len(chunks), "status": "ready"}})
    await bump_index()
    return len(chunks)

def require_ai_key():
    if not os.getenv("GEMINI_API_KEY"):
        raise HTTPException(503, "Set GEMINI_API_KEY in backend/.env")

async def complete(system: str, prompt: str, timeout: int, label: str) -> str:
    require_ai_key()
    try:
        return await asyncio.wait_for(generate_ai_response(prompt, system), timeout=timeout)
    except asyncio.TimeoutError:
        raise HTTPException(504, f"{label} took too long. Please try again.")
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("%s failed: %s", label, exc)
        raise HTTPException(502, f"{label} could not be generated. Please try again.")

@api_router.get("/documents")
async def get_documents():
    docs = await db.documents.find({"deleted_at": None, "status": {"$nin": ["failed", "processing"]}}, {"_id": 0, "text": 0}).sort("created_at", -1).to_list(100)
    return [public_document(doc) for doc in docs]

@api_router.post("/documents/upload")
async def upload_documents(files: List[UploadFile] = File(...)):
    allowed = {"pdf", "txt", "docx"}
    created = []
    for upload in files:
        suffix = upload.filename.lower().rsplit(".", 1)[-1] if upload.filename and "." in upload.filename else ""
        if suffix not in allowed:
            raise HTTPException(400, f"Unsupported file type: {upload.filename}")
        raw = await upload.read(10 * 1024 * 1024 + 1)
        if len(raw) > 10 * 1024 * 1024:
            raise HTTPException(413, "File must not exceed 10 MB")
        try:
            sections = await asyncio.to_thread(extract_sections, upload.filename, raw)
        except Exception:
            raise HTTPException(422, f"Could not read {upload.filename}. The file may be damaged or protected.")
        if not sections:
            raise HTTPException(422, f"No readable text found in {upload.filename}. Scanned or image-only files are not supported.")
        text = "\n\n".join(section for _, section in sections)
        if len(text.encode("utf-8")) > 10 * 1024 * 1024:
            raise HTTPException(413, "Extracted text must not exceed 10 MB")
        doc = {"id": str(uuid.uuid4()), "name": upload.filename, "type": suffix.upper(), "size": len(raw),
               "characters": len(text), "text": text, "status": "processing", "created_at": datetime.now(timezone.utc).isoformat()}
        await db.documents.insert_one(dict(doc))
        try:
            doc["chunks"] = await index_document(doc, sections)
            doc["status"] = "ready"
        except Exception:
            logger.exception("Indexing failed")
            await db.chunks.delete_many({"document_id": doc["id"]})
            await db.documents.update_one({"id": doc["id"]}, {"$set": {"status": "failed"}})
            await bump_index()
            raise HTTPException(503, "Document indexing failed. Please retry.")
        created.append(public_document(doc))
    return created

@api_router.delete("/documents/{document_id}")
async def delete_document(document_id: str):
    removed_at = datetime.now(timezone.utc).isoformat()
    result = await db.documents.update_one({"id": document_id, "deleted_at": None}, {"$set": {"deleted_at": removed_at}})
    if not result.modified_count:
        raise HTTPException(404, "Document not found")
    await db.chunks.update_many({"document_id": document_id}, {"$set": {"deleted_at": removed_at}})
    await bump_index()
    return {"id": document_id, "deleted": True}

@api_router.post("/documents/{document_id}/summary")
async def summarize_document(document_id: str, refresh: bool = False):
    doc = await db.documents.find_one({"id": document_id, "deleted_at": None}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Document not found")
    if doc.get("summary") and not refresh:
        return {"id": document_id, "summary": doc["summary"]}
    await rag.index.sync(db)
    text = doc["text"] if doc["characters"] <= 30000 else "\n\n".join(chunk["text"] for chunk in rag.index.sample([document_id], 34))
    partial = "" if doc["characters"] <= 30000 else " These are evenly spaced excerpts of a longer document."
    prompt = f"Summarise the document '{doc['name']}' in one short overview paragraph followed by 4-6 key points, each on its own line starting with '- '. Use plain text without markdown emphasis. Use only the text below.{partial}\n\n{text}"
    summary = await complete("You are a careful research analyst. Use only the supplied document.", prompt, 75, "Summary")
    await db.documents.update_one({"id": document_id}, {"$set": {"summary": summary}})
    return {"id": document_id, "summary": summary}

@api_router.post("/search")
async def search_documents(request: ChatRequest):
    await rag.index.sync(db)
    ids = await resolve_ids(request.document_ids)
    if not ids:
        raise HTTPException(400, "Select at least one available document.")
    hits = [hit for hit in await asyncio.to_thread(rag.index.search, request.question, ids, 8) if hit["semantic_score"] >= 0.2 or hit["keyword_score"] > 0]
    return {"query": request.question, "results": [{**citation(n, hit), "semantic_score": hit["semantic_score"], "keyword_score": hit["keyword_score"]} for n, hit in enumerate(hits, 1)]}

@api_router.post("/analyze")
async def analyze_documents(request: AnalyzeRequest):
    await rag.index.sync(db)
    ids = await resolve_ids(request.document_ids)
    if not ids:
        raise HTTPException(400, "Select at least one available document.")
    chunks = rag.index.sample(ids, 14)
    if not chunks:
        raise HTTPException(400, "Select at least one source with readable text.")
    prompt = ("Analyze the numbered research excerpts. Return valid JSON only with keys summary (string, 2-3 sentences), "
              "sentiment (one of Positive, Neutral, Mixed, Concern), sentiment_score (number 0-100, higher is more positive), "
              "intent (string: the main purpose of the material), themes (array of 3 short strings), "
              "citations (array of the excerpt numbers you relied on). Do not invent facts.\n\n" + excerpts(chunks))
    raw = await complete("You are a careful research analyst. Use only supplied sources and return concise grounded JSON.", prompt, 75, "Insights")
    raw = raw.replace("```json", "").replace("```", "").strip()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        raise HTTPException(502, "AI returned invalid insights. Please retry.")
    if (not isinstance(data, dict) or not isinstance(data.get("summary"), str)
            or data.get("sentiment") not in ("Positive", "Neutral", "Mixed", "Concern")
            or not isinstance(data.get("sentiment_score"), (int, float))
            or not 0 <= data["sentiment_score"] <= 100
            or not isinstance(data.get("intent"), str)
            or not isinstance(data.get("themes"), list)
            or not all(isinstance(theme, str) for theme in data["themes"])
            or not isinstance(data.get("citations"), list)):
        raise HTTPException(502, "AI returned invalid insights. Please retry.")
    numbers = [n for n in data.get("citations", []) if isinstance(n, int) and 1 <= n <= len(chunks)]
    data["citations"] = [citation(n, chunks[n - 1]) for n in dict.fromkeys(numbers)]
    data["key_terms"] = await asyncio.to_thread(rag.index.key_terms, ids)
    return data

@api_router.post("/chat/stream")
async def chat_stream(request: ChatRequest):
    await rag.index.sync(db)
    ids = await resolve_ids(request.document_ids)
    if not ids:
        raise HTTPException(400, "Select at least one available document.")
    hits = [hit for hit in await asyncio.to_thread(rag.index.search, request.question, ids, 6)
            if hit["semantic_score"] >= 0.2 or hit["keyword_score"] > 0]
    citations = [citation(n, hit) for n, hit in enumerate(hits, 1)]
    session_id = request.conversation_id or str(uuid.uuid4())
    turns = await db.conversations.find({"conversation_id": session_id, "document_ids": {"$all": ids, "$size": len(ids)}}, {"_id": 0}).sort("created_at", -1).limit(3).to_list(3)
    history = "".join(f"EARLIER QUESTION: {turn['question']}\nEARLIER ANSWER: {turn['answer']}\n\n" for turn in reversed(turns))
    prompt = rag.RAG_PROMPT.format(history=history, question=request.question, context=excerpts(hits) or "(no matching excerpts were found)")
    require_ai_key()
    async def event_generator():
        full = []
        yield f"data: {json.dumps({'type': 'sources', 'sources': citations})}\n\n"
        try:
            async for text in stream_ai_response(prompt, "You are Atlas, a grounded research assistant. Never fabricate citations or information."):
                full.append(text)
                yield f"data: {json.dumps({'type': 'delta', 'content': text})}\n\n"
            answer = "".join(full)
            used = {int(n) for group in re.findall(r"\[([\d,\s]+)\]", answer) for n in re.findall(r"\d+", group)}
            cited = [item for item in citations if item["n"] in used]
            await db.conversations.insert_one({"id": str(uuid.uuid4()), "conversation_id": session_id, "question": request.question, "answer": answer, "citations": cited, "document_ids": ids, "created_at": datetime.now(timezone.utc).isoformat()})
            yield f"data: {json.dumps({'type': 'done', 'conversation_id': session_id, 'sources': cited})}\n\n"
        except Exception as exc:
            logger.error("chat failed: %s", exc)
            yield f"data: {json.dumps({'type': 'error', 'content': 'Atlas could not finish this answer. Please try again.'})}\n\n"
    return StreamingResponse(event_generator(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

@api_router.get("/conversations")
async def get_conversations():
    return await db.conversations.find({}, {"_id": 0}).sort("created_at", -1).limit(30).to_list(30)

@api_router.post("/status", response_model=StatusCheck)
async def create_status_check(input: StatusCheckCreate):
    status_dict = input.model_dump()
    status_obj = StatusCheck(**status_dict)
    
    # Convert to dict and serialize datetime to ISO string for MongoDB
    doc = status_obj.model_dump()
    doc['timestamp'] = doc['timestamp'].isoformat()
    
    _ = await db.status_checks.insert_one(doc)
    return status_obj

@api_router.get("/status", response_model=List[StatusCheck])
async def get_status_checks(limit: int = Query(20, ge=1, le=100)):
    # Exclude MongoDB's _id field from the query results
    status_checks = await db.status_checks.find({}, {"_id": 0}).sort("timestamp", -1).limit(limit).to_list(limit)
    
    # Convert ISO string timestamps back to datetime objects
    for check in status_checks:
        if isinstance(check['timestamp'], str):
            check['timestamp'] = datetime.fromisoformat(check['timestamp'])
    
    return status_checks

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=False,
    allow_origins=os.environ.get('CORS_ORIGINS', 'http://localhost:3000,http://127.0.0.1:3000').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

async def prepare_rag() -> None:
    await ensure_indexes()
    try:
        await asyncio.to_thread(rag.embedder)
        async for doc in db.documents.find({"chunks": {"$exists": False}, "deleted_at": None, "status": {"$nin": ["failed", "processing"]}}, {"_id": 0}):
            await index_document(doc, [(None, doc.get("text", ""))])
        await rag.index.sync(db)
    except Exception as exc:
        logger.error("prepare_rag: %s", exc)

@app.on_event("startup")
async def start_index_build():
    app.state.index_task = asyncio.create_task(prepare_rag())  # background: model load and index build must not block boot

@app.on_event("shutdown")
async def shutdown_db_client():
    app.state.index_task.cancel()  # stop a build still running before its client closes
    with suppress(asyncio.CancelledError):
        await app.state.index_task
    client.close()
