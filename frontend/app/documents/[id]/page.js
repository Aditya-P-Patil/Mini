"use client";

import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { ArrowLeft, ChevronLeft, ChevronRight, FileText, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../../../lib/api";

function parsePage(value) {
  const parsed = Number.parseInt(value || "1", 10);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : 1;
}

export default function DocumentViewer() {
  const { id } = useParams();
  const router = useRouter();
  const searchParams = useSearchParams();
  const pageParam = searchParams.get("page");
  const [pageNumber, setPageNumber] = useState(() => parsePage(pageParam));
  const [page, setPage] = useState(null);
  const [chunks, setChunks] = useState([]);
  const [pageLoading, setPageLoading] = useState(true);
  const [chunksLoading, setChunksLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setPageNumber(parsePage(pageParam));
  }, [id, pageParam]);

  useEffect(() => {
    let active = true;
    setError("");
    setPage(null);
    setChunks([]);
    setPageLoading(true);
    setChunksLoading(true);

    api.page(id, pageNumber)
      .then((result) => {
        if (active) setPage(result);
      })
      .catch((requestError) => {
        if (active) setError(requestError.message);
      })
      .finally(() => {
        if (active) setPageLoading(false);
      });

    api.chunks(id, { pageNumber })
      .then((result) => {
        if (active) setChunks(result);
      })
      .catch((requestError) => {
        if (active) setError((current) => current || requestError.message);
      })
      .finally(() => {
        if (active) setChunksLoading(false);
      });

    return () => {
      active = false;
    };
  }, [id, pageNumber]);

  function navigateToPage(nextPage) {
    if (nextPage < 1 || nextPage > pageCount || nextPage === pageNumber) return;
    setPageNumber(nextPage);
    router.replace(`/documents/${id}?page=${nextPage}`, { scroll: false });
  }

  function submitPage(event) {
    event.preventDefault();
    const formData = new FormData(event.currentTarget);
    const requestedPage = Number.parseInt(String(formData.get("page") || ""), 10);
    if (Number.isFinite(requestedPage)) navigateToPage(requestedPage);
  }

  const pageCount = page?.page_count || 1;

  return (
    <div className="page">
      <div className="page-heading viewer-heading">
        <div>
          <Link href="/documents" className="link"><ArrowLeft size={14} /> Document library</Link>
          <h1 className="viewer-title">{page?.filename || "Document viewer"}</h1>
          <p className="subtitle">Browse extracted pages and inspect passages used in research answers.</p>
        </div>
      </div>

      {error && <div className="error" role="alert">{error}</div>}

      <div className="viewer-layout">
        <section className="card viewer-main">
          <div className="section-head viewer-controls">
            <div>
              <div className="stat-label">Extracted page</div>
              <h2>{pageLoading ? "Loading page…" : `Page ${pageNumber} of ${pageCount}`}</h2>
            </div>
            <div className="page-navigation">
              <button
                className="button secondary"
                type="button"
                disabled={pageLoading || pageNumber <= 1}
                onClick={() => navigateToPage(pageNumber - 1)}
                aria-label="Previous page"
              >
                <ChevronLeft size={16} /><span>Previous</span>
              </button>
              <form className="page-jump" onSubmit={submitPage}>
                <label className="sr-only" htmlFor="page-number">Go to page</label>
                <input
                  id="page-number"
                  name="page"
                  type="number"
                  min="1"
                  max={pageCount}
                  defaultValue={pageNumber}
                  key={pageNumber}
                  aria-label="Go to page"
                />
                <span>of {pageCount}</span>
              </form>
              <button
                className="button secondary"
                type="button"
                disabled={pageLoading || pageNumber >= pageCount}
                onClick={() => navigateToPage(pageNumber + 1)}
                aria-label="Next page"
              >
                <span>Next</span><ChevronRight size={16} />
              </button>
            </div>
          </div>
          <article className="document-page-text" aria-live="polite">
            {pageLoading ? (
              <div className="loading"><Loader2 className="spin" size={17} /> Loading extracted text…</div>
            ) : page?.text ? (
              page.text
            ) : (
              <div className="empty compact">
                <FileText size={23} />
                <strong>No extracted text on this page</strong>
                <p>This page may contain images or scanned content.</p>
              </div>
            )}
          </article>
        </section>

        <aside className="card viewer-sources">
          <div className="section-head">
            <div>
              <div className="stat-label">Retrieved passages</div>
              <h2>Page {pageNumber} evidence</h2>
            </div>
            <FileText size={17} aria-hidden="true" />
          </div>
          {chunksLoading ? (
            <div className="loading" role="status"><Loader2 className="spin" size={16} /> Loading passages…</div>
          ) : chunks.length ? (
            chunks.map((chunk) => (
              <details className="source" key={chunk.chunk_id}>
                <summary>
                  Passage {chunk.chunk_index + 1}
                  <span className={`badge ${chunk.embedded ? "badge-success" : "badge-warning"}`}>
                    {chunk.embedded ? "Searchable" : "Not embedded"}
                  </span>
                </summary>
                <div className="source-text">{chunk.text}</div>
              </details>
            ))
          ) : (
            <div className="empty compact">
              <FileText size={22} />
              <strong>No passages on this page</strong>
              <p>There is no indexed text to cite from this page.</p>
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
