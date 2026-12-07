"use client";

import { CheckCircle2, Database, Info, Loader2, RefreshCw, ServerCrash, ShieldCheck } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { API_BASE_URL, api } from "../../lib/api";

export default function Settings() {
  const [status, setStatus] = useState(null);
  const [error, setError] = useState("");
  const [checking, setChecking] = useState(true);

  const checkConnection = useCallback(async () => {
    setChecking(true);
    setError("");
    try {
      setStatus(await api.health());
    } catch (requestError) {
      setStatus(null);
      setError(requestError.message);
    } finally {
      setChecking(false);
    }
  }, []);

  useEffect(() => {
    checkConnection();
  }, [checkConnection]);

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <div className="stat-label">Workspace configuration</div>
          <h1>Settings</h1>
          <p className="subtitle">Check service connectivity and review how this workspace handles credentials.</p>
        </div>
      </div>

      <div className="settings-grid">
        <section className="card">
          <div className="section-head">
            <div>
              <div className="stat-label">Service status</div>
              <h2>Backend connection</h2>
            </div>
            {checking ? (
              <span className="badge badge-neutral"><Loader2 className="spin" size={13} /> Checking</span>
            ) : status?.status === "healthy" ? (
              <span className="badge badge-success"><CheckCircle2 size={13} /> Healthy</span>
            ) : (
              <span className="badge badge-danger"><ServerCrash size={13} /> Offline</span>
            )}
          </div>
          <div className="settings-detail">
            <span className="settings-detail-icon"><ServerCrash size={17} /></span>
            <div><strong>API endpoint</strong><small>Public address used by the browser</small></div>
          </div>
          <code className="config-value">{API_BASE_URL}</code>
          <div className="settings-detail">
            <span className="settings-detail-icon"><Database size={17} /></span>
            <div><strong>Database</strong><small>{status?.database === "connected" ? "Connected and responding" : status ? "Connection unavailable" : "Status unavailable"}</small></div>
            {status?.database === "connected" && <CheckCircle2 className="settings-check" size={17} aria-label="Connected" />}
          </div>
          {error && <div className="error" role="alert">{error}</div>}
          <div className="settings-actions">
            <button className="button secondary" type="button" onClick={checkConnection} disabled={checking}>
              {checking ? <Loader2 className="spin" size={15} /> : <RefreshCw size={15} />}
              Check connection
            </button>
          </div>
        </section>

        <section className="card">
          <div className="section-head">
            <div>
              <div className="stat-label">Privacy and safety</div>
              <h2>Credentials stay private</h2>
            </div>
            <ShieldCheck size={19} aria-hidden="true" />
          </div>
          <p className="subtitle">Sensitive configuration is read only by the backend services.</p>
          <div className="security-note">
            The browser receives the public API URL only. Database connection strings and the Gemini API key are not sent to the frontend.
          </div>
          <div className="settings-detail settings-info">
            <span className="settings-detail-icon"><Info size={17} /></span>
            <div>
              <strong>Evidence-backed answers</strong>
              <small>Responses include links to the report pages used for retrieval.</small>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
