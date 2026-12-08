"use client";

import Link from "next/link";
import {
  ArrowUpRight,
  BarChart3,
  Download,
  FileText,
  Loader2,
} from "lucide-react";
import {
  Bar,
  BarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
} from "recharts";
import { useMemo, useState } from "react";
import { api } from "../../lib/api";
import {
  formatFinancialNumber,
  reportedFinancialValue,
} from "../../lib/financial-format";

export default function FinancialAnalysisCard({
  analysis,
  conversationId,
}) {
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState("");
  const records = analysis?.records || [];
  const chartData = useMemo(() => {
    const metric = records[0]?.metric_name;
    return records
      .filter((record) => record.metric_name === metric)
      .map((record) => ({
        period: record.reporting_period,
        value: Number(record.normalized_value),
        currency: record.currency,
      }))
      .filter((record) => Number.isFinite(record.value));
  }, [records]);

  if (!analysis?.available || !analysis.dataset_id) return null;

  async function downloadCsv() {
    setDownloading(true);
    setError("");
    try {
      const { blob, filename } = await api.downloadFinancialDatasetCsv(
        analysis.dataset_id,
      );
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      link.click();
      URL.revokeObjectURL(url);
    } catch (downloadError) {
      setError(downloadError.message);
    } finally {
      setDownloading(false);
    }
  }

  const firstResult = analysis.calculated_results?.find(
    (result) => Array.isArray(result.result) && result.result.length,
  );
  const previewRows = records.slice(0, 6);

  return (
    <section className="card financial-analysis-card" aria-label="Financial analysis">
      <div className="section-head">
        <div>
          <div className="stat-label">Document-backed calculations</div>
          <h2>{analysis.title || "Financial analysis"}</h2>
        </div>
        <span className={`badge ${analysis.status === "partial" ? "badge-neutral" : "badge-success"}`}>
          <BarChart3 size={13} /> {analysis.status === "partial" ? "Partial results" : `${analysis.record_count} records`}
        </span>
      </div>
      <div className="financial-analysis-meta">
        {analysis.metrics?.map((metric) => (
          <span className="badge badge-neutral" key={metric}>
            {metric.replaceAll("_", " ")}
          </span>
        ))}
        {[...new Set(records.map((record) => record.reporting_period))].map((period) => (
          <span className="badge badge-neutral" key={period}>{period}</span>
        ))}
      </div>

      {firstResult && (
        <div className="financial-result-preview">
          <strong>{firstResult.calculation.replaceAll("_", " ")}</strong>
          {firstResult.result.slice(0, 3).map((item, index) => (
            <p key={`${item.reporting_period || item.end_period || "result"}-${index}`}>
              {item.metric_name?.replaceAll("_", " ")}{" "}
              {item.start_period && `${item.start_period} → ${item.end_period}: `}
              <b>{item.value}{item.unit === "%" ? "%" : ` ${item.unit || ""}`}</b>
              {item.source_ids?.length > 0 && ` [${item.source_ids.join(", ")}]`}
            </p>
          ))}
        </div>
      )}

      {chartData.length > 0 && (
        <div className="financial-preview-chart" role="img" aria-label="Extracted financial metric by period">
          <ResponsiveContainer width="100%" height={145}>
            <BarChart data={chartData}>
              <XAxis dataKey="period" tick={{ fontSize: 11 }} />
              <Tooltip
                formatter={(value, _name, item) => [
                  formatFinancialNumber(value, { currency: item.payload.currency }),
                  records[0]?.metric_name?.replaceAll("_", " ") || "Value",
                ]}
              />
              <Bar dataKey="value" fill="#3569dc" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}

      {previewRows.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Metric</th><th>Period</th><th>Reported</th><th>Normalized base units</th><th>Source</th></tr>
            </thead>
            <tbody>
              {previewRows.map((record) => (
                <tr key={`${record.document_id}-${record.chunk_id}-${record.metric_name}-${record.reporting_period}-${record.segment || ""}`}>
                  <td>{record.metric_name.replaceAll("_", " ")}{record.segment ? ` · ${record.segment}` : ""}</td>
                  <td>{record.reporting_period}</td>
                  <td title={record.supporting_evidence}>
                    {reportedFinancialValue(record)}{" "}
                    <small>{record.original_unit || "unit not stated"}</small>
                  </td>
                  <td>
                    {formatFinancialNumber(record.normalized_value, {
                      currency: record.currency,
                      compact: false,
                    })}
                    {!record.currency && <small> · currency not evidenced</small>}
                  </td>
                  <td>
                    <Link
                      className="link"
                      href={`/documents/${record.document_id}?page=${record.page_number}`}
                    >
                      {record.source_id} · p. {record.page_number}
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {analysis.warnings?.length > 0 && (
        <ul className="financial-data-warnings">
          {analysis.warnings.map((warning, index) => <li key={`${warning}-${index}`}>{warning}</li>)}
        </ul>
      )}
      {[...new Map(
        records.flatMap((record) => record.currency_evidence || [])
          .filter((evidence) => evidence.document_id && evidence.page_number)
          .map((evidence) => [
            `${evidence.document_id}-${evidence.page_number}`,
            evidence,
          ]),
      ).values()].map((evidence) => (
        <Link
          className="source-link"
          href={`/documents/${evidence.document_id}?page=${evidence.page_number}`}
          key={`${evidence.document_id}-${evidence.page_number}`}
        >
          <FileText size={14} /> Currency context · page {evidence.page_number}
        </Link>
      ))}
      {error && <p className="error" role="alert">{error}</p>}

      <div className="financial-analysis-actions">
        <Link
          className="button primary"
          href={`/analysis?dataset_id=${analysis.dataset_id}`}
        >
          <ArrowUpRight size={15} /> Open in Financial Analysis
        </Link>
        {conversationId && (
          <Link className="button secondary" href={`/research?conversation=${conversationId}`}>
            <FileText size={15} /> Open conversation
          </Link>
        )}
        <button
          className="button secondary"
          type="button"
          onClick={downloadCsv}
          disabled={downloading}
        >
          {downloading ? <Loader2 className="spin" size={15} /> : <Download size={15} />}
          {downloading ? "Preparing CSV…" : "Download CSV"}
        </button>
      </div>
    </section>
  );
}
