import { useEffect, useMemo, useRef, useState } from "react";
import axios from "axios";
import { FileText, FileUp, Search, Sparkles, MessageSquare, History, Trash2, Check, ChevronRight, ChevronDown, Send, Loader2, BookOpen, X, Activity, RefreshCw } from "lucide-react";
import "@/app.css";

const API = `${(process.env.REACT_APP_BACKEND_URL || "http://localhost:8000").replace(/\/$/, "")}/api`;

const navItems = [
  { id: "chat", label: "Ask Atlas", icon: MessageSquare },
  { id: "search", label: "Semantic search", icon: Search },
  { id: "summary", label: "Summaries", icon: BookOpen },
  { id: "insights", label: "Insights", icon: Activity },
  { id: "history", label: "History", icon: History },
];

const formatBytes = (bytes) => bytes > 1000000 ? `${(bytes / 1000000).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1000))} KB`;
const passages = (count) => `${count} passage${count === 1 ? "" : "s"}`;
const errorText = (error, fallback) => typeof error.response?.data?.detail === "string" ? error.response.data.detail : fallback;

function App() {
  const [documents, setDocuments] = useState([]);
  const [selected, setSelected] = useState([]);
  const [activeTab, setActiveTab] = useState("chat");
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState([]);
  const [isThinking, setIsThinking] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [conversationId, setConversationId] = useState(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchState, setSearchState] = useState({ results: [], searched: false, loading: false });
  const [summarizing, setSummarizing] = useState([]);
  const [analysis, setAnalysis] = useState(null);
  const [history, setHistory] = useState([]);
  const [notice, setNotice] = useState("");
  const fileRef = useRef(null);

  const selectedDocs = useMemo(() => documents.filter((doc) => selected.includes(doc.id)), [documents, selected]);

  useEffect(() => { loadDocuments(); loadHistory(); }, []);
  useEffect(() => { if (notice) { const timer = setTimeout(() => setNotice(""), 5000); return () => clearTimeout(timer); } }, [notice]);

  async function loadDocuments() {
    try { const { data } = await axios.get(`${API}/documents`); setDocuments(data); setSelected(data.map((doc) => doc.id)); }
    catch { setNotice("Could not load your document library."); }
  }
  async function loadHistory() { try { const { data } = await axios.get(`${API}/conversations`); setHistory(data); } catch { /* empty history is a valid first state */ } }
  function toggleDocument(id) { setSelected((current) => current.includes(id) ? current.filter((item) => item !== id) : [...current, id]); }
  function selectAll() { setSelected(selected.length === documents.length ? [] : documents.map((doc) => doc.id)); }
  const updateLast = (change) => setMessages((current) => current.map((message, index) => index === current.length - 1 ? { ...message, ...change(message) } : message));

  async function handleUpload(event) {
    const files = Array.from(event.target.files || []);
    if (!files.length) return;
    const body = new FormData(); files.forEach((file) => body.append("files", file));
    setIsUploading(true);
    try {
      const { data } = await axios.post(`${API}/documents/upload`, body);
      setDocuments((current) => [...data, ...current]); setSelected((current) => [...data.map((doc) => doc.id), ...current]);
      setNotice(`${data.length} source${data.length === 1 ? "" : "s"} added and indexed.`);
    } catch (error) { setNotice(errorText(error, "Upload failed. Please try another file.")); loadDocuments(); }
    setIsUploading(false);
    event.target.value = "";
  }
  async function removeDocument(id) {
    try { await axios.delete(`${API}/documents/${id}`); setDocuments((current) => current.filter((doc) => doc.id !== id)); setSelected((current) => current.filter((item) => item !== id)); setNotice("Source removed from this workspace."); }
    catch { setNotice("Could not remove that source."); }
  }

  async function askQuestion(event) {
    event?.preventDefault();
    if (!question.trim() || !selected.length || isThinking) return;
    const prompt = question.trim(); setQuestion(""); setIsThinking(true); setActiveTab("chat");
    setMessages((current) => [...current, { role: "user", content: prompt }, { role: "assistant", content: "", sources: [], streaming: true }]);
    try {
      const response = await fetch(`${API}/chat/stream`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question: prompt, document_ids: selected, conversation_id: conversationId }) });
      if (!response.ok) throw new Error("AI request failed");
      const reader = response.body.getReader(); const decoder = new TextDecoder(); let buffer = "";
      while (true) {
        const { value, done } = await reader.read(); if (done) break; buffer += decoder.decode(value, { stream: true });
        const blocks = buffer.split("\n\n"); buffer = blocks.pop() || "";
        blocks.forEach((block) => {
          const line = block.split("\n").find((item) => item.startsWith("data: ")); if (!line) return;
          const payload = JSON.parse(line.slice(6));
          if (payload.type === "sources") updateLast(() => ({ sources: payload.sources }));
          if (payload.type === "delta") updateLast((message) => ({ content: message.content + payload.content }));
          if (payload.type === "done") { setConversationId(payload.conversation_id); updateLast(() => ({ sources: payload.sources })); }
          if (payload.type === "error") updateLast((message) => ({ content: message.content || payload.content, failed: true }));
        });
      }
      updateLast(() => ({ streaming: false })); loadHistory();
    } catch { updateLast(() => ({ content: "I couldn't reach Atlas right now. Please try again.", streaming: false, failed: true })); }
    setIsThinking(false);
  }

  async function runSearch(event) {
    event?.preventDefault();
    if (!searchQuery.trim() || !selected.length) return;
    setSearchState((current) => ({ ...current, loading: true }));
    try { const { data } = await axios.post(`${API}/search`, { question: searchQuery, document_ids: selected }); setSearchState({ results: data.results, searched: true, loading: false }); }
    catch { setNotice("Search could not be completed."); setSearchState((current) => ({ ...current, loading: false })); }
  }
  async function summarize(id, refresh = false) {
    setSummarizing((current) => [...current, id]);
    try { const { data } = await axios.post(`${API}/documents/${id}/summary`, null, { params: { refresh } }); setDocuments((current) => current.map((doc) => doc.id === id ? { ...doc, summary: data.summary } : doc)); }
    catch (error) { setNotice(errorText(error, "Summary could not be generated.")); }
    setSummarizing((current) => current.filter((item) => item !== id));
  }
  async function runAnalysis() {
    if (!selected.length) return;
    setAnalysis({ loading: true });
    try { const { data } = await axios.post(`${API}/analyze`, { document_ids: selected }); setAnalysis(data); }
    catch (error) { setAnalysis({ error: errorText(error, "Insights could not be generated. Please try again.") }); }
  }
  function quickPrompt(text) { setQuestion(text); setActiveTab("chat"); }

  return <div className="app-shell">
    <aside className="sidebar" data-testid="document-sidebar">
      <div className="brand-row"><div className="brand-mark"><Sparkles size={17} /></div><span data-testid="app-name">atlas<span className="brand-dot">.</span></span><span className="beta-chip">research</span></div>
      <div className="sidebar-intro"><p className="eyebrow">YOUR WORKSPACE</p><h1 data-testid="workspace-title">Make sense<br />of the noise.</h1><p className="intro-copy">Upload sources, ask sharper questions, and keep the evidence close.</p></div>
      <div className="library-heading"><div><p className="eyebrow">SOURCE LIBRARY</p><p className="library-count" data-testid="source-count">{documents.length} sources <span>·</span> {selected.length} selected</p></div><button className="icon-button" onClick={selectAll} aria-label="Select all sources" data-testid="select-all-sources"><Check size={16} /></button></div>
      <input ref={fileRef} type="file" accept=".pdf,.txt,.docx" multiple hidden onChange={handleUpload} data-testid="document-upload-input" />
      <button className="upload-button" onClick={() => fileRef.current?.click()} disabled={isUploading} data-testid="upload-documents-button">{isUploading ? <Loader2 size={16} className="spin" /> : <FileUp size={16} />} {isUploading ? "Reading and indexing..." : "Add sources"}</button>
      <div className="source-list" data-testid="source-list">
        {documents.length === 0 && <div className="empty-sources" data-testid="empty-source-state"><div className="empty-icon"><FileText size={20} /></div><p>No sources yet</p><span>PDF, TXT, or DOCX</span></div>}
        {documents.map((doc) => <div className={`source-item ${selected.includes(doc.id) ? "selected" : ""}`} key={doc.id} data-testid={`source-item-${doc.id}`}><button className="source-check" onClick={() => toggleDocument(doc.id)} aria-label={`Select ${doc.name}`} data-testid={`select-source-${doc.id}`}>{selected.includes(doc.id) && <Check size={13} />}</button><div className="file-type">{doc.type}</div><div className="source-meta"><p>{doc.name}</p><span data-testid={`source-meta-${doc.id}`}>{formatBytes(doc.size)} · {passages(doc.chunks)}</span></div><button className="remove-button" onClick={() => removeDocument(doc.id)} aria-label={`Remove ${doc.name}`} data-testid={`remove-source-${doc.id}`}><Trash2 size={14} /></button></div>)}
      </div>
      <div className="sidebar-footer"><div className="status-light" /> <span data-testid="workspace-status">Workspace ready</span><span className="footer-count">{selected.length}/{documents.length}</span></div>
    </aside>
    <main className="main-content">
      <header className="topbar"><div className="breadcrumb"><span>Workspace</span><ChevronRight size={14} /><strong data-testid="active-workspace-label">Research desk</strong></div><div className="topbar-actions"><span className="model-label" data-testid="model-label"><span className="model-pulse" /> Gemini 3.1 Pro · MiniLM embeddings · FAISS</span></div></header>
      <section className="workspace-header"><div><p className="eyebrow">RESEARCH DESK / 01</p><h2 data-testid="page-heading">Your ideas, <em>connected.</em></h2><p className="page-subcopy" data-testid="page-subcopy">A focused space for thinking with your sources.</p></div><div className="header-stat"><span className="stat-number" data-testid="selected-source-stat">{selected.length}</span><span>active<br />sources</span></div></section>
      <nav className="tab-bar" data-testid="workspace-tabs">{navItems.map(({ id, label, icon: Icon }) => <button key={id} className={`tab ${activeTab === id ? "active" : ""}`} onClick={() => setActiveTab(id)} data-testid={`tab-${id}`}><Icon size={16} />{label}{id === "history" && history.length > 0 && <span className="tab-count">{history.length}</span>}</button>)}</nav>
      <div className="workspace-body">
        {activeTab === "chat" && <ChatView messages={messages} question={question} setQuestion={setQuestion} onSubmit={askQuestion} selectedDocs={selectedDocs} isThinking={isThinking} quickPrompt={quickPrompt} />}
        {activeTab === "search" && <SearchView query={searchQuery} setQuery={setSearchQuery} onSubmit={runSearch} state={searchState} hasSources={selected.length > 0} />}
        {activeTab === "summary" && <SummaryView selectedDocs={selectedDocs} summarizing={summarizing} onSummarize={summarize} />}
        {activeTab === "insights" && <InsightsView analysis={analysis} onRun={runAnalysis} hasSources={selected.length > 0} />}
        {activeTab === "history" && <HistoryView history={history} onAsk={quickPrompt} />}
      </div>
      {notice && <div className="notice" role="alert" data-testid="workspace-notice"><span>{notice}</span><button onClick={() => setNotice("")} aria-label="Dismiss notice" data-testid="dismiss-notice"><X size={15} /></button></div>}
    </main>
  </div>;
}

function Citations({ sources, prefix }) {
  const [open, setOpen] = useState(null);
  if (!sources?.length) return null;
  const active = sources.find((source) => source.n === open);
  return <div className="citations" data-testid={`${prefix}-citations`}>
    <span className="citations-label"><span className="citation-dot" /> Sources</span>
    <div className="citation-chips">{sources.map((source) => <button key={source.n} className={`citation-chip ${open === source.n ? "open" : ""}`} onClick={() => setOpen(open === source.n ? null : source.n)} data-testid={`${prefix}-citation-${source.n}`}><strong>[{source.n}]</strong> {source.document} · {source.location}</button>)}</div>
    {active && <blockquote className="citation-passage" data-testid={`${prefix}-citation-passage`}>{active.text}</blockquote>}
  </div>;
}

function ChatView({ messages, question, setQuestion, onSubmit, selectedDocs, isThinking, quickPrompt }) {
  return <div className="chat-layout"><div className="chat-column">
    <div className="view-intro"><div><p className="eyebrow">ASK ACROSS SOURCES</p><h3 data-testid="chat-heading">What are you trying to uncover?</h3></div><span className="selected-pill" data-testid="chat-source-pill"><FileText size={14} /> {selectedDocs.length} sources in context</span></div>
    <div className="messages" data-testid="chat-messages">{messages.length === 0
      ? <div className="welcome-state" data-testid="chat-empty-state"><div className="atlas-symbol"><Sparkles size={25} /></div><h4>Start with a question.</h4><p>Atlas retrieves the most relevant passages from your selected sources and shows which ones each answer is built on.</p><div className="suggestions"><button onClick={() => quickPrompt("What are the main ideas across these sources?")} data-testid="suggestion-main-ideas">Main ideas across sources <ChevronRight size={15} /></button><button onClick={() => quickPrompt("What should I pay attention to?")} data-testid="suggestion-attention">What should I pay attention to? <ChevronRight size={15} /></button></div></div>
      : messages.map((message, index) => <div className={`message ${message.role}`} key={`${message.role}-${index}`} data-testid={`chat-message-${index}`}><div className="message-avatar">{message.role === "user" ? "R" : <Sparkles size={14} />}</div><div className="message-body"><span className="message-label">{message.role === "user" ? "You" : "Atlas"}</span><p>{message.content}{message.streaming && <span className="typing-caret" />}</p>{message.role === "assistant" && !message.streaming && !message.failed && (message.sources?.length ? <Citations sources={message.sources} prefix={`chat-${index}`} /> : <p className="no-sources" data-testid={`chat-${index}-no-sources`}>This answer does not cite any passage from the selected sources.</p>)}</div></div>)}</div>
    <form className="question-form" onSubmit={onSubmit} data-testid="chat-form"><textarea value={question} onChange={(event) => setQuestion(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) onSubmit(event); }} placeholder={selectedDocs.length ? "Ask anything about your sources..." : "Add a source to start asking questions"} disabled={!selectedDocs.length || isThinking} rows={1} data-testid="chat-question-input" /><button type="submit" disabled={!question.trim() || !selectedDocs.length || isThinking} aria-label="Send question" data-testid="send-question-button">{isThinking ? <Loader2 size={18} className="spin" /> : <Send size={18} />}</button><div className="form-hint">Answers are built from passages retrieved from your selected sources</div></form>
  </div><aside className="chat-aside"><div className="aside-header"><span className="eyebrow">IN THIS CHAT</span></div>{selectedDocs.length ? selectedDocs.map((doc) => <div className="context-doc" key={doc.id} data-testid={`chat-context-${doc.id}`}><div className="context-icon"><FileText size={16} /></div><div><strong>{doc.name}</strong><span>{doc.type} · {passages(doc.chunks)}</span></div></div>) : <p className="aside-empty">Select sources from the library to give Atlas context.</p>}<div className="aside-rule" /><p className="aside-note"><Sparkles size={14} /> Open any source chip under an answer to read the exact passage it came from.</p></aside></div>;
}

function SearchView({ query, setQuery, onSubmit, state, hasSources }) {
  const [open, setOpen] = useState(null);
  return <div className="single-view">
    <div className="view-intro"><div><p className="eyebrow">CONCEPTUAL RETRIEVAL</p><h3 data-testid="search-heading">Find the thread.</h3><p className="view-copy">Passages are ranked by meaning (BERT embeddings) blended with keyword weight (TF-IDF).</p></div></div>
    <form className="search-form" onSubmit={(event) => { setOpen(null); onSubmit(event); }} data-testid="semantic-search-form"><Search size={19} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Try: What risks are mentioned?" data-testid="semantic-search-input" /><button type="submit" disabled={!hasSources || state.loading} data-testid="semantic-search-button">{state.loading ? <Loader2 size={14} className="spin" /> : null} Search <ChevronRight size={16} /></button></form>
    <div className="result-stack" data-testid="search-results">{state.results.length === 0
      ? <div className="empty-panel" data-testid="search-empty-state"><Search size={22} /><p>{!hasSources ? "Select at least one source to search." : state.searched ? "No passages matched in the selected sources." : "Search across your selected sources to see connected passages."}</p></div>
      : state.results.map((result, index) => <article className="result-card" key={`${result.document_id}-${result.n}`} data-testid={`search-result-${index}`}><div className="result-top"><span className="result-rank">0{index + 1}</span><span className="result-source"><FileText size={14} /> {result.document}</span><span className="result-location">{result.location}</span><span className="result-score" data-testid={`search-score-${index}`}>{Math.round(result.semantic_score * 100)}% meaning · {Math.round(result.keyword_score * 100)}% keywords</span></div><p className={open === index ? "" : "clamped"}>{result.text}</p><button onClick={() => setOpen(open === index ? null : index)} data-testid={`open-search-result-${index}`}>{open === index ? "Collapse passage" : "Open passage"} {open === index ? <ChevronDown size={14} /> : <ChevronRight size={14} />}</button></article>)}</div>
  </div>;
}

function SummaryView({ selectedDocs, summarizing, onSummarize }) {
  return <div className="single-view"><div className="view-intro"><div><p className="eyebrow">SOURCE OVERVIEW</p><h3 data-testid="summary-heading">A shorter way in.</h3><p className="view-copy">Generate a concise summary of each selected source. Summaries are saved with the source.</p></div></div>
    <div className="summary-grid">{selectedDocs.length ? selectedDocs.map((doc) => { const busy = summarizing.includes(doc.id); return <article className="summary-card" key={doc.id} data-testid={`summary-card-${doc.id}`}><div className="summary-card-top"><div className="file-type large">{doc.type}</div><span>{doc.characters.toLocaleString()} chars</span></div><h4>{doc.name}</h4>{busy ? <div className="summary-loading" data-testid={`summary-loading-${doc.id}`}><div className="loading-bar" /><div className="loading-bar short" /></div> : doc.summary ? <p className="summary-text" data-testid={`summary-text-${doc.id}`}>{doc.summary}</p> : <p>No summary yet.</p>}<button onClick={() => onSummarize(doc.id, Boolean(doc.summary))} disabled={busy} data-testid={`summarize-source-${doc.id}`}>{doc.summary ? <>Regenerate <RefreshCw size={13} /></> : <>{busy ? "Summarizing..." : "Summarize source"} <Sparkles size={14} /></>}</button></article>; }) : <div className="empty-panel"><BookOpen size={22} /><p>Select a source to see summary options.</p></div>}</div></div>;
}

function InsightsView({ analysis, onRun, hasSources }) {
  return <div className="single-view"><div className="view-intro"><div><p className="eyebrow">DOCUMENT INTELLIGENCE</p><h3 data-testid="insights-heading">Read between the lines.</h3><p className="view-copy">Sentiment, intent, and themes across your active sources.</p></div><button className="dark-action" onClick={onRun} disabled={analysis?.loading || !hasSources} data-testid="run-insights-button">{analysis?.loading ? <Loader2 size={16} className="spin" /> : <Sparkles size={16} />} {analysis?.loading ? "Reading sources" : "Run analysis"}</button></div>
    {analysis?.loading ? <div className="analysis-loading" data-testid="insights-loading"><div className="loading-bar" /><div className="loading-bar short" /><p>Atlas is looking for patterns across the selected sources. This can take up to a minute.</p></div>
      : analysis?.error ? <div className="empty-panel tall error-panel" data-testid="insights-error"><Activity size={22} /><p>{analysis.error}</p><button className="dark-action" onClick={onRun} data-testid="retry-insights-button"><RefreshCw size={14} /> Try again</button></div>
      : analysis ? <div className="insight-grid"><div className="insight-card wide"><span className="eyebrow">WORKSPACE SUMMARY</span><p className="big-insight" data-testid="workspace-summary">{analysis.summary}</p><Citations sources={analysis.citations} prefix="insights" /></div><div className="insight-card"><span className="eyebrow">SENTIMENT</span><div className="meter"><div className="meter-ring" style={{ "--score": `${analysis.sentiment_score ?? 50}%` }}><strong data-testid="sentiment-score">{analysis.sentiment_score ?? 50}</strong></div><div><h4 data-testid="sentiment-label">{analysis.sentiment || "Neutral"}</h4><p>Overall tone, 0–100</p></div></div></div><div className="insight-card"><span className="eyebrow">LIKELY INTENT</span><p className="intent-text" data-testid="intent-text">{analysis.intent}</p></div><div className="insight-card"><span className="eyebrow">RECURRING THEMES</span><div className="theme-list">{(analysis.themes || []).map((theme, index) => <span key={theme} data-testid={`theme-${index}`}>{theme}</span>)}</div></div><div className="insight-card"><span className="eyebrow">KEY TERMS · TF-IDF</span><div className="theme-list">{(analysis.key_terms || []).map((term, index) => <span key={term} className="term" data-testid={`key-term-${index}`}>{term}</span>)}</div></div></div>
      : <div className="empty-panel tall" data-testid="insights-empty-state"><Activity size={22} /><p>{hasSources ? "Run an analysis to surface tone, intent, themes, and a concise workspace read." : "Select at least one source to run an analysis."}</p></div>}</div>;
}

function HistoryView({ history, onAsk }) {
  const [open, setOpen] = useState(null);
  return <div className="single-view"><div className="view-intro"><div><p className="eyebrow">YOUR TRAIL</p><h3 data-testid="history-heading">Questions worth keeping.</h3><p className="view-copy">Open any past question to reread the answer and its sources.</p></div></div>
    <div className="history-list" data-testid="history-list">{history.length === 0 ? <div className="empty-panel"><History size={22} /><p>Your conversations will appear here after your first question.</p></div> : history.map((item, index) => <article className="history-entry" key={item.id || index} data-testid={`history-item-${index}`}><button className="history-item" onClick={() => setOpen(open === index ? null : index)} data-testid={`history-toggle-${index}`}><span className="history-index">{String(index + 1).padStart(2, "0")}</span><div><p className="history-question">{item.question}</p><span>{new Date(item.created_at).toLocaleString()} · {item.citations?.length || 0} cited passages</span></div>{open === index ? <ChevronDown size={17} /> : <ChevronRight size={17} />}</button>{open === index && <div className="history-answer" data-testid={`history-answer-${index}`}><p>{item.answer}</p><Citations sources={item.citations} prefix={`history-${index}`} /><button className="ask-again" onClick={() => onAsk(item.question)} data-testid={`retry-question-${index}`}>Ask again <ChevronRight size={14} /></button></div>}</article>)}</div></div>;
}

export default App;
