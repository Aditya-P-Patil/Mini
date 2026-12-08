# FolioAI Financial Research Assistant

FolioAI is an evidence-backed financial research workspace. The existing
FastAPI application remains the source of truth for PDF extraction, chunking,
Gemini embeddings, pgvector retrieval, RAG answers, and structured financial
analysis. A separate Next.js App Router frontend provides the research UI.

## Repository structure

```text
Mini/
├── app/                         # FastAPI backend (preserved layout)
│   ├── main.py
│   ├── models.py
│   ├── services/
│   └── financial_intelligence/
├── frontend/                    # Independently deployable Next.js app
│   ├── app/
│   ├── components/
│   └── lib/api.js
├── data/
├── sample_reports/
└── tests/
```

The backend was not moved into `backend/`: keeping its current import paths
avoids breaking the working application and test suite.

## Environment

Create a root `.env` from [.env.example](./.env.example):

```dotenv
DATABASE_URL=postgresql+psycopg://user:password@host:5432/postgres
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3.5-flash-lite
FRONTEND_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
```

Create `frontend/.env.local` from [frontend/.env.example](./frontend/.env.example):

```dotenv
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000
```

Never put `DATABASE_URL` or `GEMINI_API_KEY` in the frontend environment.

### Supabase setup

This project uses Supabase as a PostgreSQL provider through `DATABASE_URL`;
it does not use the Supabase browser client or REST API. The Supabase project
URL by itself is not a database connection string and should not be placed in
`NEXT_PUBLIC_API_BASE_URL`. In the Supabase dashboard, copy the PostgreSQL
connection string from **Connect → ORMs → SQLAlchemy**, then set it as
`DATABASE_URL` in the root `.env`. Keep the password encoded if it contains
special URL characters.

No Supabase service-role key is required for the current database-only setup.

## Run locally

### One-command development startup

From macOS/Linux, the shared script stops only the services listening on the
project ports, then starts FastAPI and Next.js together:

```bash
chmod +x scripts/dev.sh
./scripts/dev.sh restart
```

Useful commands:

```bash
./scripts/dev.sh status
./scripts/dev.sh logs
./scripts/dev.sh stop
```

To kill both development services listening on ports 8000 and 3000:

```bash
./scripts/dev.sh kill
```

The script uses `.venv/bin/python`, port `8000` for FastAPI, and port `3000`
for Next.js. Override ports when needed:

```bash
BACKEND_PORT=8001 FRONTEND_PORT=3001 ./scripts/dev.sh restart
```

### Windows PowerShell — backend

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### Windows PowerShell — frontend

```powershell
cd frontend
Copy-Item .env.example .env.local
npm install
npm run dev
```

Open `http://localhost:3000`. API documentation is available at
`http://127.0.0.1:8000/docs`.

## Data workflow

PDF upload intentionally does not claim that a document is searchable. The
frontend executes the real sequence:

1. `POST /documents/upload` extracts and stores PDF pages.
2. `POST /documents/{document_id}/chunk` creates text chunks.
3. `POST /documents/{document_id}/embed` generates Gemini embeddings for every
   pending chunk in bounded batches and saves them to pgvector. A document is
   only marked ready when every chunk has an embedding; if a provider quota
   interrupts processing, the same endpoint can be retried safely.
4. `POST /rag/ask` retrieves embedded chunks and generates a cited answer.

Financial questions continue through the same retrieved-document evidence. Gemini
classifies intent and extracts JSON facts tied to retrieved passages. The backend
validates each excerpt, metric, value, period, unit, currency, and source, then
uses the allowlisted Python calculation registry. Repeated questions can reuse
verified financial facts, and clear statement tables can be parsed from stored
PDF page text without repeating upload or embedding work. Gemini explains
calculated results without performing arithmetic. Validated datasets are saved
with their originating conversation in `financial_analysis_datasets`, so they
survive refreshes and server restarts. General questions return the normal RAG
answer and no financial dataset.

The analysis workspace no longer reads the S&P 500 CSV. The file may remain in
`data/` as a reference, but no production code loads it. Values that lack
evidence, compatible periods, or explicit currencies are excluded or flagged;
the system does not use external financial APIs or fill gaps with sample data.

Financial dataset API:

- `GET /financial/datasets` lists saved datasets.
- `GET /financial/datasets/{dataset_id}` returns records, calculations, and provenance.
- `GET /financial/calculations` lists supported calculations.
- `GET /financial/datasets/{dataset_id}/availability` reports calculations with compatible inputs.
- `GET /financial/datasets/{dataset_id}/csv` exports validated records and sources.
- `POST /financial/datasets/{dataset_id}/analyze` runs another supported deterministic calculation.
- `POST /financial/datasets/{dataset_id}/expand` searches stored report pages for additional clear facts.
- `POST /financial/datasets/{dataset_id}/analyze/preset` runs a grouped analysis and reports partial availability.
- `POST /rag/ask` optionally accepts `document_ids` to restrict retrieval to selected reports.

The embedding step requires `GEMINI_API_KEY`. Existing documents can be
chunked and embedded from the API documentation if they were uploaded before
this integration.

## API additions

- `POST /documents/{document_id}/embed` embeds pending chunks for one document.
- `GET /conversations` returns persisted RAG conversations.
- `POST /rag/ask` now stores the returned question and answer in the
  `conversations` table, returns `conversation_id`, and attaches financial
  analysis only when verified financial records were extracted.

The application still uses SQLAlchemy `create_all` on startup, consistent with
the existing project. It does not drop, reset, or migrate existing tables
destructively. For production, introduce a versioned migration tool before
changing schema further.

## Verification

From the repository root:

```powershell
python -m compileall app
python -m pytest -q
```

Focused financial tests include synthetic structured facts; they do not depend
on the sample CSV. Live Gemini checks require valid `GEMINI_API_KEY`, an
available configured model, and access to a PostgreSQL database with pgvector.

From `frontend/`:

```powershell
npm install
npm run build
```

## 21st.dev and shadcn UI tooling

The frontend is configured for the shadcn component workflow used by 21st.dev:

- `frontend/components.json` defines the JavaScript, Tailwind, Radix, and
  Lucide setup.
- `frontend/jsconfig.json` provides the `@/*` import alias.
- `frontend/lib/utils.js` provides the standard `cn()` utility.
- The shadcn utility dependencies are installed in `frontend/package.json`.

The shadcn CLI is used through `npx`, so a separate global CLI install is not
required:

```powershell
cd frontend
npx shadcn@latest info
npx shadcn@latest add "<21st-registry-url>"
```

21st catalog searches and component metadata were verified against the
configured `21st` MCP server. The retrieved financial-dashboard reference was
used for interaction and information-density direction, while the existing
FolioAI UI was kept data-driven and JavaScript-compatible. Paid registry code
was not blindly copied into the app; components should be added individually
after checking their dependencies and compatibility with the current
architecture.

The live PDF/RAG flow additionally requires a reachable PostgreSQL database,
the pgvector extension, a Gemini key, and a document containing extractable
text. Deployment platforms with ephemeral disks should use durable object
storage for uploaded PDFs; this implementation currently stores extracted
content in PostgreSQL and does not claim durable original-file storage.
