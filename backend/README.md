# VeriClaim — Backend

FastAPI backend for the integrated VeriClaim claim-assessment prototype. It
handles claim intake, local file storage, background analysis, the EvidenceStore
contract, policy retrieval, fraud/consistency scoring, decision history and the
REST API consumed by the Next.js frontend.

See the repository [README](../README.md) for the full installation, demo data
and synthetic-test results.

## Run

From the repository root (recommended):

```bash
make install
make backend
```

Or directly:

```bash
cd backend
uv sync
PYTHONPATH=..:. .venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000
```

The app creates the SQLite schema and seeds the demo/synthetic policies on
startup. Configuration is read from `backend/.env` (SQLite by default; PostgreSQL
is supported through `DATABASE_URL`).

- API base URL: <http://localhost:8000>
- Swagger UI: <http://localhost:8000/docs>
- Health check: `GET /health`

## Pipeline

```text
POST /api/claims
  -> validate and store form/files
  -> background task (api/services/analysis_service.py)
     -> core/orchestrator.py
        -> parsing/form_parser.py + parsing/pdf_parser.py
        -> vision/detector.py (optional torch weights)
        -> rag/ (policy indexing + clause retrieval)
        -> core/evidence_store.py (official EvidenceStore contract)
        -> fraud/ (rules + consistency + risk aggregation)
        -> core/decision.py (covered / not_covered / manual_review / fraud_review)
     -> persist AnalysisResult + DecisionHistory
  -> poll GET /api/claims/{claim_id}/status
  -> read GET /api/claims/{claim_id}/assessment
```

The decision engine only receives structured evidence, never raw files. If an
optional model is unavailable, the pipeline records an explicit extraction issue
instead of inventing a result.

## Layout

```text
main.py                     FastAPI app, CORS, lifespan seeding
config.py                   Environment settings
api/                        Endpoints, schemas, services and background analysis
core/                       Orchestrator, decision engine, EvidenceStore contract
parsing/                    Form validation and PDF/TXT extraction
vision/                     Optional image analysis
rag/                        Policy indexing, retrieval and reasoning
fraud/                      Fraud rules, consistency checks and scoring
database/                   SQLAlchemy models, sessions, seed data
alembic/                    Migrations
scripts/                    Reproducible synthetic-case runner
uploads/                    Runtime uploads (git-ignored)
```

## Tests and verification

The backend was verified end-to-end through the HTTP API using the four supplied
synthetic cases. With a running backend:

```bash
make test-synthetic
```

Results are written to
`../results/synthetic-test-results.json`; the README records the summary table.

## API summary

| Endpoint | Purpose |
| --- | --- |
| `POST /api/claims` | Create a claim (`multipart/form-data`) |
| `GET /api/claims` | List claims for a user |
| `GET /api/claims/{claim_id}/status` | Poll progress |
| `GET /api/claims/{claim_id}/assessment` | Read evidence, risk indicators and decision |

Accepted upload types: PDF, JPG, JPEG, PNG. Maximum size: 20 MB per file.
