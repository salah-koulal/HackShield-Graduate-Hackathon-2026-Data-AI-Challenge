# Insurance Claim Assessment — Backend

FastAPI backend for the insurance claim assessment application. It implements
claim intake, local document storage, claim status management and the REST API
consumed by the Next.js frontend.

AI modules (OCR, Computer Vision, Form Parsing) are **not** implemented yet.
The RAG module lives in `rag/` and can be called by the future orchestrator.
The database is designed so all modules can write results later without
changing the API contract.

## Stack

- Python 3.12
- FastAPI + Pydantic v2
- PostgreSQL + SQLAlchemy 2.0 (SQLite fallback for local development)
- Alembic migrations
- Local file storage (`uploads/`)
- Dependency and venv management with [uv](https://docs.astral.sh/uv/)

## Project layout

```text
backend/
├── main.py                     FastAPI app, CORS, error handlers, /docs
├── config.py                   Environment settings
├── api/
│   ├── claims.py               Claim endpoints
│   ├── dependencies.py         Database session dependency
│   ├── schemas.py              Request/response models
│   └── services/
│       ├── claim_service.py    Claim business logic
│       └── file_service.py     Upload validation and storage
├── database/
│   ├── connection.py           Engine and session factory
│   ├── base.py                 Declarative base and shared column types
│   ├── seed.py                 Demo user/policies for local development
│   └── models/                 SQLAlchemy models (Users, Policies, Claims,
│                               Documents, AnalysisResults, DecisionHistory)
├── rag/                        Retrieval-augmented policy analysis module
├── uploads/                    Uploaded documents (git-ignored)
├── alembic/                    Migrations
├── tests/                      pytest suite
├── pyproject.toml              Project metadata and dependencies
├── uv.lock                     Locked dependency versions
├── .env.example
├── alembic.ini
└── README.md
```

## 1. Install

Install uv if it is not already available:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Then install the project and its dependencies (uv creates `.venv` and installs
the `dev` dependency group by default):

```bash
cd backend
uv sync
```

`uv run <command>` executes inside the managed virtual environment, so no manual
`source .venv/bin/activate` is required.

Create the environment file:

```bash
cp .env.example .env
```

`.env` is git-ignored; each developer keeps their own. For a **local SQLite**
run (no server), set:

```dotenv
DATABASE_URL=sqlite:///./insurance.db
FRONTEND_URL=http://localhost:3000
UPLOAD_DIR=uploads
MAX_FILE_SIZE_MB=20
```

For **PostgreSQL**, instead use the URL from `.env.example`:

```dotenv
DATABASE_URL=postgresql+psycopg://postgres:password@localhost:5432/insurance_db
FRONTEND_URL=http://localhost:3000
UPLOAD_DIR=uploads
MAX_FILE_SIZE_MB=20
```

## 2. Database

### Option A — SQLite (default, no server required)

Leave `DATABASE_URL=sqlite:///./insurance.db` in `.env`. The file
`backend/insurance.db` is created automatically by the migration. This is the
fastest way to run and test the backend locally.

### Option B — PostgreSQL (production)

Start PostgreSQL with Docker:

```bash
docker run --name insurance-postgres \
  -e POSTGRES_PASSWORD=password \
  -e POSTGRES_DB=insurance_db \
  -p 5432:5432 \
  -d postgres:16
```

Or use a local installation and create the database:

```bash
createdb insurance_db
```

Then set the PostgreSQL URL in `.env`:

```dotenv
DATABASE_URL=postgresql+psycopg://postgres:password@localhost:5432/insurance_db
```

The same Alembic migration works for both engines; JSONB is used automatically
on PostgreSQL.

## 3. Run migrations

```bash
cd backend
uv run alembic upgrade head
```

This creates all six tables: `users`, `policies`, `claims`, `documents`,
`analysis_results`, `decision_history`.

To roll back the initial migration:

```bash
uv run alembic downgrade base
```

## 4. Seed demo data (optional but needed for manual testing)

`POST /api/claims` requires an existing `user_id` and `policy_id`. The seed
script creates one demo user and two policies and prints their IDs:

```bash
uv run python -m database.seed
```

Example output:

```text
User ID: 6f1c2c1e-...
Policy: POL-AUTO-001 (id=..., type=auto)
Policy: POL-HEALTH-001 (id=..., type=health)
```

Store those IDs for the curl examples below.

## 5. Run the API

```bash
cd backend
uv run uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

- API base URL: <http://localhost:8000>
- Swagger UI: <http://localhost:8000/docs>
- OpenAPI JSON: <http://localhost:8000/openapi.json>
- Health check: `GET /health`

CORS is enabled for `FRONTEND_URL` (default `http://localhost:3000`).

## API

### 1. Create a claim

`POST /api/claims` — `multipart/form-data` — returns **202 Accepted**.

| Field       | Type                     |
| ----------- | ------------------------ |
| user_id     | string (UUID)            |
| claim_type  | string                   |
| description | string                   |
| policy_id   | string (UUID)            |
| files       | PDF / JPG / JPEG / PNG (0 or more) |

Response:

```json
{
  "claim_id": "CLM-001",
  "status": "processing",
  "message": "Claim submitted successfully"
}
```

### 2. Get processing status

`GET /api/claims/{claim_id}/status`

```json
{
  "claim_id": "CLM-001",
  "status": "processing",
  "progress": 10,
  "current_step": "Claim Submitted"
}
```

Statuses: `pending`, `processing`, `completed`, `failed`.

### 3. Get assessment

`GET /api/claims/{claim_id}/assessment`

When no analysis has been stored yet:

```json
{
  "claim_id": "CLM-001",
  "status": "processing",
  "extracted_data": {},
  "risk_indicators": [],
  "assessment": {
    "decision": "manual_review",
    "confidence": null,
    "reason": "Assessment is not yet available"
  }
}
```

No AI result is fabricated. Once AI modules (or a reviewer) insert rows into
`analysis_results` and `decision_history`, this endpoint returns the stored
values.

### 4. List claims (dashboard)

`GET /api/claims`

Optional query parameters:

- `user_id` — filter by user UUID
- `status` — one of `pending`, `processing`, `completed`, `failed`
- `skip` — pagination offset, default `0`
- `limit` — page size, default `50`, max `200`

```json
{
  "claims": [
    {
      "claim_id": "CLM-001",
      "claim_type": "auto",
      "status": "completed",
      "decision": "approve",
      "created_at": "2026-12-09"
    }
  ],
  "total": 1,
  "skip": 0,
  "limit": 50
}
```

`decision` is `null` until a `decision_history` row exists for the claim.

## curl examples

Set the IDs printed by the seed script:

```bash
export USER_ID="<user-id-from-seed>"
export POLICY_ID="<policy-id-from-seed>"
export BASE_URL="http://localhost:8000"
```

Create a claim with two files:

```bash
curl -X POST "$BASE_URL/api/claims" \
  -H "Accept: application/json" \
  -F "user_id=$USER_ID" \
  -F "policy_id=$POLICY_ID" \
  -F "claim_type=auto" \
  -F "description=Front bumper damaged in a parking lot" \
  -F "files=@/path/to/invoice.pdf;type=application/pdf" \
  -F "files=@/path/to/photo.jpg;type=image/jpeg"
```

Get status:

```bash
curl "$BASE_URL/api/claims/CLM-001/status"
```

Get assessment:

```bash
curl "$BASE_URL/api/claims/CLM-001/assessment"
```

List claims with filters and pagination:

```bash
curl "$BASE_URL/api/claims?user_id=$USER_ID&status=processing&skip=0&limit=20"
```

## File management rules

- Allowed extensions: `.pdf`, `.jpg`, `.jpeg`, `.png`.
- Content type must match the extension (`application/pdf`, `image/jpeg`, `image/png`).
- Maximum size per file: `MAX_FILE_SIZE_MB` (default 20 MB).
- Multiple files per claim are supported.
- Stored filenames are random UUIDs; the original name is kept only as metadata.
- Directory components are stripped from uploaded names and the resolved path is
  forced to stay inside `UPLOAD_DIR`, preventing path traversal.
- If validation or persistence fails, already-saved files are deleted.

## Error format

All errors are JSON:

```json
{ "detail": "Claim 'CLM-999' not found" }
```

Validation errors include a `message` and a `detail` array. Status codes used:

- `202` claim accepted
- `400` invalid UUID, empty field, policy/user mismatch, invalid status filter
- `404` user, policy or claim not found
- `413` file too large
- `415` unsupported file extension or content type
- `422` missing/invalid form fields
- `500` unexpected server error

## Tests

The test suite uses an in-memory SQLite database and a temporary upload folder,
so no PostgreSQL instance is required:

```bash
cd backend
uv run pytest -q
```

Covered: all four endpoints, UUID validation, missing user/policy, policy
ownership, status retrieval, assessment fallback and stored results, filtering,
pagination, multiple uploads, extension/content-type/size validation, empty
files, and path-traversal protection.

## Frontend integration (Next.js)

Base URL: `http://localhost:8000`.

Create a claim with `FormData`:

```ts
const form = new FormData();
form.append("user_id", userId);
form.append("policy_id", policyId);
form.append("claim_type", "auto");
form.append("description", description);
files.forEach((file) => form.append("files", file));

const res = await fetch("http://localhost:8000/api/claims", {
  method: "POST",
  body: form,
});
const { claim_id } = await res.json();
```

Poll status until `completed` or `failed`:

```ts
const status = await fetch(
  `http://localhost:8000/api/claims/${claim_id}/status`
).then((r) => r.json());
```

Then load the assessment, or render the dashboard:

```ts
const assessment = await fetch(
  `http://localhost:8000/api/claims/${claim_id}/assessment`
).then((r) => r.json());

const dashboard = await fetch(
  `http://localhost:8000/api/claims?user_id=${userId}&limit=20`
).then((r) => r.json());
```

Do not send a `Content-Type` header manually when using `FormData`; the browser
sets the multipart boundary automatically.

## Future AI integration

Nothing in the API needs to change when the AI modules arrive. A processing
worker can:

1. Read claim documents from the paths stored in `documents`.
2. Insert one `analysis_results` row per module (`module_name` = `ocr`, `rag`,
   `computer_vision`, `form_parsing`) with `extracted_data` / `result` JSONB.
3. Insert a `decision_history` row with `decision`, `confidence` and `reason`.
4. Update `claims.status`, `claims.progress` and `claims.current_step`.

The assessment endpoint already aggregates `analysis_results.extracted_data`
and exposes the latest decision. `risk_indicators` is read from
`analysis_results.result["risk_indicators"]` when present.

## Troubleshooting

- `psycopg.OperationalError: connection refused`: PostgreSQL is not running.
  Either start it, or switch `DATABASE_URL` to `sqlite:///./insurance.db`.
- `relation "..." does not exist` / `no such table`: run `uv run alembic upgrade head`.
- `User not found` on claim creation: run the seed script or insert a user/policy.
- CORS errors: make sure `FRONTEND_URL` matches the frontend origin exactly.
- To reset a local SQLite database: delete `insurance.db` and re-run the migration
  and seed commands.
