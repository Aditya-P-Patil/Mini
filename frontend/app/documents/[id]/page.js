"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { ArrowLeft, ChevronLeft, ChevronRight, FileText } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../../../lib/api";

export default function DocumentViewer() {
  const { id } = useParams();
  const searchParams = useSearchParams();
  const initialPage = Number.parseInt(searchParams.get("page") || "1", 10);
  const [pageNumber, setPageNumber] = useState(Number.isFinite(initialPage) && initialPage > 0 ? initialPage : 1);
  const [page, setPage] = useState(null);
  const [chunks, setChunks] = useState([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api.chunks(id).then(setChunks).catch((requestError) => setError(requestError.message));
  }, [id]);

  useEffect(() => {
    setError("");
    api.page(id, pageNumber)
      .then(setPage)
      .catch((requestError) => setError(requestError.message));
  }, [id, pageNumber]);

  const pageCount = page?.page_count || 1;
  const citedChunks = chunks.filter((chunk) => chunk.page_number === pageNumber);

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <Link href="/documents" className="link"><ArrowLeft size={13} /> Document library</Link>
          <h1 style={{ marginTop: 10 }}>{page?.filename || "Document viewer"}</h1>
        </div>
      </div>

      {error && <div className="error" role="alert">{error}</div>}

      <div className="research-layout" style={{ gridTemplateColumns: "minmax(0, 1fr) 360px" }}>
        <section className="card">
          <div className="section-head">
            <div>
              <div className="stat-label">Extracted page</div>
              <h2>Page {pageNumber} of {pageCount}</h2>
            </div>
            <div style={{ display: "flex", gap: 8 }}>
              <button className="button secondary" disabled={pageNumber <= 1} onClick={() => setPageNumber((value) => value - 1)}><ChevronLeft size={14} /> Previous</button>
              <button className="button secondary" disabled={pageNumber >= pageCount} onClick={() => setPageNumber((value) => value + 1)}>Next <ChevronRight size={14} /></button>
            </div>
          </div>
          <article className="document-page-text">{page?.text || "Loading page text…"}</article>
        </section>

        <aside className="card">
          <div className="section-head"><div><div className="stat-label">Page chunks</div><h2>Retrieval units</h2></div><FileText size={16} /></div>
          {citedChunks.length ? citedChunks.map((chunk) => (
            <details className="source" key={chunk.chunk_id}>
              <summary>Chunk {chunk.chunk_index + 1}{chunk.embedded ? " · Embedded" : " · Not embedded"}</summary>
              <div className="source-text">{chunk.text}</div>
            </details>
          )) : <p className="stat-note">No chunks are assigned to this page.</p>}
        </aside>
      </div>
    </div>
  );
}
