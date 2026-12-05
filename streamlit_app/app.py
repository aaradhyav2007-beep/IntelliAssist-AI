"""Streamlit interface for IntelliAssist AI. Talks to the FastAPI RAG backend over HTTP."""
import json
import os

import requests
import streamlit as st

try:
    secret_url = st.secrets.get("BACKEND_URL")
except (FileNotFoundError, KeyError):
    secret_url = None
BACKEND_URL = (os.getenv("BACKEND_URL") or secret_url or "http://localhost:8000").rstrip("/")
API = f"{BACKEND_URL}/api"

st.set_page_config(page_title="IntelliAssist AI", page_icon=":books:", layout="wide")


def call(method: str, path: str, **kwargs):
    try:
        response = requests.request(method, f"{API}{path}", timeout=120, **kwargs)
    except requests.Timeout as exc:
        raise RuntimeError("Backend request timed out.") from exc
    except requests.RequestException as exc:
        raise RuntimeError("Cannot connect to the backend. Check that it is running.") from exc
    if not response.ok:
        detail = response.json().get("detail", response.text) if response.headers.get("content-type", "").startswith("application/json") else response.text
        raise RuntimeError(detail)
    return response.json()


def show_sources(sources):
    if not sources:
        st.caption("No passages cited.")
        return
    with st.expander(f"Sources ({len(sources)})"):
        for source in sources:
            st.markdown(f"**[{source['n']}] {source['document']} · {source['location']}**")
            st.caption(source["text"])


def stream_answer(question: str, document_ids: list, holder: dict):
    body = {"question": question, "document_ids": document_ids, "conversation_id": st.session_state.get("conversation_id")}
    with requests.post(f"{API}/chat/stream", json=body, stream=True, timeout=180) as response:
        response.raise_for_status()
        for line in response.iter_lines(decode_unicode=True):
            if not line or not line.startswith("data: "):
                continue
            event = json.loads(line[6:])
            if event["type"] == "sources":
                holder["sources"] = event["sources"]
            elif event["type"] == "delta":
                yield event["content"]
            elif event["type"] == "done":
                st.session_state["conversation_id"] = event["conversation_id"]
                holder["sources"] = event["sources"]
            elif event["type"] == "error":
                yield event["content"]


st.session_state.setdefault("messages", [])
st.session_state.setdefault("upload_round", 0)

with st.sidebar:
    st.title("IntelliAssist AI")
    st.caption("Smart Document AI Assistant")
    uploads = st.file_uploader("Upload documents", type=["pdf", "txt", "docx"], accept_multiple_files=True, key=f"uploader-{st.session_state['upload_round']}")
    if uploads and st.button("Add to library", type="primary"):
        try:
            with st.spinner("Reading and indexing..."):
                call("POST", "/documents/upload", files=[("files", (item.name, item.getvalue())) for item in uploads])
            st.session_state["upload_round"] += 1
            st.rerun()
        except RuntimeError as error:
            st.error(str(error))

    try:
        documents = call("GET", "/documents")
    except RuntimeError as error:
        st.error(str(error))
        st.stop()
    st.subheader("Library")
    selected = []
    for doc in documents:
        left, right = st.columns([5, 1])
        if left.checkbox(f"{doc['name']} ({doc['chunks']} passages)", value=True, key=f"select-{doc['id']}"):
            selected.append(doc["id"])
        if right.button("✕", key=f"remove-{doc['id']}", help="Remove this document"):
            call("DELETE", f"/documents/{doc['id']}")
            st.rerun()
    if not documents:
        st.info("Upload a PDF, TXT, or DOCX file to begin.")

chat_tab, search_tab, summary_tab, insight_tab, history_tab = st.tabs(["Chat", "Semantic search", "Summaries", "Sentiment & intent", "History"])

with chat_tab:
    for message in st.session_state["messages"]:
        with st.chat_message(message["role"]):
            st.write(message["content"])
            if message["role"] == "assistant":
                show_sources(message.get("sources"))
    question = st.chat_input("Ask a question about your documents", disabled=not selected)
    if question:
        st.session_state["messages"].append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.write(question)
        with st.chat_message("assistant"):
            holder = {}
            try:
                answer = st.write_stream(stream_answer(question, selected, holder))
            except requests.RequestException:
                answer = "The assistant could not be reached. Please try again."
                st.error(answer)
            show_sources(holder.get("sources"))
        st.session_state["messages"].append({"role": "assistant", "content": answer, "sources": holder.get("sources")})

with search_tab:
    query = st.text_input("Search by meaning", placeholder="What risks are mentioned?")
    if query and selected:
        for result in call("POST", "/search", json={"question": query, "document_ids": selected})["results"]:
            st.markdown(f"**{result['document']} · {result['location']}** — {round(result['semantic_score'] * 100)}% meaning, {round(result['keyword_score'] * 100)}% keywords")
            st.write(result["text"])
            st.divider()

with summary_tab:
    for doc in [item for item in documents if item["id"] in selected]:
        st.subheader(doc["name"])
        if doc.get("summary"):
            st.write(doc["summary"])
        if st.button("Regenerate summary" if doc.get("summary") else "Summarise", key=f"summary-{doc['id']}"):
            try:
                with st.spinner("Summarising..."):
                    call("POST", f"/documents/{doc['id']}/summary", params={"refresh": bool(doc.get("summary"))})
                st.rerun()
            except RuntimeError as error:
                st.error(str(error))

with insight_tab:
    if st.button("Run analysis", disabled=not selected):
        try:
            with st.spinner("Analysing selected documents..."):
                st.session_state["analysis"] = call("POST", "/analyze", json={"document_ids": selected})
        except RuntimeError as error:
            st.error(str(error))
    analysis = st.session_state.get("analysis")
    if analysis:
        st.write(analysis["summary"])
        left, right = st.columns(2)
        left.metric("Sentiment", analysis.get("sentiment", "Neutral"), f"{analysis.get('sentiment_score', 50)}/100")
        right.markdown(f"**Intent**\n\n{analysis.get('intent', '')}")
        st.markdown("**Themes:** " + ", ".join(analysis.get("themes", [])))
        st.markdown("**Key terms (TF-IDF):** " + ", ".join(analysis.get("key_terms", [])))
        show_sources(analysis.get("citations"))

with history_tab:
    try:
        turns = call("GET", "/conversations")
    except RuntimeError as error:
        st.error(str(error))
        turns = []
    for turn in turns:
        with st.expander(turn["question"]):
            st.caption(turn["created_at"])
            st.write(turn["answer"])
            show_sources(turn.get("citations"))
