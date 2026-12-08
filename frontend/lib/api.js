const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000"
).replace(/\/$/, "");

async function request(path, options = {}) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), options.timeout || 30000);
  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      signal: controller.signal,
      headers: options.body instanceof FormData
        ? options.headers
        : { "Content-Type": "application/json", ...options.headers },
    });
    const body = await response.json().catch(() => null);
    if (!response.ok) {
      const detail = body?.detail || `Request failed (${response.status})`;
      throw new Error(detail);
    }
    return body;
  } catch (error) {
    if (error.name === "AbortError") throw new Error("The request timed out.");
    if (error instanceof TypeError) {
      throw new Error("The backend is unavailable. Check that FastAPI is running.");
    }
    throw error;
  } finally {
    clearTimeout(timeout);
  }
}

export const api = {
  health: () => request("/health", { timeout: 8000 }),
  documents: () => request("/documents"),
  page: (id, number) => request(`/documents/${id}/pages/${number}`),
  chunks: (id, { pageNumber, limit } = {}) => {
    const params = new URLSearchParams();
    if (pageNumber != null) params.set("page_number", pageNumber);
    if (limit != null) params.set("limit", limit);
    const query = params.toString();
    return request(`/documents/${id}/chunks${query ? `?${query}` : ""}`);
  },
  chunk: (id) => request(`/documents/${id}/chunk`, { method: "POST" }),
  embed: (id) => request(`/documents/${id}/embed`, { method: "POST", timeout: 120000 }),
  upload: (file) => {
    const form = new FormData();
    form.append("file", file);
    return request("/documents/upload", { method: "POST", body: form, timeout: 120000 });
  },
  ask: (question, topK = 5, documentIds) => request("/rag/ask", {
    method: "POST",
    body: JSON.stringify({
      question,
      top_k: topK,
      ...(documentIds ? { document_ids: documentIds } : {}),
    }),
    timeout: 120000,
  }),
  conversations: () => request("/conversations"),
  conversation: (id) => request(`/conversations/${id}`),
  deleteConversation: (id) => request(`/conversations/${id}`, { method: "DELETE" }),
  financialDatasets: () => request("/financial/datasets"),
  financialDataset: (id) => request(`/financial/datasets/${encodeURIComponent(id)}`),
  analyzeFinancialDataset: (id, analysis) => request(
    `/financial/datasets/${encodeURIComponent(id)}/analyze`,
    { method: "POST", body: JSON.stringify(analysis) },
  ),
  expandFinancialDataset: (id, calculation) => request(
    `/financial/datasets/${encodeURIComponent(id)}/expand`,
    {
      method: "POST",
      body: JSON.stringify(calculation ? { calculation } : {}),
      timeout: 120000,
    },
  ),
  analyzeFinancialDatasetPreset: (id, preset) => request(
    `/financial/datasets/${encodeURIComponent(id)}/analyze/preset`,
    { method: "POST", body: JSON.stringify({ preset }) },
  ),
  downloadFinancialDatasetCsv: async (id) => {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 30000);
    try {
      const response = await fetch(
        `${API_BASE_URL}/financial/datasets/${encodeURIComponent(id)}/csv`,
        { signal: controller.signal },
      );
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(body?.detail || `Request failed (${response.status})`);
      }
      return {
        blob: await response.blob(),
        filename: response.headers
          .get("content-disposition")
          ?.match(/filename="?([^";]+)"?/i)?.[1] || `financial-analysis-${id}.csv`,
      };
    } catch (error) {
      if (error.name === "AbortError") throw new Error("The CSV download timed out.");
      if (error instanceof TypeError) {
        throw new Error("The backend is unavailable. Check that FastAPI is running.");
      }
      throw error;
    } finally {
      clearTimeout(timeout);
    }
  },
};

export { API_BASE_URL };
