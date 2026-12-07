"use client";

import {
  ArrowDownRight,
  ArrowUpRight,
  BarChart3,
  Loader2,
  Search,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useState } from "react";
import { api } from "../../lib/api";

const money = (value) => value == null
  ? "—"
  : new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: "USD",
      notation: "compact",
      maximumFractionDigits: 2,
    }).format(value);

export default function Analysis() {
  const [ticker, setTicker] = useState("AAPL");
  const [start, setStart] = useState("2020-09-26");
  const [end, setEnd] = useState("2021-06-26");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function run(event) {
    event.preventDefault();
    const normalizedTicker = ticker.trim().toUpperCase();
    if (!normalizedTicker || !start || !end) {
      setError("Enter a ticker and both reporting dates.");
      return;
    }
    if (start >= end) {
      setError("The start date must be earlier than the end date.");
      return;
    }

    setBusy(true);
    setError("");
    try {
      setData(await api.compare(normalizedTicker, start, end));
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  const chartData = data
    ? Object.entries(data.metrics).map(([name, metric]) => ({
        name: name.replaceAll("_", " "),
        start: metric.start_value ?? 0,
        end: metric.end_value ?? 0,
      }))
    : [];

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <div className="stat-label">Structured financial data</div>
          <h1>Financial <span className="accent-text">analysis</span></h1>
          <p className="subtitle">Compare reported company metrics across two periods using the connected financial dataset.</p>
        </div>
      </div>

      <section className="card analysis-controls">
        <div className="section-head">
          <div>
            <div className="stat-label">Comparison builder</div>
            <h2>Choose a reporting window</h2>
          </div>
          <span className="badge badge-neutral">Source-backed</span>
        </div>
        <form className="form-row" onSubmit={run}>
          <label className="analysis-field ticker-field">
            <span>Ticker</span>
            <input
              value={ticker}
              onChange={(event) => setTicker(event.target.value)}
              placeholder="AAPL"
              maxLength={10}
              autoCapitalize="characters"
            />
          </label>
          <label className="analysis-field">
            <span>Start date</span>
            <input type="date" value={start} onChange={(event) => setStart(event.target.value)} />
          </label>
          <label className="analysis-field">
            <span>End date</span>
            <input type="date" value={end} onChange={(event) => setEnd(event.target.value)} />
          </label>
          <button className="button primary" type="submit" disabled={busy}>
            {busy ? <Loader2 className="spin" size={15} /> : <Search size={15} />}
            {busy ? "Comparing…" : "Compare periods"}
          </button>
        </form>
      </section>

      {error && <div className="error" role="alert">{error}</div>}
      {busy && <div className="card loading" role="status">Loading reported financial data…</div>}
      {!data && !busy && (
        <div className="empty">
          <BarChart3 size={27} />
          <strong>Compare reported periods</strong>
          <p>Choose a ticker and two dates to see a source-backed metric comparison.</p>
        </div>
      )}
      {data && !busy && (
        <>
          <div className="analysis-result-heading">
            <div>
              <div className="stat-label">Comparison result</div>
              <h2>{data.company} <span className="badge badge-neutral">{data.ticker}</span></h2>
            </div>
            <p className="subtitle">{data.start_date} <span aria-hidden="true">→</span> {data.end_date}</p>
          </div>

          <div className="grid metric-grid">
            {Object.entries(data.metrics).map(([name, metric]) => (
              <article className="card metric-card" key={name}>
                <div className="metric-name">{name.replaceAll("_", " ")}</div>
                <div className="metric-number">{money(metric.end_value)}</div>
                <div className={metric.percentage_change >= 0 ? "positive" : "negative"}>
                  {metric.percentage_change == null ? "Change unavailable" : (
                    <>
                      {metric.percentage_change >= 0
                        ? <ArrowUpRight size={14} aria-hidden="true" />
                        : <ArrowDownRight size={14} aria-hidden="true" />}
                      {metric.percentage_change}% period change
                    </>
                  )}
                </div>
                <div className="stat-note">From {money(metric.start_value)} · absolute {money(metric.absolute_change)}</div>
              </article>
            ))}
          </div>

          <section className="card analysis-chart-card">
            <div className="section-head">
              <div>
                <div className="stat-label">Visual comparison</div>
                <h2>Reported values by metric</h2>
              </div>
              <span className="stat-note">USD · source dataset units</span>
            </div>
            <div className="chart-legend">
              <span><i className="legend-dot start" /> {start}</span>
              <span><i className="legend-dot end" /> {end}</span>
            </div>
            <div className="analysis-chart" role="img" aria-label="Bar chart comparing financial metrics across the selected dates">
              <ResponsiveContainer width="100%" height={320}>
                <BarChart data={chartData} margin={{ top: 12, right: 12, left: 8, bottom: 42 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e8edf4" />
                  <XAxis dataKey="name" angle={-18} textAnchor="end" height={58} tick={{ fontSize: 11, fill: "#718099" }} />
                  <YAxis tick={{ fontSize: 11, fill: "#718099" }} tickFormatter={money} width={78} />
                  <Tooltip formatter={money} />
                  <Bar dataKey="start" fill="#9db8ef" name={start} radius={[4, 4, 0, 0]} />
                  <Bar dataKey="end" fill="#3569dc" name={end} radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </section>

          <section className="card data-table-card">
            <div className="section-head">
              <div>
                <div className="stat-label">Detailed breakdown</div>
                <h2>Underlying values</h2>
              </div>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>Metric</th><th>{start}</th><th>{end}</th><th>Absolute change</th><th>Percentage change</th></tr>
                </thead>
                <tbody>
                  {Object.entries(data.metrics).map(([name, metric]) => (
                    <tr key={name}>
                      <td><strong>{name.replaceAll("_", " ")}</strong></td>
                      <td>{money(metric.start_value)}</td>
                      <td>{money(metric.end_value)}</td>
                      <td>{money(metric.absolute_change)}</td>
                      <td>{metric.percentage_change == null ? "—" : `${metric.percentage_change}%`}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
