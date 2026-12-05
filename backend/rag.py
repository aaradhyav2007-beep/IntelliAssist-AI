import asyncio
import threading
import uuid
from pathlib import Path

import numpy as np
from langchain_community.embeddings.fastembed import FastEmbedEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_community.vectorstores.utils import DistanceStrategy
from langchain_core.prompts import PromptTemplate
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sklearn.feature_extraction.text import TfidfVectorizer

EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

RAG_PROMPT = PromptTemplate.from_template(
    "Answer the question using only the numbered source excerpts below. "
    "Cite the excerpts you rely on inline as [1], [2]. "
    "If the excerpts do not support an answer, say so clearly instead of guessing.\n\n"
    "{history}QUESTION: {question}\n\nSOURCE EXCERPTS:\n{context}"
)

_splitter = RecursiveCharacterTextSplitter(chunk_size=900, chunk_overlap=150)
_embedder = None
_embedder_lock = threading.Lock()


def embedder() -> FastEmbedEmbeddings:
    global _embedder
    with _embedder_lock:
        if _embedder is None:
            _embedder = FastEmbedEmbeddings(model_name=EMBED_MODEL, cache_dir=str(Path(__file__).parent / ".model_cache"))
    return _embedder


def build_chunks(document: dict, sections: list[tuple[int | None, str]]) -> list[dict]:
    pieces = [(page, piece) for page, text in sections for piece in _splitter.split_text(text)]
    if not pieces:
        return []
    vectors = embedder().embed_documents([piece for _, piece in pieces])
    return [
        {"id": str(uuid.uuid4()), "document_id": document["id"], "document": document["name"], "index": index,
         "location": f"Page {page}" if page else f"Passage {index + 1}", "text": piece, "embedding": [float(v) for v in vector]}
        for index, ((page, piece), vector) in enumerate(zip(pieces, vectors))
    ]


class VectorIndex:
    def __init__(self):
        self.version = None
        self.chunks: list[dict] = []
        self.store: FAISS | None = None
        self.lock = asyncio.Lock()

    async def sync(self, db) -> None:
        meta = await db.meta.find_one({"id": "rag"}, {"_id": 0}) or {}
        version = meta.get("version", 0)
        if version == self.version:
            return
        async with self.lock:
            rows = await db.chunks.find({"deleted_at": None}, {"_id": 0}).sort([("document_id", 1), ("index", 1)]).to_list(None)
            self.store = await asyncio.to_thread(self._build, rows) if rows else None
            self.chunks = [{k: v for k, v in row.items() if k != "embedding"} for row in rows]
            self.version = version

    @staticmethod
    def _build(rows: list[dict]) -> FAISS:
        return FAISS.from_embeddings(
            [(row["text"], row["embedding"]) for row in rows], embedder(),
            metadatas=[{"id": row["id"], "document_id": row["document_id"]} for row in rows],
            distance_strategy=DistanceStrategy.MAX_INNER_PRODUCT, normalize_L2=True,
        )

    def pool(self, document_ids: list[str]) -> list[dict]:
        allowed = set(document_ids)
        return [chunk for chunk in self.chunks if chunk["document_id"] in allowed]

    def search(self, query: str, document_ids: list[str], k: int = 6) -> list[dict]:
        pool = self.pool(document_ids)
        if not pool or not self.store:
            return []
        allowed = set(document_ids)
        hits = self.store.similarity_search_with_score(
            query, k=min(len(pool), 30), fetch_k=len(self.chunks), filter=lambda meta: meta["document_id"] in allowed)
        semantic = {doc.metadata["id"]: max(float(score), 0.0) for doc, score in hits}
        try:
            vectorizer = TfidfVectorizer(stop_words="english")
            matrix = vectorizer.fit_transform([chunk["text"] for chunk in pool])
            keyword = (matrix @ vectorizer.transform([query]).T).toarray().ravel()
        except ValueError:
            keyword = np.zeros(len(pool))
        results = []
        for chunk, kw in zip(pool, keyword):
            sem = semantic.get(chunk["id"])
            if sem is None and kw <= 0:
                continue
            sem = sem or 0.0
            results.append({**chunk, "semantic_score": round(sem, 3), "keyword_score": round(float(kw), 3),
                            "score": round(0.7 * sem + 0.3 * float(kw), 3)})
        results.sort(key=lambda item: item["score"], reverse=True)
        return results[:k]

    def sample(self, document_ids: list[str], limit: int) -> list[dict]:
        pool = self.pool(document_ids)
        if len(pool) <= limit:
            return pool
        step = len(pool) / limit
        return [pool[int(i * step)] for i in range(limit)]

    def key_terms(self, document_ids: list[str], count: int = 8) -> list[str]:
        pool = self.pool(document_ids)
        if not pool:
            return []
        try:
            vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z]{2,}\b")
            weights = np.asarray(vectorizer.fit_transform([chunk["text"] for chunk in pool]).sum(axis=0)).ravel()
        except ValueError:
            return []
        names = vectorizer.get_feature_names_out()
        return [str(names[i]) for i in weights.argsort()[::-1][:count]]


index = VectorIndex()
