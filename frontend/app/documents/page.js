"use client";

import { CheckCircle2, ChevronRight, FileText, Loader2, Search, UploadCloud, XCircle } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import EmptyState from "../../components/ui/EmptyState";
import StatusBadge from "../../components/ui/StatusBadge";
import { api } from "../../lib/api";

const stages = ["Uploaded", "Text extracted", "Chunks created", "Embeddings stored", "Ready for research"];
const MAX_FILE_SIZE = 25 * 1024 * 1024;

function ProcessingStages({ document, busy, onResume }) {
  const completed = [
    true,
    document.page_count > 0,
    document.chunk_count > 0,
    document.embedded_chunk_count === document.chunk_count && document.chunk_count > 0,
    document.ready === true,
  ];

  return (
    <section className="card processing-card">
      <div className="section-head">
        <div>
          <div className="stat-label">Processing status</div>
          <h2>{document.filename}</h2>
        </div>
        <StatusBadge tone={document.ready ? "success" : "warning"}>
          {document.ready ? "Ready for research" : "Needs processing"}
        </StatusBadge>
      </div>
      <div className="stage-list">
        {stages.map((stage, index) => (
          <div className={`stage ${completed[index] ? "complete" : ""}`} key={stage}>
            <span className="stage-icon">{completed[index] ? <CheckCircle2 size={16} /> : index + 1}</span>
            <span>{stage}</span>
            {index < stages.length - 1 && <ChevronRight className="stage-arrow" size={15} />}
          </div>
        ))}
      </div>
      {!document.ready && (
        <div className="processing-footer">
          <p className="inline-help">
            {document.chunk_count
              ? `${document.embedded_chunk_count} of ${document.chunk_count} passages have embeddings. Resume to process the remaining passages.`
              : "The PDF has not been split into searchable passages yet."}
          </p>
          <button className="button secondary" type="button" onClick={() => onResume(document)} disabled={busy}>
            {busy ? <Loader2 className="spin" size={15} /> : <UploadCloud size={15} />}
            {document.chunk_count ? "Resume processing" : "Prepare document"}
          </button>
        </div>
      )}
    </section>
  );
}

export default function Documents() {
  const inputRef = useRef(null);
  const [documents, setDocuments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [selectedId, setSelectedId] = useState(null);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("all");

  const loadDocuments = useCallback(async () => {
    setError("");
    setLoading(true);
    try {
      const result = await api.documents();
      setDocuments(result);
      return result;
    } catch (requestError) {
      setError(requestError.message);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDocuments();
  }, [loadDocuments]);

  const selected = documents.find((document) => document.id === selectedId) || null;
  const filteredDocuments = documents.filter((document) => {
    const matchesQuery = document.filename.toLowerCase().includes(query.trim().toLowerCase());
    const matchesStatus = filter === "all" || (filter === "ready" ? document.ready : !document.ready);
    return matchesQuery && matchesStatus;
  });

  async function resumeProcessing(document) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      if (!document.chunk_count) {
        await api.chunk(document.id);
      }
      const result = await api.embed(document.id);
      const refreshed = await api.documents();
      setDocuments(refreshed);
      const updated = refreshed.find((item) => item.id === document.id);
      if (updated) {
        setSelectedId(updated.id);
        setMessage(updated.ready
          ? `${updated.filename} is ready for research.`
          : `Processed ${result.processed || 0} passages. Some document processing remains.`);
      }
    } catch (requestError) {
      setError(`${requestError.message} Your uploaded report is still saved; you can safely retry processing.`);
    } finally {
      setBusy(false);
    }
  }

  async function upload(file) {
    setError("");
    setMessage("");
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setError("Choose a PDF file.");
      return;
    }
    if (file.size > MAX_FILE_SIZE) {
      setError("PDF must be 25 MB or smaller.");
      return;
    }

    setBusy(true);
    try {
      const uploaded = await api.upload(file);
      setMessage(`${uploaded.filename} uploaded. Extracted ${uploaded.page_count} pages.`);
      await api.chunk(uploaded.document_id);
      setMessage("Text extracted. Preparing searchable passages…");
      await api.embed(uploaded.document_id);
      const refreshed = await api.documents();
      setDocuments(refreshed);
      const document = refreshed.find((item) => item.id === uploaded.document_id);
      if (document) {
        setSelectedId(document.id);
        setMessage(document.ready
          ? `${document.filename} is ready for research.`
          : `${document.filename} was saved, but some passages still need processing.`);
      }
    } catch (requestError) {
      setError(`${requestError.message} The uploaded report remains in your library if the upload completed.`);
    } finally {
      setBusy(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <div className="stat-label">Knowledge base</div>
          <h1>Documents</h1>
          <p className="subtitle">Build a searchable evidence library from your financial reports.</p>
        </div>
        <button className="button primary" type="button" onClick={() => inputRef.current?.click()} disabled={busy}>
          <UploadCloud size={16} /> Add report
        </button>
      </div>

      <div
        className={`upload-zone ${dragging ? "dragging" : ""} ${busy ? "busy" : ""}`}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget)) setDragging(false);
        }}
        onDrop={(event) => {
          event.preventDefault();
          setDragging(false);
          if (!busy) upload(event.dataTransfer.files[0]);
        }}
        aria-busy={busy}
      >
        <div className="upload-icon">
          {busy ? <Loader2 className="spin" size={22} aria-hidden="true" /> : <UploadCloud size={22} aria-hidden="true" />}
        </div>
        <strong className="upload-title">{busy ? "Preparing your report…" : "Drop a PDF here"}</strong>
        <p className="subtitle">
          or <button className="file-label" type="button" onClick={() => inputRef.current?.click()} disabled={busy}>browse from your computer</button>
        </p>
        <input
          ref={inputRef}
          className="file-input"
          type="file"
          accept="application/pdf,.pdf"
          onChange={(event) => upload(event.target.files?.[0])}
          aria-label="Choose a PDF report"
        />
        <span className="stat-note">PDF · up to 25 MB · Processing can take a few moments</span>
      </div>

      {message && <div className="success" role="status"><CheckCircle2 size={16} /> {message}</div>}
      {error && <div className="error" role="alert"><XCircle size={16} /> <span>{error}</span></div>}
      {busy && <div className="progress-track" role="progressbar" aria-label="Document processing in progress"><span /></div>}
      {selected && <ProcessingStages document={selected} busy={busy} onResume={resumeProcessing} />}

      <section className="card library-card">
        <div className="section-head">
          <div>
            <div className="stat-label">Evidence library</div>
            <h2>Reports <StatusBadge>{documents.length}</StatusBadge></h2>
          </div>
          <span className="stat-note">Open a report to browse its pages</span>
        </div>
        <div className="library-toolbar">
          <div className="library-tabs" role="group" aria-label="Filter reports">
            {[
              ["all", `All reports (${documents.length})`],
              ["ready", "Ready"],
              ["processing", "Needs processing"],
            ].map(([value, label]) => (
              <button
                key={value}
                className={`library-tab ${filter === value ? "active" : ""}`}
                type="button"
                onClick={() => setFilter(value)}
                aria-pressed={filter === value}
              >
                {label}
              </button>
            ))}
          </div>
          <label className="library-search">
            <Search size={16} aria-hidden="true" />
            <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search reports…" />
          </label>
        </div>

        {loading ? (
          <div className="loading" role="status"><Loader2 className="spin" size={17} /> Loading your reports…</div>
        ) : error && !documents.length ? (
          <EmptyState
            icon={FileText}
            title="Could not load reports"
            description={error}
            action={<button className="button secondary" type="button" onClick={loadDocuments}><Search size={14} /> Try again</button>}
          />
        ) : filteredDocuments.length ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Report</th><th>Pages</th><th>Passages</th><th>Embedded</th><th>Added</th><th>Status</th><th><span className="sr-only">Actions</span></th></tr>
              </thead>
              <tbody>
                {filteredDocuments.map((document) => (
                  <tr key={document.id} className={selectedId === document.id ? "selected-row" : ""}>
                    <td>
                      <Link className="document-table-link" href={`/documents/${document.id}`}>
                        <FileText size={16} aria-hidden="true" />
                        <strong>{document.filename}</strong>
                      </Link>
                    </td>
                    <td>{document.page_count}</td>
                    <td>{document.chunk_count.toLocaleString()}</td>
                    <td>{document.embedded_chunk_count.toLocaleString()} / {document.chunk_count.toLocaleString()}</td>
                    <td>{document.uploaded_at ? new Date(document.uploaded_at).toLocaleDateString() : "—"}</td>
                    <td>
                      <StatusBadge tone={document.ready ? "success" : "warning"}>
                        {document.ready ? "Ready" : "Needs processing"}
                      </StatusBadge>
                    </td>
                    <td>
                      <button
                        className="table-action"
                        type="button"
                        onClick={() => setSelectedId((id) => id === document.id ? null : document.id)}
                        aria-expanded={selectedId === document.id}
                      >
                        {selectedId === document.id ? "Close details" : "Details"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState
            icon={FileText}
            title={documents.length ? "No matching reports" : "Your library is empty"}
            description={documents.length ? "Try another search or status filter." : "Upload a text-based PDF to start building your research set."}
            action={!documents.length && <button className="button secondary" type="button" onClick={() => inputRef.current?.click()}>Upload your first report</button>}
          />
        )}
      </section>
      {selected && <DocumentDetails document={selected} onClose={() => setSelectedId(null)} />}
    </div>
  );
}

function DocumentDetails({ document, onClose }) {
  const [chunks, setChunks] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setChunks(null);
    setError("");
    api.chunks(document.id, { limit: 8 })
      .then((result) => {
        if (active) setChunks(result);
      })
      .catch((requestError) => {
        if (active) setError(requestError.message);
      });
    return () => {
      active = false;
    };
  }, [document.id]);

  return (
    <section className="card detail-card">
      <div className="section-head">
        <div>
          <div className="stat-label">Document details</div>
          <h2>{document.filename}</h2>
          <p className="subtitle">{document.page_count} pages · {document.chunk_count.toLocaleString()} passages · {document.embedded_chunk_count.toLocaleString()} embedded</p>
        </div>
        <div className="heading-actions">
          <Link className="button secondary" href={`/documents/${document.id}`}>Open viewer</Link>
          <button className="button secondary" type="button" onClick={onClose}>Close</button>
        </div>
      </div>
      {error && <div className="error" role="alert">{error}</div>}
      {chunks ? (
        <>
          <div className="stat-note">Showing the first {chunks.length} passages.</div>
          {chunks.map((chunk) => (
            <details className="source" key={chunk.chunk_id}>
              <summary>Page {chunk.page_number} · Passage {chunk.chunk_index + 1}{chunk.embedded ? " · Embedded" : " · Needs embedding"}</summary>
              <div className="source-text">{chunk.text}</div>
            </details>
          ))}
        </>
      ) : !error ? (
        <div className="loading" role="status">Loading report passages…</div>
      ) : null}
    </section>
  );
}
