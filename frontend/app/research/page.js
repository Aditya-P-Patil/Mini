"use client";

import ReactMarkdown from "react-markdown";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Check,
  Clock3,
  Copy,
  FileText,
  Lightbulb,
  MessageSquare,
  Plus,
  Send,
  SlidersHorizontal,
  Sparkles,
} from "lucide-react";
import { Suspense, useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import FinancialAnalysisCard from "../../components/financial/FinancialAnalysisCard";

const suggestedQuestions = [
  "What are the key proposals?",
  "Summarize the report’s main risks",
  "What changed between periods?",
];

export default function Research() {
  return (
    <Suspense fallback={<div className="page"><div className="loading" role="status">Opening research workspace…</div></div>}>
      <ResearchWorkspace />
    </Suspense>
  );
}

function ResearchWorkspace() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const conversationId = searchParams.get("conversation");
  const initialQuestion = searchParams.get("q") || "";
  const [question, setQuestion] = useState(initialQuestion);
  const [result, setResult] = useState(null);
  const [history, setHistory] = useState([]);
  const [documents, setDocuments] = useState([]);
  const [selectedDocumentIds, setSelectedDocumentIds] = useState([]);
  const [historyError, setHistoryError] = useState("");
  const [historyLoading, setHistoryLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [loadingConversation, setLoadingConversation] = useState(false);
  const [error, setError] = useState("");
  const [copyMessage, setCopyMessage] = useState("");

  useEffect(() => {
    let active = true;
    api.conversations()
      .then((items) => {
        if (active) setHistory(items);
      })
      .catch((requestError) => {
        if (active) setHistoryError(requestError.message);
      })
      .finally(() => {
        if (active) setHistoryLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    api.documents()
      .then((items) => {
        if (active) setDocuments(items);
      })
      .catch(() => {
        if (active) setDocuments([]);
      });
    return () => {
      active = false;
    };
  }, []);

  const loadConversation = useCallback(async (id) => {
    setLoadingConversation(true);
    setError("");
    try {
      const saved = await api.conversation(id);
      setResult({ ...saved, conversation_id: saved.id });
      setQuestion(saved.question);
    } catch (requestError) {
      setError(requestError.message);
      setResult(null);
    } finally {
      setLoadingConversation(false);
    }
  }, []);

  useEffect(() => {
    if (conversationId) {
      loadConversation(conversationId);
      return;
    }
    setResult(null);
    setQuestion(initialQuestion);
    setError("");
  }, [conversationId, initialQuestion, loadConversation]);

  function openConversation(item) {
    router.push(`/research?conversation=${item.id}`);
  }

  function startNewResearch() {
    setResult(null);
    setQuestion("");
    setError("");
    setCopyMessage("");
    router.replace("/research");
  }

  async function ask(event) {
    event.preventDefault();
    const trimmedQuestion = question.trim();
    if (!trimmedQuestion || busy) return;

    setBusy(true);
    setError("");
    setCopyMessage("");
    router.replace("/research");
    try {
      const next = await api.ask(
        trimmedQuestion,
        5,
        selectedDocumentIds.length ? selectedDocumentIds : undefined,
      );
      setResult(next);
      setHistory((items) => [
        {
          ...next,
          id: next.conversation_id,
          title: next.question,
        },
        ...items.filter((item) => item.id !== next.conversation_id),
      ]);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function copyAnswer() {
    try {
      await navigator.clipboard.writeText(result.answer);
      setCopyMessage("Answer copied.");
    } catch {
      setCopyMessage("Clipboard access is unavailable in this browser.");
    }
  }

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <div className="stat-label">Evidence-backed answers</div>
          <h1>Research <span className="accent-text">chat</span></h1>
          <p className="subtitle">Ask about your indexed financial reports and open the cited pages behind each answer.</p>
        </div>
        <button className="button secondary" type="button" onClick={startNewResearch}>
          <Plus size={16} /> New question
        </button>
      </div>

      <div className="research-layout">
        <aside className="card chat-history" aria-label="Recent conversations">
          <div className="section-head">
            <div>
              <div className="stat-label">Workspace</div>
              <h2>Recent chats</h2>
            </div>
            <Clock3 size={17} aria-hidden="true" />
          </div>
          {historyError && <p className="error" role="alert">{historyError}</p>}
          {historyLoading ? (
            <div className="loading" role="status">Loading recent chats…</div>
          ) : history.length ? (
            <div className="chat-history-list">
              {history.slice(0, 10).map((item) => (
                <button
                  className={`history-item ${String(result?.conversation_id) === String(item.id) ? "selected" : ""}`}
                  key={item.id}
                  type="button"
                  onClick={() => openConversation(item)}
                  aria-current={String(result?.conversation_id) === String(item.id) ? "true" : undefined}
                >
                  <strong>{item.title || item.question}</strong>
                  <span>{item.created_at ? new Date(item.created_at).toLocaleDateString() : "Saved just now"}</span>
                </button>
              ))}
              <Link className="history-all-link" href="/history">View all conversations</Link>
            </div>
          ) : (
            <div className="empty compact">
              <MessageSquare size={22} />
              <strong>No saved questions yet</strong>
              <p>Your research will appear here after your first question.</p>
            </div>
          )}
        </aside>

        <section className="chat" aria-label="Research assistant">
          <div className="research-toolbar">
            <span className="research-back">{result ? "Saved conversation" : "New research"}</span>
            <span className="badge badge-success"><span className="status-dot" /> Citations enabled</span>
          </div>
          <div className="card composer-panel">
            <form onSubmit={ask}>
              <label className="composer-label" htmlFor="research-question">What would you like to find in your reports?</label>
              <div className="composer">
                <textarea
                  id="research-question"
                  value={question}
                  onChange={(event) => setQuestion(event.target.value)}
                  onKeyDown={(event) => {
                    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
                      event.preventDefault();
                      event.currentTarget.form?.requestSubmit();
                    }
                  }}
                  rows={3}
                  maxLength={4000}
                  placeholder="Ask a question about a company, metric, filing, or reporting period…"
                  aria-describedby="research-question-help"
                />
                <div className="composer-footer">
                  <div className="composer-tools">
                    <span className="composer-chip"><FileText size={14} /> Indexed reports</span>
                    <span className="composer-chip"><SlidersHorizontal size={14} /> Top 5 sources</span>
                  </div>
                  <button className="button primary" type="submit" disabled={busy || loadingConversation || !question.trim()}>
                    {busy ? <><Sparkles className="spin" size={16} /> Researching…</> : <><Send size={15} /> Ask FolioAI</>}
                  </button>
                </div>
              </div>
              {documents.length > 0 && (
                <label className="research-scope">
                  <span>Limit evidence to selected reports (optional)</span>
                  <select
                    multiple
                    size={Math.min(documents.length, 4)}
                    value={selectedDocumentIds.map(String)}
                    onChange={(event) => setSelectedDocumentIds(
                      Array.from(event.target.selectedOptions, (option) => Number(option.value)),
                    )}
                    aria-label="Select reports to search"
                  >
                    {documents.map((document) => (
                      <option value={document.id} key={document.id}>{document.filename}</option>
                    ))}
                  </select>
                  <small>Leave all reports unselected to search your full library.</small>
                </label>
              )}
              <p className="stat-note composer-help" id="research-question-help">
                Press Ctrl+Enter to submit. Answers are generated from retrieved passages and are not financial advice.
              </p>
            </form>
          </div>

          {error && <div className="error" role="alert">{error}</div>}
          {copyMessage && <div className="success" role="status">{copyMessage}</div>}
          {busy && (
            <div className="card loading" role="status" aria-live="polite">
              <Sparkles size={16} /> Searching the reports and preparing a cited answer…
            </div>
          )}
          {loadingConversation && (
            <div className="card loading" role="status">Opening the saved conversation…</div>
          )}
          {!result && !busy && !loadingConversation && (
            <>
              <div className="empty research-empty">
                <MessageSquare size={27} />
                <strong>Your research desk is ready</strong>
                <p>Ask a question to get a concise answer with links to the source pages.</p>
              </div>
              <div className="suggestion-row">
                <span className="suggestion-label"><Lightbulb size={15} /> Try a question</span>
                {suggestedQuestions.map((suggestion) => (
                  <button className="suggestion" type="button" key={suggestion} onClick={() => setQuestion(suggestion)}>
                    {suggestion}
                  </button>
                ))}
              </div>
            </>
          )}
          {result && !loadingConversation && (
            <div className="answer-thread">
              <article className="chat-message user">
                <div className="message-label">Your question</div>
                <p>{result.question}</p>
              </article>
              <article className="chat-message answer-card">
                <div className="answer-header">
                  <div>
                    <div className="message-label">FolioAI answer</div>
                    <span className={`badge ${result.generation_status === "generated" ? "badge-success" : "badge-warning"}`}>
                      {result.generation_status === "generated" ? "Grounded response" : "Partial service"}
                    </span>
                  </div>
                  <button className="button secondary copy-button" type="button" onClick={copyAnswer}>
                    <Copy size={14} /> Copy
                  </button>
                </div>
                <div className="markdown"><ReactMarkdown>{result.answer}</ReactMarkdown></div>
                {result.generation_status && result.generation_status !== "generated" && (
                  <p className="inline-help" role="status">
                    The answer service did not complete normally. Review the retrieved passages below.
                  </p>
                )}
                {result.sources?.length > 0 && (
                  <div className="source-list">
                    <div className="source-list-heading">
                      <strong>Sources</strong><span>{result.sources.length} passages</span>
                    </div>
                    {result.sources.map((source) => (
                      <details className="source" key={source.source_id}>
                        <summary>
                          <span className="source-id">{source.source_id}</span>
                          <span>{source.filename}</span>
                          <span>Page {source.page_number}</span>
                        </summary>
                        <div className="source-text">{source.text}</div>
                        <Link className="link" href={`/documents/${source.document_id}?page=${source.page_number}`}>
                          <FileText size={14} /> Open cited page
                        </Link>
                      </details>
                    ))}
                  </div>
                )}
              </article>
              <FinancialAnalysisCard
                analysis={result.financial_analysis}
                conversationId={result.conversation_id}
              />
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
