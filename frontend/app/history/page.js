"use client";

import Link from "next/link";
import { Clock3, Loader2, MessageSquare, Search, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../../lib/api";

export default function History() {
  const [items, setItems] = useState([]);
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.conversations()
      .then(setItems)
      .catch((requestError) => setError(requestError.message))
      .finally(() => setLoading(false));
  }, []);

  async function removeConversation(item) {
    if (!window.confirm(`Delete "${item.title}"?`)) return;
    try {
      await api.deleteConversation(item.id);
      setItems((current) => current.filter((conversation) => conversation.id !== item.id));
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  const filtered = items.filter((item) =>
    `${item.title} ${item.question}`.toLowerCase().includes(query.toLowerCase())
  );

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <div className="stat-label">Saved research</div>
          <h1>Conversation <span className="accent-text">history</span></h1>
          <p className="subtitle">Find and reopen your saved evidence-backed questions.</p>
        </div>
        <Link href="/research" className="button primary"><MessageSquare size={15}/> New research</Link>
      </div>
      <div className="history-toolbar">
        <Search size={16}/>
        <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search saved questions…" aria-label="Search conversations"/>
        <span className="stat-note">{filtered.length} {filtered.length === 1 ? "record" : "records"}</span>
      </div>
      {error && <div className="error" role="alert">{error}</div>}
      {loading ? (
        <div className="card loading"><Loader2 size={16}/> Loading saved research…</div>
      ) : filtered.length ? (
        <div className="grid">
          {filtered.map((item) => (
            <details className="card history-card" key={item.id}>
              <summary>
                <span><strong>{item.title}</strong><small>{item.created_at ? new Date(item.created_at).toLocaleString() : "—"}</small></span>
                <span style={{ display:"flex", gap:8 }}>
                  <button type="button" className="icon-button" aria-label={`Delete ${item.title}`} onClick={(event) => { event.preventDefault(); removeConversation(item); }}><Trash2 size={14}/></button>
                  <span className="history-open">Open</span>
                </span>
              </summary>
              <div className="source" style={{marginTop:16}}>
                <div className="message-label">Question</div>
                <p style={{fontSize:13}}>{item.question}</p>
                <div className="message-label" style={{marginTop:15}}>Answer</div>
                <p className="markdown" style={{whiteSpace:"pre-wrap"}}>{item.answer}</p>
                {item.generation_status !== "generated" && (
                  <p className="inline-help" role="status">
                    Answer status: {item.generation_status}. The saved response did not come from normal model generation.
                  </p>
                )}
                {item.sources?.length > 0 && (
                  <div className="source">
                    <strong>Retrieved sources · {item.sources.length}</strong>
                    {item.sources.map((source) => (
                      <p key={source.source_id} style={{ marginTop:8 }}>
                        {source.source_id} · {source.filename} · page {source.page_number}
                        {" · "}
                        <Link className="link" href={`/documents/${source.document_id}?page=${source.page_number}`}>
                          Open cited page
                        </Link>
                      </p>
                    ))}
                  </div>
                )}
              </div>
            </details>
          ))}
        </div>
      ) : (
        <div className="empty">
          <Clock3 size={26}/>
          <strong>{items.length ? "No matching research" : "No saved research yet"}</strong>
          <p>{items.length ? "Try a different search term." : "Ask your first question to create a saved record."}</p>
          <Link href="/research" className="button secondary">Open research chat</Link>
        </div>
      )}
    </div>
  );
}
