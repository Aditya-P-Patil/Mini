"use client";

import Link from "next/link";
import {
  ArrowUpRight,
  FileText,
  MessageSquare,
  RefreshCw,
  ShieldCheck,
  UploadCloud,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api";

function formatDate(value) {
  if (!value) return "Saved research";
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

export default function Dashboard() {
  const [documents, setDocuments] = useState([]);
  const [conversations, setConversations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadWorkspace = useCallback(async () => {
    setLoading(true);
    setError("");
    const [documentResult, conversationResult] = await Promise.allSettled([
      api.documents(),
      api.conversations(),
    ]);

    if (documentResult.status === "fulfilled") {
      setDocuments(documentResult.value);
    }
    if (conversationResult.status === "fulfilled") {
      setConversations(conversationResult.value);
    }

    const failures = [documentResult, conversationResult]
      .filter((result) => result.status === "rejected")
      .map((result) => result.reason.message);
    setError(failures.join(" "));
    setLoading(false);
  }, []);

  useEffect(() => {
    loadWorkspace();
  }, [loadWorkspace]);

  const pages = documents.reduce((sum, document) => sum + (document.page_count || 0), 0);
  const searchableChunks = documents.reduce((sum, document) => sum + (document.embedded_chunk_count || 0), 0);
  const pendingChunks = documents.reduce(
    (sum, document) => sum + Math.max((document.chunk_count || 0) - (document.embedded_chunk_count || 0), 0),
    0,
  );

  return (
    <div className="page dashboard-page">
      <section className="dashboard-hero">
        <div className="dashboard-hero-content">
          <div className="eyebrow-label"><span className="pulse-dot" /> Evidence-backed research</div>
          <h1>Your research, <span className="accent-text">in focus.</span></h1>
          <p className="subtitle">Search your reports, compare financial periods, and revisit every cited answer.</p>
          <div className="dashboard-hero-actions">
            <Link href="/research" className="button primary">
              <MessageSquare size={16} /> Start research
            </Link>
            <Link href="/documents" className="button secondary">
              <UploadCloud size={16} /> Add a report
            </Link>
          </div>
        </div>
        <div className="dashboard-hero-mark" aria-hidden="true">F</div>
      </section>

      {error && (
        <div className="error" role="alert">
          <span>{error}</span>
          <button className="button secondary" type="button" onClick={loadWorkspace}>
            <RefreshCw size={14} /> Retry
          </button>
        </div>
      )}

      <section className="grid stats-grid" aria-label="Workspace summary">
        <div className="card stat-card">
          <span className="stat-label">Documents</span>
          <strong className="stat-value">{loading ? "—" : documents.length}</strong>
          <span className="stat-note">Reports in your library</span>
        </div>
        <div className="card stat-card">
          <span className="stat-label">Pages indexed</span>
          <strong className="stat-value">{loading ? "—" : pages.toLocaleString()}</strong>
          <span className="stat-note">Extracted from reports</span>
        </div>
        <div className="card stat-card">
          <span className="stat-label">Searchable passages</span>
          <strong className="stat-value">{loading ? "—" : searchableChunks.toLocaleString()}</strong>
          <span className="stat-note">
            {loading ? "Checking indexing status" : pendingChunks ? `${pendingChunks.toLocaleString()} need processing` : "All report passages available"}
          </span>
        </div>
        <div className="card stat-card">
          <span className="stat-label">Saved research</span>
          <strong className="stat-value">{loading ? "—" : conversations.length}</strong>
          <span className="stat-note">Questions and cited answers</span>
        </div>
      </section>

      <div className="grid two-col dashboard-sections">
        <section className="card">
          <div className="section-head">
            <div>
              <div className="stat-label">Your library</div>
              <h2>Recent documents</h2>
            </div>
            <Link className="link" href="/documents">View library <ArrowUpRight size={14} /></Link>
          </div>
          {loading ? (
            <div className="loading" role="status">Loading your documents…</div>
          ) : documents.length ? (
            <div className="document-list">
              {documents.slice(0, 5).map((document) => (
                <Link className="document-list-item" href={`/documents/${document.id}`} key={document.id}>
                  <span className="list-icon"><FileText size={17} /></span>
                  <span className="list-copy">
                    <strong>{document.filename}</strong>
                    <small>{document.page_count} pages · {document.chunk_count} chunks</small>
                  </span>
                  <span className={`badge ${document.ready ? "badge-success" : "badge-warning"}`}>
                    {document.ready ? "Ready" : "Needs processing"}
                  </span>
                </Link>
              ))}
            </div>
          ) : (
            <div className="empty compact">
              <FileText size={24} />
              <strong>Your library is empty</strong>
              <p>Upload a report to start asking questions with citations.</p>
              <Link href="/documents" className="button secondary">Upload a report</Link>
            </div>
          )}
        </section>

        <section className="card readiness-card">
          <div className="section-head">
            <div>
              <div className="stat-label">How it works</div>
              <h2>From report to answer</h2>
            </div>
            <ShieldCheck size={19} aria-hidden="true" />
          </div>
          <p className="subtitle">Every answer is paired with the evidence used to produce it.</p>
          <ol className="workflow-list">
            <li><span>1</span><div><strong>Add a report</strong><small>Upload a text-based PDF</small></div></li>
            <li><span>2</span><div><strong>Prepare the evidence</strong><small>Pages are split into searchable passages</small></div></li>
            <li><span>3</span><div><strong>Ask and verify</strong><small>Open the cited page alongside the answer</small></div></li>
          </ol>
        </section>
      </div>

      <section className="card activity-card">
        <div className="section-head">
          <div>
            <div className="stat-label">Your work</div>
            <h2>Recent research</h2>
          </div>
          <Link href="/history" className="link">View all <ArrowUpRight size={14} /></Link>
        </div>
        {loading ? (
          <div className="loading" role="status">Loading saved research…</div>
        ) : conversations.length ? (
          <div className="activity-list">
            {conversations.slice(0, 5).map((item) => (
              <Link className="activity-row" href={`/research?conversation=${item.id}`} key={item.id}>
                <span className="list-icon"><MessageSquare size={16} /></span>
                <span className="list-copy">
                  <strong>{item.title || item.question}</strong>
                  <small>{formatDate(item.created_at)}</small>
                </span>
                <ArrowUpRight size={15} aria-hidden="true" />
              </Link>
            ))}
          </div>
        ) : (
          <div className="empty compact">
            <MessageSquare size={23} />
            <strong>No saved research yet</strong>
            <p>Your questions and sourced answers will appear here.</p>
            <Link href="/research" className="button secondary">Ask your first question</Link>
          </div>
        )}
      </section>
    </div>
  );
}
