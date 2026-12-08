"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  ArrowUpRight,
  BarChart3,
  Download,
  FileText,
  Loader2,
  RefreshCw,
  Search,
  TrendingUp,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Suspense, useEffect, useMemo, useState } from "react";
import { api } from "../../lib/api";
import {
  formatFinancialNumber,
  reportedFinancialValue,
} from "../../lib/financial-format";

const DATA_VIEWS = [
  ["overview", "Overview"],
  ["growth", "Growth"],
  ["profitability", "Profitability"],
  ["liquidity", "Liquidity"],
  ["cash_flow", "Cash flow"],
  ["all", "All records"],
];
const VIEW_METRICS = {
  growth: ["total_revenue"],
  profitability: ["gross_profit", "operating_income", "net_income", "operating_expenses"],
  liquidity: [
    "current_assets",
    "current_liabilities",
    "cash_and_equivalents",
    "short_term_investments",
    "accounts_receivable",
  ],
  cash_flow: [
    "operating_cash_flow",
    "investing_cash_flow",
    "financing_cash_flow",
    "capital_expenditure",
  ],
};
const ANALYSIS_PRESETS = [
  ["revenue_growth", "Revenue growth"],
  ["profitability", "Profitability"],
  ["liquidity", "Liquidity"],
  ["cash_flow", "Cash flow"],
  ["balance_sheet", "Balance sheet"],
];

function AnalysisFallback() {
  return <div className="page"><div className="loading" role="status">Opening financial analysis…</div></div>;
}

export default function Analysis() {
  return (
    <Suspense fallback={<AnalysisFallback />}>
      <AnalysisWorkspace />
    </Suspense>
  );
}

function AnalysisWorkspace() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const requestedDatasetId = searchParams.get("dataset_id");
  const [datasets, setDatasets] = useState([]);
  const [dataset, setDataset] = useState(null);
  const [metricName, setMetricName] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [selectedPeriod, setSelectedPeriod] = useState("");
  const [calculation, setCalculation] = useState("year_over_year_growth");
  const [latestAnalysis, setLatestAnalysis] = useState(null);
  const [presetAnalysis, setPresetAnalysis] = useState(null);
  const [activeView, setActiveView] = useState("overview");
  const [loadingList, setLoadingList] = useState(true);
  const [loadingDataset, setLoadingDataset] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [expanding, setExpanding] = useState(false);
  const [runningPreset, setRunningPreset] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  useEffect(() => {
    let active = true;
    api.financialDatasets()
      .then((items) => {
        if (active) setDatasets(items);
      })
      .catch((requestError) => {
        if (active) setError(requestError.message);
      })
      .finally(() => {
        if (active) setLoadingList(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!requestedDatasetId) {
      setDataset(null);
      return;
    }
    let active = true;
    setLoadingDataset(true);
    setError("");
    setLatestAnalysis(null);
    setPresetAnalysis(null);
    api.financialDataset(requestedDatasetId)
      .then((value) => {
        if (active) setDataset(value);
      })
      .catch((requestError) => {
        if (active) {
          setDataset(null);
          setError(requestError.message);
        }
      })
      .finally(() => {
        if (active) setLoadingDataset(false);
      });
    return () => {
      active = false;
    };
  }, [requestedDatasetId]);

  const records = dataset?.extracted_records || [];
  const metrics = useMemo(
    () => [...new Set(records.map((record) => record.metric_name).filter(Boolean))],
    [records],
  );
  const companies = useMemo(
    () => [...new Set(records.map((record) => record.company_name).filter(Boolean))],
    [records],
  );
  const periods = useMemo(
    () => [...new Set(records.map((record) => record.reporting_period).filter(Boolean))],
    [records],
  );
  const selectableMetrics = useMemo(
    () => VIEW_METRICS[activeView]
      ? metrics.filter((metric) => VIEW_METRICS[activeView].includes(metric))
      : metrics,
    [activeView, metrics],
  );
  const calculationCapabilities = dataset?.calculation_availability || [];
  const calculationOptions = calculationCapabilities.map((capability) => ({
    ...capability,
    optionLabel: `${capability.label}${capability.available ? "" : " · needs data"}`,
  }));
  const selectedCapability = calculationCapabilities.find(
    (capability) => capability.calculation === calculation,
  );

  useEffect(() => {
    if (selectableMetrics.length && !selectableMetrics.includes(metricName)) {
      setMetricName(selectableMetrics[0]);
    } else if (!selectableMetrics.length && metricName) {
      setMetricName("");
    }
    if (companyName && !companies.includes(companyName)) setCompanyName("");
    if (selectedPeriod && !periods.includes(selectedPeriod)) setSelectedPeriod("");
  }, [selectableMetrics, companies, periods, metricName, companyName, selectedPeriod]);

  useEffect(() => {
    if (!calculationCapabilities.length) return;
    const current = calculationCapabilities.find(
      (capability) => capability.calculation === calculation,
    );
    if (current?.available) return;
    const firstAvailable = calculationCapabilities.find((capability) => capability.available);
    setCalculation((firstAvailable || calculationCapabilities[0]).calculation);
  }, [calculationCapabilities, calculation]);

  const visibleRecords = useMemo(
    () => records.filter((record) =>
      (!metricName || record.metric_name === metricName)
      && (!companyName || record.company_name === companyName)
      && (!selectedPeriod || record.reporting_period === selectedPeriod),
    ),
    [records, metricName, companyName, selectedPeriod],
  );
  const viewRecords = useMemo(() => {
    const allowedMetrics = VIEW_METRICS[activeView];
    if (!allowedMetrics) return visibleRecords;
    return visibleRecords.filter((record) => allowedMetrics.includes(record.metric_name));
  }, [activeView, visibleRecords]);
  const viewDatasetRecords = useMemo(() => {
    const allowedMetrics = VIEW_METRICS[activeView];
    return records.filter((record) =>
      (!allowedMetrics || allowedMetrics.includes(record.metric_name))
      && (!companyName || record.company_name === companyName)
      && (!selectedPeriod || record.reporting_period === selectedPeriod),
    );
  }, [activeView, records, companyName, selectedPeriod]);
  const chartData = useMemo(
    () => viewRecords
      .map((record) => ({
        period: companyName
          ? record.reporting_period
          : `${record.reporting_period} · ${record.company_name}`,
        company: record.company_name,
        value: Number(record.normalized_value),
        currency: record.currency,
      }))
      .filter((record) => Number.isFinite(record.value)),
    [viewRecords],
  );
  const metricCards = useMemo(() => {
    const latestByMetric = new Map();
    records
      .filter((record) =>
        (!companyName || record.company_name === companyName)
        && (!VIEW_METRICS[activeView] || VIEW_METRICS[activeView].includes(record.metric_name)),
      )
      .forEach((record) => {
        const key = `${record.company_name}::${record.metric_name}`;
        const previous = latestByMetric.get(key);
        const order = (item) => `${item.fiscal_year || ""}-${item.period_end || item.reporting_period || ""}`;
        if (!previous || order(record) > order(previous)) {
          latestByMetric.set(key, record);
        }
      });
    return [...latestByMetric.values()];
  }, [records, companyName, activeView]);
  const calculationRows = useMemo(() => {
    if (!Array.isArray(latestAnalysis?.result)) return [];
    return latestAnalysis.result.flatMap((item) => (
      item.companies
        ? item.companies.map((company) => ({
            ...company,
            metric_name: item.metric_name,
            reporting_period: item.reporting_period,
            source_ids: company.source_id ? [company.source_id] : [],
          }))
        : [item]
    ));
  }, [latestAnalysis]);

  function chooseDataset(id) {
    setLatestAnalysis(null);
    setPresetAnalysis(null);
    setSuccess("");
    setActiveView("overview");
    router.replace(`/analysis?dataset_id=${encodeURIComponent(id)}`, { scroll: false });
  }

  function chooseView(view) {
    setActiveView(view);
    const allowedMetrics = VIEW_METRICS[view];
    if (allowedMetrics && !allowedMetrics.includes(metricName)) {
      setMetricName(metrics.find((metric) => allowedMetrics.includes(metric)) || "");
    }
  }

  async function downloadCsv() {
    if (!dataset?.id) return;
    setDownloading(true);
    setError("");
    try {
      const { blob, filename } = await api.downloadFinancialDatasetCsv(dataset.id);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setDownloading(false);
    }
  }

  async function runAnalysis(event) {
    event.preventDefault();
    if (!dataset?.id) return;
    setAnalyzing(true);
    setError("");
    setSuccess("");
    setLatestAnalysis(null);
    setPresetAnalysis(null);
    try {
      const request = {
        calculation,
        ...(metricName && [
          "absolute_change",
          "percentage_change",
          "year_over_year_growth",
          "quarter_over_quarter_growth",
          "compound_annual_growth_rate",
          "historical_trend",
          "company_comparison",
        ].includes(calculation)
          ? { metric_name: metricName }
          : {}),
        ...(companyName && calculation !== "company_comparison"
          ? { company_name: companyName }
          : {}),
        ...(selectedPeriod ? { reporting_period: selectedPeriod } : {}),
      };
      const result = await api.analyzeFinancialDataset(dataset.id, request);
      setLatestAnalysis(result);
      setDataset((current) => ({
        ...current,
        calculated_results: [...(current.calculated_results || []), result],
      }));
      setSuccess(
        result.status === "available"
          ? "Calculation completed using compatible report evidence."
          : "This calculation is unavailable until its required facts are found.",
      );
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setAnalyzing(false);
    }
  }

  async function expandDataset() {
    if (!dataset?.id || expanding) return;
    setExpanding(true);
    setError("");
    setSuccess("");
    setLatestAnalysis(null);
    setPresetAnalysis(null);
    try {
      const result = await api.expandFinancialDataset(
        dataset.id,
        calculation,
      );
      const refreshed = await api.financialDataset(dataset.id);
      setDataset(refreshed);
      setDatasets((items) => items.map((item) => (
        item.id === refreshed.id
          ? { ...item, record_count: refreshed.record_count, metrics: refreshed.metrics }
          : item
      )));
      setSuccess(
        result.status === "expanded"
          ? `Added ${result.records_added} facts and enriched ${result.records_enriched} existing facts from stored report pages.`
          : "No additional statement facts were available; existing records were left unchanged.",
      );
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setExpanding(false);
    }
  }

  async function runPreset(preset) {
    if (!dataset?.id || runningPreset) return;
    setRunningPreset(true);
    setError("");
    setSuccess("");
    setLatestAnalysis(null);
    try {
      const result = await api.analyzeFinancialDatasetPreset(dataset.id, preset);
      setPresetAnalysis(result);
      setSuccess(
        result.status === "available"
          ? `${preset.replaceAll("_", " ")} preset completed where operands were available.`
          : "The preset ran, but this dataset is missing its required operands.",
      );
      const refreshed = await api.financialDataset(dataset.id);
      setDataset(refreshed);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setRunningPreset(false);
    }
  }

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <div className="stat-label">Evidence-backed financial workspace</div>
          <h1>Financial <span className="accent-text">analysis</span></h1>
          <p className="subtitle">Explore figures extracted from your uploaded reports and calculate metrics deterministically.</p>
        </div>
        {dataset && (
          <div className="financial-analysis-actions">
            <Link className="button secondary" href={`/research?conversation=${dataset.conversation_id}`}>
              <ArrowUpRight size={15} /> Open research conversation
            </Link>
            <button className="button secondary" onClick={downloadCsv} disabled={downloading} type="button">
              {downloading ? <Loader2 className="spin" size={15} /> : <Download size={15} />}
              {downloading ? "Preparing CSV…" : "Download CSV"}
            </button>
          </div>
        )}
      </div>

      {error && <div className="error" role="alert">{error}</div>}
      {success && <div className="success" role="status">{success}</div>}
      {loadingList ? (
        <div className="card loading" role="status"><Loader2 className="spin" size={17} /> Loading saved financial datasets…</div>
      ) : datasets.length === 0 ? (
        <div className="empty">
          <BarChart3 size={28} />
          <strong>No financial analysis datasets yet.</strong>
          <p>Ask a financial question in Research Chat to generate your first analysis.</p>
          <Link className="button primary" href="/research">Open Research Chat</Link>
        </div>
      ) : (
        <div className="financial-workspace">
          <section className="card dataset-picker">
            <div className="section-head">
              <div>
                <div className="stat-label">Saved analyses</div>
                <h2>Select a research dataset</h2>
              </div>
              <span className="badge badge-neutral">{datasets.length} datasets</span>
            </div>
            <div className="dataset-list">
              {datasets.map((item) => (
                <button
                  type="button"
                  className={`dataset-list-item ${String(item.id) === String(dataset?.id) ? "selected" : ""}`}
                  key={item.id}
                  onClick={() => chooseDataset(item.id)}
                  aria-current={String(item.id) === String(dataset?.id) ? "true" : undefined}
                >
                  <strong>{item.title}</strong>
                  <span>{item.original_question}</span>
                  <small>{item.record_count} records · {item.created_at ? new Date(item.created_at).toLocaleString() : "Saved"}</small>
                </button>
              ))}
            </div>
          </section>

          {loadingDataset ? (
            <div className="card loading" role="status"><Loader2 className="spin" size={17} /> Loading the selected dataset…</div>
          ) : dataset ? (
            <>
              <section className="card dataset-overview">
                <div className="section-head">
                  <div>
                    <div className="stat-label">Research dataset</div>
                    <h2>{dataset.title}</h2>
                  </div>
                  <span className={`badge ${dataset.status === "partial" ? "badge-neutral" : "badge-success"}`}>
                    {dataset.record_count} stored facts · {dataset.status || "available"}
                  </span>
                </div>
                <p className="dataset-question">{dataset.original_question}</p>
                <div className="financial-analysis-meta">
                  <span className="badge badge-neutral">{dataset.analysis_type.replaceAll("_", " ")}</span>
                  {companies.map((company) => <span className="badge badge-neutral" key={company}>{company}</span>)}
                  {periods.map((period) => <span className="badge badge-neutral" key={period}>{period}</span>)}
                </div>
                {dataset.source_references?.length > 0 && (
                  <div className="dataset-sources">
                    <strong>Source documents</strong>
                    {dataset.source_references.map((source) => (
                      <Link
                        key={`${source.document_id}-${source.page_number}-${source.source_id}`}
                        className="source-link"
                        href={`/documents/${source.document_id}?page=${source.page_number}`}
                      >
                        <FileText size={14} /> {source.filename} · page {source.page_number}
                      </Link>
                    ))}
                  </div>
                )}
              </section>

              {dataset.insights?.length > 0 && (
                <section className="card deterministic-insights">
                  <div className="section-head">
                    <div>
                      <div className="stat-label">Evidence-linked observations</div>
                      <h2>What the stored figures show</h2>
                    </div>
                    <span className="badge badge-neutral">Deterministic</span>
                  </div>
                  <ul>
                    {dataset.insights.map((insight, index) => (
                      <li key={`${insight.metric_name}-${insight.start_period}-${index}`}>
                        <span>{insight.text}</span>
                        {insight.source_ids?.map((sourceId) => {
                          const source = dataset.source_references?.find(
                            (item) => item.source_id === sourceId,
                          );
                          return source ? (
                            <Link
                              className="link"
                              href={`/documents/${source.document_id}?page=${source.page_number}`}
                              key={sourceId}
                            >
                              {sourceId}
                            </Link>
                          ) : null;
                        })}
                      </li>
                    ))}
                  </ul>
                </section>
              )}

              <nav className="analysis-view-tabs" aria-label="Financial data views">
                {DATA_VIEWS.map(([key, label]) => (
                  <button
                    className={activeView === key ? "active" : ""}
                    type="button"
                    aria-pressed={activeView === key}
                    onClick={() => chooseView(key)}
                    key={key}
                  >
                    {label}
                  </button>
                ))}
              </nav>

              <div className="grid metric-grid">
                {metricCards.map((record) => (
                  <article className="card metric-card" key={`${record.metric_name}-${record.company_name}`}>
                    <div className="metric-name">{record.metric_name.replaceAll("_", " ")}</div>
                    <div className="metric-number" title={`${record.normalized_value} base units`}>
                      {formatFinancialNumber(record.normalized_value, { currency: record.currency })}
                    </div>
                    <div className="stat-note">{record.company_name} · {record.reporting_period}</div>
                    <div className="stat-note">
                      Reported {reportedFinancialValue(record)} {record.original_unit || "unit not stated"}
                    </div>
                    <div className="stat-note">
                      {record.currency ? `${record.currency} evidenced` : "Currency not evidenced"} · {record.source_id}, p. {record.page_number}
                    </div>
                  </article>
                ))}
              </div>

              <section className="card analysis-controls">
                <div className="section-head">
                  <div>
                    <div className="stat-label">Deterministic analysis</div>
                    <h2>Calculate from this dataset</h2>
                  </div>
                  <span className="badge badge-neutral">
                    {selectedCapability?.available ? "Operands available" : "Operand availability checked"}
                  </span>
                </div>
                <div className="analysis-presets" aria-label="Analysis presets">
                  <span>Run a preset:</span>
                  {ANALYSIS_PRESETS.map(([preset, label]) => (
                    <button
                      className="button secondary"
                      type="button"
                      onClick={() => runPreset(preset)}
                      disabled={runningPreset}
                      key={preset}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                <form className="form-row" onSubmit={runAnalysis}>
                  <label className="analysis-field">
                    <span>Calculation</span>
                    <select value={calculation} onChange={(event) => setCalculation(event.target.value)}>
                      {calculationOptions.map((option) => (
                        <option
                          value={option.calculation}
                          key={option.calculation}
                          disabled={!option.available}
                        >
                          {option.optionLabel}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="analysis-field">
                    <span>Metric</span>
                    <select value={metricName} onChange={(event) => setMetricName(event.target.value)}>
                      {selectableMetrics.map((metric) => <option value={metric} key={metric}>{metric.replaceAll("_", " ")}</option>)}
                    </select>
                  </label>
                  <label className="analysis-field">
                    <span>Company</span>
                    <select value={companyName} onChange={(event) => setCompanyName(event.target.value)}>
                      <option value="">All companies</option>
                      {companies.map((company) => <option value={company} key={company}>{company}</option>)}
                    </select>
                  </label>
                  <label className="analysis-field">
                    <span>Period filter</span>
                    <select value={selectedPeriod} onChange={(event) => setSelectedPeriod(event.target.value)}>
                      <option value="">All periods</option>
                      {periods.map((period) => <option value={period} key={period}>{period}</option>)}
                    </select>
                  </label>
                  <button className="button primary" type="submit" disabled={analyzing || !selectedCapability?.available}>
                    {analyzing ? <Loader2 className="spin" size={15} /> : <RefreshCw size={15} />}
                    {analyzing ? "Calculating…" : "Run calculation"}
                  </button>
                  <button
                    className="button secondary"
                    type="button"
                    onClick={expandDataset}
                    disabled={expanding}
                  >
                    {expanding ? <Loader2 className="spin" size={15} /> : <Search size={15} />}
                    {expanding ? "Checking stored pages…" : "Expand from stored reports"}
                  </button>
                </form>
                {selectedCapability && (
                  <p className="stat-note">
                    {selectedCapability.description}
                    {selectedCapability.missing_operands?.length > 0
                      ? ` Missing: ${selectedCapability.missing_operands.join(", ")}.`
                      : ""}
                  </p>
                )}
                <p className="stat-note">Percentage change uses the absolute starting value as its denominator; a zero baseline has no defined percentage change.</p>
              </section>

              {latestAnalysis && (
                <section className="card calculated-result" aria-live="polite">
                  <div className="section-head">
                    <div>
                      <div className="stat-label">Calculation result</div>
                      <h2>{latestAnalysis.calculation.replaceAll("_", " ")}</h2>
                    </div>
                    <span className={`badge ${latestAnalysis.status === "available" ? "badge-success" : "badge-neutral"}`}>
                      {latestAnalysis.status === "available" ? "Available" : "Insufficient data"}
                    </span>
                  </div>
                  {calculationRows.length ? (
                    <div className="table-wrap">
                      <table>
                        <thead><tr><th>Company / metric</th><th>Period</th><th>Result</th><th>Sources</th></tr></thead>
                        <tbody>
                          {calculationRows.map((item, index) => (
                            <tr key={`${item.company_name}-${item.reporting_period}-${index}`}>
                              <td>{item.company_name} · {item.metric_name?.replaceAll("_", " ") || item.segment || ""}</td>
                              <td>{item.reporting_period || `${item.start_period || ""} → ${item.end_period || ""}`}</td>
                              <td>{item.value}{item.unit === "%" ? "%" : ` ${item.unit || ""}`}</td>
                              <td>{item.source_ids?.join(", ") || "—"}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : <p>No compatible operands or reporting periods were available.</p>}
                  {latestAnalysis.warnings?.map((warning, index) => <p className="inline-help" key={`${warning}-${index}`}>{warning}</p>)}
                </section>
              )}

              {presetAnalysis && (
                <section className="card calculated-result" aria-live="polite">
                  <div className="section-head">
                    <div>
                      <div className="stat-label">Preset results</div>
                      <h2>{presetAnalysis.preset.replaceAll("_", " ")}</h2>
                    </div>
                    <span className={`badge ${presetAnalysis.status === "available" ? "badge-success" : "badge-neutral"}`}>
                      {presetAnalysis.status === "available" ? "Some calculations available" : "Insufficient operands"}
                    </span>
                  </div>
                  <div className="preset-results">
                    {presetAnalysis.results.map((result) => (
                      <article key={result.calculation}>
                        <strong>{result.calculation.replaceAll("_", " ")}</strong>
                        {result.status === "available" ? (
                          (result.result || []).map((item, index) => (
                            <p key={`${item.reporting_period || item.end_period || "result"}-${index}`}>
                              {item.reporting_period || `${item.start_period || ""} → ${item.end_period || ""}`}
                              {": "}
                              {item.value}{item.unit === "%" ? "%" : ` ${item.unit || ""}`}
                            </p>
                          ))
                        ) : (
                          <p>No compatible operands or periods were available.</p>
                        )}
                        {result.warnings?.map((warning, index) => (
                          <small key={`${warning}-${index}`}>{warning}</small>
                        ))}
                      </article>
                    ))}
                  </div>
                </section>
              )}

              <section className="card analysis-chart-card">
                <div className="section-head">
                  <div>
                    <div className="stat-label">Actual extracted values</div>
                    <h2>{metricName ? `${metricName.replaceAll("_", " ")} by reporting period` : "Select a metric to chart"}</h2>
                  </div>
                  <span className="stat-note">
                    {chartData[0]?.currency || "Currency not evidenced"} · normalized base units
                  </span>
                </div>
                {chartData.length > 0 ? (
                  <div className="analysis-chart" role="img" aria-label={`${metricName} extracted values by reporting period`}>
                    <ResponsiveContainer width="100%" height={310}>
                      {chartData.length > 2 ? (
                        <LineChart data={chartData} margin={{ top: 12, right: 20, left: 10, bottom: 12 }}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#e8edf4" />
                          <XAxis dataKey="period" tick={{ fontSize: 11, fill: "#718099" }} />
                          <YAxis tick={{ fontSize: 11, fill: "#718099" }} tickFormatter={(value) => formatFinancialNumber(value, { currency: chartData[0]?.currency })} />
                          <Tooltip formatter={(value) => formatFinancialNumber(value, { currency: chartData[0]?.currency })} />
                          <Line type="monotone" dataKey="value" stroke="#3569dc" strokeWidth={2} dot={{ r: 4 }} />
                        </LineChart>
                      ) : (
                        <BarChart data={chartData} margin={{ top: 12, right: 20, left: 10, bottom: 12 }}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#e8edf4" />
                          <XAxis dataKey="period" tick={{ fontSize: 11, fill: "#718099" }} />
                          <YAxis tick={{ fontSize: 11, fill: "#718099" }} tickFormatter={(value) => formatFinancialNumber(value, { currency: chartData[0]?.currency })} />
                          <Tooltip formatter={(value) => formatFinancialNumber(value, { currency: chartData[0]?.currency })} />
                          <Bar dataKey="value" fill="#3569dc" radius={[4, 4, 0, 0]} />
                        </BarChart>
                      )}
                    </ResponsiveContainer>
                  </div>
                ) : (
                  <p className="empty compact">There are not enough actual values for this metric to chart a trend.</p>
                )}
              </section>

              <section className="card data-table-card">
                <div className="section-head">
                  <div>
                    <div className="stat-label">Auditable source data</div>
                    <h2>Extracted financial records</h2>
                  </div>
                  <span className="stat-note">{viewDatasetRecords.length} shown · {records.length} total</span>
                </div>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr><th>Metric</th><th>Company</th><th>Period</th><th>Reported</th><th>Normalized</th><th>Currency / unit</th><th>Source</th></tr>
                    </thead>
                    <tbody>
                      {viewDatasetRecords.map((record) => (
                        <tr key={`${record.document_id}-${record.chunk_id}-${record.metric_name}-${record.reporting_period}-${record.segment || ""}`}>
                          <td>{record.metric_name.replaceAll("_", " ")}{record.segment ? ` · ${record.segment}` : ""}</td>
                          <td>{record.company_name}</td>
                          <td>{record.reporting_period}</td>
                          <td>{reportedFinancialValue(record)}</td>
                          <td title={`${record.normalized_value} base units`}>
                            {formatFinancialNumber(record.normalized_value, { compact: false })}
                          </td>
                          <td>
                            {record.currency || "Not evidenced"} · {record.original_unit || "unit not stated"}
                            {record.currency_evidence?.map((evidence, index) => (
                              <Link
                                className="link currency-evidence-link"
                                href={`/documents/${evidence.document_id || record.document_id}?page=${evidence.page_number}`}
                                key={`${evidence.page_number}-${index}`}
                              >
                                Currency context p. {evidence.page_number}
                              </Link>
                            ))}
                          </td>
                          <td>
                            <Link className="link" href={`/documents/${record.document_id}?page=${record.page_number}`}>
                              {record.source_id} · {record.filename
                                || dataset.source_references?.find((source) => source.source_id === record.source_id)?.filename
                                || `Document ${record.document_id}`} · p. {record.page_number}
                            </Link>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>

              {dataset.warnings?.length > 0 && (
                <section className="card financial-data-warnings">
                  <h2>Data quality notes</h2>
                  <ul>{dataset.warnings.map((warning, index) => <li key={`${warning}-${index}`}>{warning}</li>)}</ul>
                </section>
              )}
            </>
          ) : (
            <div className="empty">
              <BarChart3 size={28} />
              <strong>Select a saved financial dataset</strong>
              <p>Each dataset is linked to a question and evidence in Research Chat.</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
