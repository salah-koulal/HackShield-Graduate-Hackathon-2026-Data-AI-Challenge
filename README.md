# VeriClaim — AI Insurance Claim Assessment

VeriClaim is an end-to-end prototype that turns a synthetic motor-insurance claim
into an explainable, traceable assessment. It validates the submitted form,
extracts evidence from documents/images, retrieves the relevant policy clauses,
scores fraud and consistency risks, writes a contract-compliant `EvidenceStore`,
and produces a decision or routes the claim to human review.

The project was built for the VeriClaim hackathon from the supplied starter kit
(see [BRIEF.md](BRIEF.md), [ARCHITECTURE.md](ARCHITECTURE.md) and
[contracts/evidence-store.schema.json](contracts/evidence-store.schema.json)).

## What the solution does

- Accepts a claim through a FastAPI endpoint and a Next.js web form.
- Stores claim documents and runs the analysis pipeline in the background.
- Parses the structured form and PDF/TXT repair estimates.
- Detects document/extraction problems without inventing missing values.
- Runs optional image analysis through the vision module.
- Indexes the synthetic policy contract and retrieves relevant clauses.
- Builds the official `EvidenceStore` contract with evidence IDs and citations.
- Computes deterministic fraud and cross-modal consistency signals.
- Produces one of four outcomes: `covered`, `not_covered`, `manual_review`, or
  `fraud_review`.
- Persists every assessment and the decision history in SQLite (PostgreSQL is
  supported by configuration).
- Exposes status, extracted evidence, risk indicators and the decision to the
  frontend.

## Architecture and workflow

```text
Browser (Next.js)
      |
      v
POST /api/claims  ──> SQLite claim + uploaded files
      |
      v
Background orchestrator (backend/core/orchestrator.py)
      |
      +--> Form parser ───────────────┐
      +--> PDF/TXT repair parser ─────┤
      +--> Vision / image module ─────┤
      +--> RAG policy retrieval ──────┤
      |                               v
      |                        EvidenceStore builder
      |                               |
      |                               v
      |                  Fraud rules + consistency checks
      |                               |
      |                               v
      |                     Deterministic decision engine
      |                               |
      v                               v
AnalysisResult + DecisionHistory   GET /api/claims/{id}/assessment
                                          |
                                          v
                                   Assessment UI
```

The coordinator is deterministic Python. External services are optional; the
default configuration runs fully locally.

## Technology stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2, Pydantic 2, Alembic, SQLite.
- **Parsing:** PyMuPDF, pypdf, Pillow.
- **Retrieval:** local policy index with deterministic hashing embeddings as a
  fallback when `sentence-transformers` is not installed.
- **Vision:** optional Transformers/torch model (`make install-vision`).
- **Frontend:** Next.js 15, React 19, TypeScript, Tailwind CSS, Vitest.
- **Tooling:** `uv` for Python, npm for frontend, Makefile for common tasks.

## Repository layout

```text
backend/                 FastAPI API, database, pipeline, fraud and RAG modules
backend/core/            Orchestrator, decision engine, EvidenceStore contract
backend/api/             Claim endpoints and background analysis service
backend/parsing/         Form and PDF/TXT extraction
backend/vision/          Optional image analysis module
backend/rag/             Policy indexing, retrieval and reasoning
backend/fraud/           Fraud rules, consistency checks and risk aggregation
backend/scripts/         Reproducible synthetic-case runner
frontend/                Next.js claim intake and assessment UI
contracts/               Official JSON contract (do not edit)
data/sample-claim/       Synthetic demo claim
data/synthetic-dataset/  Four labelled synthetic cases, policies and contract
results/                 Recorded synthetic-case results
pdf.txt                  Report requirements to submit with the project
REPORT.html              Editable source of the submitted PDF report
VeriClaim_Report.pdf     Final PDF report with team placeholders
```

## Prerequisites

- Python 3.12+
- [`uv`](https://docs.astral.sh/uv/)
- Node.js 20+ and npm
- GNU Make

## Quick start

From the repository root:

```bash
make install       # installs backend (uv) and frontend dependencies
make backend       # http://127.0.0.1:8000
make frontend      # http://localhost:3000 (in a second terminal)
```

Open <http://localhost:3000>. The backend creates the SQLite schema and seeds the
demo user, demo policies and synthetic policies on first start.

Useful targets:

```bash
make help
make test-synthetic   # run the four supplied synthetic cases (backend running)
make install-rag      # optional sentence-transformers/LangChain extras
make install-vision   # optional torch/transformers image-analysis extras
make clean            # remove build/test caches
```

### Manual commands (without Make)

```bash
# Backend
cd backend
uv sync
PYTHONPATH=..:. .venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000

# Frontend (second terminal)
cd frontend
npm install
npm run dev
```

Backend configuration lives in `backend/.env` (created from the example by
`make install`). The default is `DATABASE_URL=sqlite:///./insurance.db`.
Frontend configuration lives in `frontend/.env.local`, created from
`frontend/.env.example`. Optional RAG LLM settings are documented in the root
`.env.example`; the pipeline runs without them using deterministic fallbacks.

## Demo data

| Item | UUID / value |
| --- | --- |
| Demo user | `97cc5e23-e576-4ce0-8fa0-89d51f4399c9` |
| Auto policy `POL-AUTO-001` | `92c53e7b-6015-473c-9e29-adebe6891509` |
| Health policy `POL-HEALTH-001` | `1d575c49-f1cb-4447-9c46-02e0167e6611` |
| Synthetic policy `POL-SYN-AUTO-001` | `5e05c716-85c3-52bc-8ee3-56e50d6475c9` |
| Synthetic policy `POL-SYN-AUTO-002` | `7bb4cc70-334c-5530-a014-3bf8e9d22985` |
| Synthetic policy `POL-SYN-AUTO-003` | `f990982c-c192-50d9-a934-20a4138b25a5` |
| Synthetic policy `POL-SYN-AUTO-004` | `b7a38e86-a4e6-5e46-9864-e2f101f65f9e` |

The frontend pre-fills the auto and health policies. Synthetic policies are
available through the API and are used by the test runner.

## Supplied synthetic test cases

The evaluation kit defines four cases in `data/synthetic-dataset/`. The runner
converts the supplied SVG illustration and TXT estimate into API-supported PNG
and PDF files in a temporary directory, submits each case through
`POST /api/claims`, and polls until the assessment completes.

```bash
make backend           # terminal 1
make test-synthetic    # terminal 2
```

The machine-readable results are written to
[`results/synthetic-test-results.json`](results/synthetic-test-results.json).

### Results (obtained on the final run)

| Case | Scenario | Expected decision / route / risk | Actual decision / route / risk | Required citations | Result |
| --- | --- | --- | --- | --- | --- |
| `CLM-SYN-001` | Covered collision, complete evidence | `covered` / automatic / low | `covered` / automatic / low | `C-01`, `C-05` | PASS |
| `CLM-SYN-002` | Covered collision, missing repair evidence | undetermined / human review / unknown | `manual_review` / human review / unknown | `C-03` | PASS |
| `CLM-SYN-003` | Timing and amount inconsistencies | undetermined / fraud review / high | `fraud_review` / fraud review / high | `C-01`, `C-04` | PASS |
| `CLM-SYN-004` | Excluded mechanical damage | `not_covered` / automatic / low | `not_covered` / automatic / low | `C-02` | PASS |

Recorded summary:

- **Decision/route/risk/citation checks:** 4/4 cases passed.
- **Decision accuracy on the four labelled cases:** 100%.
- **Human-review rate:** 50% (one human review, one fraud review).
- **Fraud routing:** the single labelled fraud case was routed to
  `fraud_review` (recall 1.0; no false fraud routes on the other three cases).
- **Mean processing time:** ~0.27 s per claim on the local test machine
  (first-run model downloads excluded; no external API calls).
- **Estimated external cost:** €0 per claim with the local configuration.

The runner adds a deliberate missing-evidence perturbation in `CLM-SYN-002`
(no repair estimate), which exercises the human-review path instead of inventing
a conclusion.

## Other verification

```bash
cd frontend
npm run lint        # passes
npm run typecheck   # passes
npm test            # 18/18 tests pass
npm run build       # production build passes

cd ../backend
uv run pytest -q    # 5/5 decision/risk regression tests pass
```

Backend health and the four synthetic API scenarios were also verified. The
frontend depends on `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`).

## EvidenceStore and traceability

- The official contract is
  [`contracts/evidence-store.schema.json`](contracts/evidence-store.schema.json).
- Every evidence item has a stable `evidence_id`, a source type, a source
  reference, a claim text and a confidence.
- Contract evidence stores the retrieved clause ID, so a decision citation
  (`C-01`, `C-02`, etc.) can be resolved to an evidence item in the stored
  `EvidenceStore`.
- The decision engine only receives structured evidence, never raw files.
- Decision history is persisted with the decision, confidence and explanation.

## Limitations and known behavior

- **Vision is optional.** The torch/transformers weights are not downloaded by
  default. Without them, image claims still complete but contain an explicit
  `extraction_failed` issue; the system does not fabricate visual findings.
- **No external LLM is configured.** RAG therefore returns `manual_review` for
  its policy-analysis status and retrieves the relevant clauses; the deterministic
  decision engine still applies the retrieved clauses and extracted evidence.
- **Retrieval fallback.** Without `sentence-transformers`, retrieval uses
  deterministic hashing embeddings and its quality is lower.
- **Policy coverage.** The indexed contract is the synthetic auto policy. Health
  policies are accepted but routed to human review because no health contract is
  indexed.
- **File formats.** The API accepts PDF/JPG/JPEG/PNG. The supplied SVG/TXT
  synthetic attachments are converted by the test runner; they are not accepted
  as uploads directly.
- **Conservative routing.** A clearly excluded mechanical claim is denied before
  fraud escalation. `CLM-SYN-004` has a high internal contradiction score but is
  correctly routed to `not_covered` with low risk because the exclusion applies.
- **SQLite/local deployment.** This is a hackathon prototype, not a production
  insurance decision system. Thresholds and confidence values are deterministic
  and should be recalibrated on a larger labelled set.

## Datasets and licences

- Only the supplied synthetic data is used for the recorded results.
- `data/sample-claim/` and `data/synthetic-dataset/` are synthetic and contain no
  personal data.
- VehiDE/CarDD links are documented in [DATASETS.md](DATASETS.md); the images are
  not redistributed in this repository.
- No API keys, secrets or real customer data are committed.

## Report

`VeriClaim_Report.pdf` is the submission-ready report for team Peer2Peer, built
from [REPORT.html](REPORT.html). It lists the two team members; email addresses
are intentionally omitted. `pdf.txt` lists the required report contents;
implementation details, the test protocol and measured results are also
summarised in this README and in `results/synthetic-test-results.json`.
