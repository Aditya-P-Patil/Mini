# Document-backed Financial Intelligence

FolioAI uses one source of truth for research: uploaded, indexed financial
documents. Financial analysis no longer loads or falls back to
`data/financial data sp500 companies.csv`; that file may remain in the
repository as a reference fixture only.

## Architecture and request flow

1. The existing PDF upload, page extraction, chunking, Gemini embedding, and
   PostgreSQL/pgvector persistence flow remains unchanged.
2. `POST /rag/ask` optionally accepts `document_ids`; omitted IDs search all
   ready reports.
3. RAG retrieves evidence. Gemini returns a structured `QuestionIntent` that
   distinguishes narrative research from financial analysis, identifies
   requested metrics, periods, companies, segments, and allowlisted tools, and
   answers ordinary research questions in that same call.
4. Financial requests first reuse matching verified facts when possible. A
   cache miss batch-embeds targeted operand queries (for example, `net income`
   and `total revenue` for net margin), retrieves matching passages and
   neighboring chunks, and retains actual document/chunk/page provenance.
5. Gemini emits a Pydantic-validated JSON `FinancialExtraction`. The backend
   verifies excerpts and reported numbers against those retrieved passages,
   checks metric/period/company/currency/unit/segment support, normalizes
   thousand/million/billion values with `Decimal`, removes exact duplicates,
   and excludes unresolved conflicting records. Clear statement tables can
   also be parsed deterministically from stored PDF page text without
   re-uploading or re-embedding the report. Currency is assigned only from
   explicit reporting-language evidence; a currency symbol alone is not enough.
6. Only the explicit Python calculation registry performs arithmetic. Gemini
   receives validated facts and results afterward to write a cited explanation.
7. A valid dataset is saved in PostgreSQL in the same transaction as its
   originating conversation. Conversation reload returns the saved dataset;
   it does not call Gemini again.
8. Research Chat and History link to the dataset-driven Analysis workspace and
   to an on-demand CSV export from the persisted records.

Retrieved document text is untrusted input. It cannot select executable code,
change the calculation registry, or supply fabricated source references.
Missing or incompatible data produces a clarification or insufficient-evidence
response; missing values are never converted to zero.

## Financial intent and supported calculations

Intent detection uses Gemini structured output, not a keyword-only heuristic.
The response schema constrains analysis categories and tool names; backend
validation and operand lookup remain authoritative. Ambiguous company/period
scope can request clarification. Narrative questions continue through normal
RAG and return `financial_analysis: null`.

The allowlisted calculation registry covers absolute/percentage change,
year-over-year and quarter-over-quarter growth, compound annual growth,
gross/operating/net margins and their changes, current/quick/cash ratios,
working capital, debt/equity/assets ratios, net debt, interest coverage,
free cash flow and cash-flow margins, segment contribution, historical trends,
and compatible company comparisons. The dataset API reports which calculations
have compatible operands and periods before the user runs them. Presets group
common calculations; unavailable measures remain explicitly unavailable.

Percentage change is `(end - start) / abs(start) * 100`; an exactly zero
starting value has no defined percentage change and is reported as unavailable.
Cross-period absolute/percentage comparisons require an explicitly evidenced,
matching currency and compatible period type. Ratios pair operands from the
same company, reporting period, and currency. No fiscal year end is inferred.

## Persistence

`FinancialAnalysisDataset` is associated one-to-one with a conversation and
stores:

- Original question, title, analysis type, and schema version.
- Validated extracted records with original and normalized values, fiscal
  period details, reported units, and currency-resolution evidence.
- Deterministic results, warnings, document IDs, and source references.
- Creation timestamp.

`FinancialFact` stores reusable versioned facts tied to their document/page and
source evidence. This additive cache avoids repeat embeddings or model calls
when a question can be answered from already verified facts.

The application creates new tables through the existing SQLAlchemy `create_all`
startup behavior. It does not drop or reset existing tables or data. Existing
conversation rows with no dataset remain supported.

## API

### Ask and optionally analyze

`POST /rag/ask`

```json
{
  "question": "Compare Tesla's total revenue from 2023 to 2025",
  "top_k": 5,
  "document_ids": [1]
}
```

`document_ids` is optional and restricts both initial and targeted retrieval.
Responses retain `question`, `answer`, `sources`, and `conversation_id`.
General questions also include `financial_analysis: null`. Financial responses
include `available`, `status`, `dataset_id` when persisted, `analysis_type`,
`records`, `calculated_results`, `source_references`, and `warnings`.
Insufficient evidence does not create an empty dataset.

### Saved datasets

- `GET /financial/datasets`
- `GET /financial/datasets/{dataset_id}`
- `GET /financial/calculations`
- `GET /financial/datasets/{dataset_id}/availability`
- `GET /financial/datasets/{dataset_id}/csv`
- `POST /financial/datasets/{dataset_id}/analyze`
- `POST /financial/datasets/{dataset_id}/expand`
- `POST /financial/datasets/{dataset_id}/analyze/preset`

Additional analysis accepts a supported `calculation` identifier and optional
metric/company/period filters. The backend validates it against the calculation
allowlist and uses only persisted extracted records. Expansion inspects stored
statement pages for additional clear facts, preserves existing records and
citations, and is idempotent on repeated calls. Presets return each calculation's
individual available/insufficient status rather than concealing missing inputs.
CSV is generated from validated JSON at download time and includes source IDs,
document IDs, chunk IDs, page numbers, fiscal-period fields, original reported
values, normalized values, currency-resolution evidence, statement/record roles,
and evidence references where available.

## Frontend integration

`frontend/lib/api.js` is the central API client. Research Chat passes the
optional selected-report scope, renders a financial result card only for a
persisted dataset, and exposes Open in Financial Analysis and Download CSV.
History reloads saved analysis through the conversation endpoint. The Analysis
page lists saved datasets, loads a selected dataset from
`/analysis?dataset_id=<id>`, and provides overview, growth, profitability,
liquidity, cash-flow, and all-record views. It displays reported and normalized
values, evidence-linked observations, source pages, calculation availability,
presets, and on-demand table expansion. Chart series are made directly from the
selected dataset; missing values are not synthesized.

## Local setup, testing and known limitations

Configure `DATABASE_URL`, `GEMINI_API_KEY`, and `GEMINI_MODEL` in the root
`.env`; keep credentials server-side. The current example model is
`gemini-3.5-flash-lite`.

Windows PowerShell, from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

In another terminal:

```powershell
Set-Location frontend
npm install
npm run dev
```

Open `http://127.0.0.1:3000`; FastAPI docs are at
`http://127.0.0.1:8000/docs`.

Run backend tests/build checks:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m compileall -q app tests
Set-Location frontend
npm run build
```

Unit and service tests use synthetic facts and mock model responses. A live
Gemini integration test depends on network/model availability and valid quota;
it is separate from deterministic automated tests. Financial extraction quality
depends on the report exposing readable tables/text. Ambiguous or poorly
extracted tables are surfaced as warnings/insufficient evidence rather than
being estimated. PostgreSQL with pgvector remains required for application RAG;
the financial dataset uses that same database.
