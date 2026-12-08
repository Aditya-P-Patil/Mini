"use client";

import ReactMarkdown from "react-markdown";
import Link from "next/link";
import {
  Clock3,
  FileText,
  Loader2,
  MessageSquare,
  Search,
  Trash2,
} from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../../lib/api";
import FinancialAnalysisCard from "../../components/financial/FinancialAnalysisCard";

function formatDate(value) {
  if (!value) return "—";
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

export default function History() {
  const [items, setItems] = useState([]);
  const [details, setDetails] = useState({});
  const [expandedId, setExpandedId] = useState(null);
  const [loadingDetailId, setLoadingDetailId] = useState(null);
  const [deletingId, setDeletingId] = useState(null);
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    api.conversations()
      .then((conversations) => {
        if (active) setItems(conversations);
      })
      .catch((requestError) => {
        if (active) setError(requestError.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function toggleDetails(item) {
    if (expandedId === item.id) {
      setExpandedId(null);
      return;
    }

    setExpandedId(item.id);
    setError("");
    if (details[item.id]) return;

    setLoadingDetailId(item.id);
    try {
      const conversation = await api.conversation(item.id);
      setDetails((current) => ({ ...current, [item.id]: conversation }));
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoadingDetailId(null);
    }
  }

  async function removeConversation(item) {
    if (!window.confirm(`Delete "${item.title}"? This cannot be undone.`)) return;
    setDeletingId(item.id);
    setError("");
    try {
      await api.deleteConversation(item.id);
      setItems((current) => current.filter((conversation) => conversation.id !== item.id));
      setDetails((current) => {
        const next = { ...current };
        delete next[item.id];
        return next;
      });
      if (expandedId === item.id) setExpandedId(null);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setDeletingId(null);
    }
  }

  const filtered = items.filter((item) =>
    `${item.title} ${item.question}`.toLowerCase().includes(query.trim().toLowerCase())
  );

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <div className="stat-label">Saved research</div>
          <h1>Conversation <span className="accent-text">history</span></h1>
          <p className="subtitle">Search past questions, reopen a conversation, or review its cited evidence.</p>
        </div>
        <Link href="/research" className="button primary"><MessageSquare size={16} /> New research</Link>
      </div>

      <div className="history-toolbar">
        <Search size={17} aria-hidden="true" />
        <input
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Search saved questions…"
          aria-label="Search conversations"
        />
        <span className="stat-note">{filtered.length} {filtered.length === 1 ? "conversation" : "conversations"}</span>
      </div>

      {error && <div className="error" role="alert">{error}</div>}
      {loading ? (
        <div className="card loading" role="status"><Loader2 className="spin" size={17} /> Loading saved research…</div>
      ) : filtered.length ? (
        <div className="history-list">
          {filtered.map((item) => {
            const expanded = expandedId === item.id;
            const detail = details[item.id];
            return (
              <article className="card history-card" key={item.id}>
                <div className="history-card-header">
                  <div className="history-card-title">
                    <span className="list-icon"><MessageSquare size={16} /></span>
                    <div>
                      <h2>{item.title || item.question}</h2>
                      <time dateTime={item.created_at || undefined}>{formatDate(item.created_at)}</time>
                    </div>
                  </div>
                  <span className={`badge ${item.generation_status === "generated" ? "badge-success" : "badge-warning"}`}>
                    {item.generation_status === "generated" ? "Generated" : "Needs review"}
                  </span>
                </div>
                <p className="history-question">{item.question}</p>
                <div className="history-card-actions">
                  <Link className="button secondary" href={`/research?conversation=${item.id}`}>
                    Open chat
                  </Link>
                  <button
                    className="button secondary"
                    type="button"
                    onClick={() => toggleDetails(item)}
                    aria-expanded={expanded}
                    aria-controls={`history-answer-${item.id}`}
                  >
                    {loadingDetailId === item.id ? <Loader2 className="spin" size={14} /> : null}
                    {expanded ? "Hide answer" : "View answer"}
                  </button>
                  <button
                    className="button danger-quiet"
                    type="button"
                    onClick={() => removeConversation(item)}
                    disabled={deletingId === item.id}
                    aria-label={`Delete ${item.title || item.question}`}
                  >
                    {deletingId === item.id ? <Loader2 className="spin" size={15} /> : <Trash2 size={15} />}
                    <span className="delete-label">Delete</span>
                  </button>
                </div>
                {expanded && (
                  <div className="history-answer" id={`history-answer-${item.id}`}>
                    {loadingDetailId === item.id && !detail ? (
                      <div className="loading" role="status">Loading answer and citations…</div>
                    ) : detail ? (
                      <>
                        <div className="message-label">Answer</div>
                        <div className="markdown"><ReactMarkdown>{detail.answer}</ReactMarkdown></div>
                        {detail.generation_status !== "generated" && (
                          <p className="inline-help" role="status">
                            This saved answer did not complete normal model generation.
                          </p>
                        )}
                        {detail.sources?.length > 0 && (
                          <div className="history-sources">
                            <strong>Sources · {detail.sources.length}</strong>
                            {detail.sources.map((source) => (
                              <Link
                                className="source-link"
                                href={`/documents/${source.document_id}?page=${source.page_number}`}
                                key={source.source_id}
                              >
                                <FileText size={14} />
                                <span>{source.source_id} · {source.filename}</span>
                                <small>Page {source.page_number}</small>
                              </Link>
                            ))}
                          </div>
                        )}
                        <FinancialAnalysisCard
                          analysis={detail.financial_analysis}
                          conversationId={detail.id}
                        />
                      </>
                    ) : null}
                  </div>
                )}
              </article>
            );
          })}
        </div>
      ) : (
        <div className="empty">
          <Clock3 size={28} />
          <strong>{items.length ? "No matching conversations" : "No saved research yet"}</strong>
          <p>{items.length ? "Try a different search term." : "Ask your first question to create a saved conversation."}</p>
          <Link href="/research" className="button secondary">Open research chat</Link>
        </div>
      )}
    </div>
  );
}
