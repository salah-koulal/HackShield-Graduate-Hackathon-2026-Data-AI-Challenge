# VeriClaim RAG Module

This module implements Part 4 of VeriClaim: insurance policy indexing,
retrieval and LLM-based policy reasoning. It is self-contained and exposes a
small facade (`RAGModule`) that the backend orchestrator can call without
touching the other VeriClaim modules.

```text
Policy PDF / TXT / MD
        |
        v
  indexer.py  -> load -> split into clause-aware chunks -> embed -> pgvector
        |
        v
  retriever.py -> claim + questions -> semantic search + lexical search -> fusion
        |
        v
  reasoner.py -> retrieved clauses + claim -> LLM -> validated JSON assessment
        |
        v
  Backend Orchestrator
```

## Files

| File | Purpose |
| --- | --- |
| `indexer.py` | Document loading, chunking, embeddings, PostgreSQL/pgvector storage, local SQLite fallback. |
| `retriever.py` | Claim input model, query construction, hybrid semantic + lexical search, fusion, coverage/exclusion classification. |
| `reasoner.py` | LLM policy analysis, citation validation, safe manual-review fallback. |
| `__init__.py` | `RAGModule` facade and package exports. |
| `backend/pyproject.toml` | uv project configuration; RAG dependencies are in the `rag` optional extra. |

## What It Does

### 1. Indexing (`indexer.py`)

1. Loads a policy document:
   - PDF pages with `pypdf`
   - TXT files
   - Markdown policy files such as `data/synthetic-dataset/contracts/*.md`
2. Splits the text into clause-aware chunks. Markdown headings and lines such as
   `Clause C-01` are used to preserve the clause identifier. LangChain's
   `RecursiveCharacterTextSplitter` is used when installed; otherwise a
   deterministic fallback chunker is used.
3. Generates embeddings with Sentence Transformers
   (`sentence-transformers/all-MiniLM-L6-v2` by default).
4. Stores each chunk, embedding and metadata in PostgreSQL with pgvector:
   - `policy_id`
   - `document_id`
   - `document_name`, `source_path`
   - `page_number`, `chunk_index`
   - `clause_id`, `section`
   - `category` (`coverage`, `exclusion`, `condition`, `deductible`, `fraud`, `general`)
   - similarity-ready `embedding`
5. Re-indexing a document replaces that document's previous chunks, so stale
   clauses are not left behind.

The module creates its own table, `rag_policy_chunks` by default. It does not
modify the backend's SQLAlchemy models or migrations.

### 2. Retrieval (`retriever.py`)

The retriever accepts a claim like:

```json
{
  "claim_id": "CLM-001",
  "policy_id": "POL-001",
  "claim_type": "health",
  "extracted_information": {
    "claim_amount": 5000,
    "incident_date": "2026-12-01"
  },
  "questions": [
    "Is this treatment covered?",
    "Are there applicable exclusions?"
  ]
}
```

The retriever runs **hybrid retrieval**: semantic vector search plus lexical
keyword search, followed by score fusion. This is more robust than either method
alone because semantic search captures meaning while lexical search preserves
exact insurance terms, clause IDs, dates and amounts.

It builds complementary semantic queries for:

- coverage conditions, eligibility, waiting periods and deductibles;
- exclusions, limitations and exceptions.

Each semantic query is embedded with the same model used during indexing and
searched in pgvector using cosine similarity. In parallel, a concise lexical
query is built from the claim type, questions and extracted fields:

- PostgreSQL uses built-in full-text search (`to_tsvector` / `to_tsquery`) with
  a GIN index and `ts_rank_cd`;
- the SQLite fallback uses an in-process BM25 scorer.

The module retrieves a larger candidate set from both methods, removes
duplicates, then fuses the ranked lists:

- **RRF (default)**: Reciprocal Rank Fusion combines ranks instead of raw scores.
  It is robust when cosine and BM25 scores have different scales.
- **Weighted**: min-max normalized semantic and lexical scores are combined with
  `alpha * semantic + (1 - alpha) * l   exical`.

The final clauses include:

- `chunk_id` and `clause_id`
- a human-readable `reference` (`clause_id` when available, otherwise `chunk_id`)
- `content`
- `category`
- `similarity_score` (the final fused score in hybrid mode)
- `semantic_score`, `lexical_score` and `hybrid_score`
- `retrieval_method` (`semantic`, `lexical` or `hybrid`)
- metadata with `semantic_rank`, `lexical_rank` and `retrieval_methods`
- document, page and section metadata

`RetrievalResult` also exposes ready-to-use `exclusions`,
`coverage_conditions` and `policy_references`.

If the lexical backend is unavailable or returns no keyword matches, retrieval
falls back to semantic results and adds a warning to `RetrievalResult.warnings`.
Hybrid retrieval can be disabled with `RAG_HYBRID_ENABLED=0`.

### 3. Reasoning (`reasoner.py`)

The reasoner sends the claim and the retrieved excerpts to an LLM. The prompt
requires the model to:

- use only the provided policy excerpts;
- cite at least one retrieved reference for any `covered` or `excluded` result;
- return `manual_review` when the evidence is insufficient;
- never treat missing evidence or suspicion as proof of fraud;
- return a strict JSON object.

The output is validated before it is returned:

- citations are matched against the actual retrieved `clause_id`/`chunk_id`;
- invented citations are rejected;
- a conclusion without a valid citation is downgraded to `manual_review`;
- LLM or parsing failures return a safe `manual_review` result with the
  retrieved evidence and an explanatory fallback reason.

The analysis result has this shape:

```json
{
  "claim_id": "CLM-001",
  "policy_id": "POL-001",
  "relevant_clauses": [
    {
      "reference": "C-01",
      "clause_id": "C-01",
      "chunk_id": "63f3dd26d700d3e7585ab7416f5813a4",
      "category": "coverage",
      "content": "Clause C-01 - Collision damage ...",
      "similarity_score": 0.99,
      "semantic_score": 0.82,
      "lexical_score": 3.94,
      "hybrid_score": 0.99,
      "retrieval_method": "hybrid",
      "document_name": "auto-policy-synthetic.md",
      "page_number": 1,
      "metadata": {
        "semantic_rank": 1,
        "lexical_rank": 2,
        "retrieval_methods": ["semantic", "lexical"]
      }
    }
  ],
  "coverage_status": "covered",
  "exclusions": [],
  "policy_references": ["C-01", "C-05"],
  "explanation": "Collision damage is covered by C-01. C-05 applies the policy deductible.",
  "confidence": 0.9,
  "needs_human_review": false,
  "metadata": {
    "llm_provider": "openai",
    "llm_model": "gpt-4o-mini",
    "invalid_references": [],
    "retrieved_clause_count": 8
  }
}
```

`coverage_status` is one of:

- `covered`
- `excluded`
- `manual_review`

`needs_human_review` is `true` for `manual_review`.

## Requirements and uv Setup

The backend uses [uv](https://docs.astral.sh/uv/) with
`backend/pyproject.toml`. The RAG-specific dependencies are declared in the
`rag` optional dependency extra, not in a separate requirements file.

From the `backend/` directory:

```bash
# Install the backend plus the RAG extra
uv sync --extra rag

# Run Python/tests inside the managed environment
uv run python -c "import rag; print(rag.__all__[:3])"
uv run python -m pytest
```

The `rag` extra includes:

- LangChain, `langchain-openai` and `langchain-text-splitters` (clause-aware chunking and optional LLM path)
- `sentence-transformers` (semantic embeddings)
- `pypdf` (PDF text extraction)
- `httpx` (direct LLM HTTP fallback)
- `psycopg[binary]` (already a main backend dependency, used for PostgreSQL)

`pydantic` and `psycopg[binary]` are already main dependencies of the backend.

If Sentence Transformers is unavailable and
`RAG_ALLOW_HASHING_FALLBACK` is not disabled, the module logs a warning and uses
deterministic hashing embeddings so the pipeline can still run. This fallback is
for development only and produces weaker retrieval quality.

### Lexical Retrieval: What Is Used?

Lexical retrieval is implemented **without an external BM25/model dependency**:

- **PostgreSQL (production):** native full-text search using `to_tsvector`,
  `to_tsquery` and `ts_rank_cd` with a GIN index. This is PostgreSQL's built-in
  text ranking (TF-IDF-style), not BM25.
- **SQLite (local fallback):** BM25 implemented from scratch in
  `indexer.py::_bm25_scores`, with `k1 = 1.5` and `b = 0.75`. Tokenization and
  stopword removal are also implemented locally in `lexical_terms`.
- No lexical model is downloaded or imported. Only semantic retrieval uses a
  Sentence Transformers model.

Hybrid fusion is also implemented locally: Reciprocal Rank Fusion (RRF) or
weighted normalized-score fusion in `retriever.py::_fuse_results`.

## PostgreSQL + pgvector Setup

Production storage requires PostgreSQL with the `pgvector` extension. A Docker
image that includes pgvector:

```bash
docker run --name vericlaim-pgvector \
  -e POSTGRES_PASSWORD=password \
  -e POSTGRES_DB=insurance_db \
  -p 5432:5432 \
  -d pgvector/pgvector:pg16
```

The module runs `CREATE EXTENSION IF NOT EXISTS vector` automatically and creates
the chunk table and indexes. The database user needs permission to create the
extension, or an administrator must run:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

Use the same embedding model and dimension for indexing and retrieval. If the
model changes, re-index the policies. The module detects an existing vector
dimension mismatch and reports a clear error.

### Local Development Fallback

If `DATABASE_URL` uses SQLite, or `RAG_VECTOR_STORE=sqlite`, the module stores
vectors in SQLite and performs cosine similarity in Python. This is useful for
local development and tests but is slower and is not the production backend.

```dotenv
DATABASE_URL=sqlite:///./insurance.db
RAG_VECTOR_STORE=sqlite
RAG_EMBEDDING_BACKEND=hashing
```

## Configuration

The module reads environment variables. It also loads the repository root
`.env` and `backend/.env` when present, without overriding variables that are
already set.

### RAG and database settings

| Variable | Default | Description |
| --- | --- | --- |
| `DATABASE_URL` / `RAG_DATABASE_URL` | PostgreSQL local URL | Database connection. SQLAlchemy-style PostgreSQL URLs are normalised. |
| `RAG_VECTOR_STORE` | `auto` | `auto`, `pgvector` or `sqlite`. `auto` uses SQLite for SQLite URLs and pgvector otherwise. |
| `RAG_TABLE_NAME` | `rag_policy_chunks` | Chunk table name. |
| `RAG_DB_SCHEMA` | `public` | PostgreSQL schema. |
| `RAG_SQLITE_PATH` | Derived from URL | Optional explicit SQLite file path. |
| `RAG_EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | Sentence Transformers model. |
| `RAG_EMBEDDING_DIMENSIONS` | Detected | Override only when needed; must match the model. |
| `RAG_EMBEDDING_BACKEND` | `sentence-transformers` | `sentence-transformers` or `hashing`. |
| `RAG_EMBEDDING_DEVICE` | Auto | For example `cpu` or `cuda`. |
| `RAG_ALLOW_HASHING_FALLBACK` | `true` | Set to `0` to fail instead of falling back to hashing embeddings. |
| `RAG_CHUNK_SIZE` | `800` | Chunk size in characters. |
| `RAG_CHUNK_OVERLAP` | `150` | Chunk overlap in characters. |
| `RAG_TOP_K` | `8` | Default number of retrieved clauses. |
| `RAG_MIN_SIMILARITY` | `0.0` | Minimum cosine similarity for semantic candidates. |
| `RAG_HYBRID_ENABLED` | `true` | Enable semantic + lexical hybrid retrieval. Set `0` for semantic only. |
| `RAG_HYBRID_FUSION` | `rrf` | `rrf` (Reciprocal Rank Fusion) or `weighted`. |
| `RAG_HYBRID_ALPHA` | `0.6` | Semantic weight for `weighted` fusion; lexical gets `1 - alpha`. |
| `RAG_HYBRID_RRF_K` | `60` | RRF rank constant. Larger values flatten rank differences. |
| `RAG_HYBRID_CANDIDATES` | `4` | Candidate multiplier before fusion (`top_k * multiplier` per method). |
| `RAG_HYBRID_SEMANTIC_WEIGHT` | `1.0` | Semantic weight in RRF fusion. |
| `RAG_HYBRID_LEXICAL_WEIGHT` | `1.0` | Lexical weight in RRF fusion. |
| `RAG_LEXICAL_MIN_SCORE` | `0.0` | Minimum lexical score for PostgreSQL or BM25 candidates. |
| `RAG_LEXICAL_LANGUAGE` | `english` | PostgreSQL text-search configuration; use `french` for French policies. |
| `RAG_PG_CONNECT_TIMEOUT` | `10` | PostgreSQL connection timeout in seconds. |

### LLM settings

| Variable | Default | Description |
| --- | --- | --- |
| `LLM_PROVIDER` | `openai` | `openai`, `anthropic`, `openrouter`, `ollama` or `custom`. |
| `LLM_MODEL` | Provider-dependent | Model identifier. |
| `LLM_API_KEY` | None | API key. `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` and `OPENROUTER_API_KEY` are also accepted. |
| `LLM_BASE_URL` | Provider default | Custom OpenAI-compatible, Anthropic or Ollama endpoint. |
| `LLM_TEMPERATURE` | `0.0` | Generation temperature. |
| `LLM_MAX_TOKENS` | `1200` | Maximum response tokens. |
| `LLM_TIMEOUT` | `60` | Request timeout in seconds. |

No API keys or database credentials are hardcoded in the module.

Example LLM configuration:

```dotenv
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini
LLM_API_KEY=your-key-here
```

For a local Ollama model:

```dotenv
LLM_PROVIDER=ollama
LLM_MODEL=llama3.1
LLM_BASE_URL=http://localhost:11434
```

## Usage

### Create the RAG module

```python
from rag import RAGModule, RAGSettings, LLMSettings

rag = RAGModule(
    settings=RAGSettings(
        database_url="postgresql://postgres:password@localhost:5432/insurance_db",
        vector_store="pgvector",
    ),
    llm_settings=LLMSettings.from_env(),
)
```

`RAGModule` creates its embedding service, vector store, retriever and reasoner
lazily. Creating the module does not load the embedding model or connect to the
database until an operation is performed.

### Index policy documents

Single document:

```python
result = rag.index_file(
    "data/synthetic-dataset/contracts/auto-policy-synthetic.md",
    policy_id="POL-SYN-AUTO-001",
    metadata={"product": "auto-premium"},
)
print(result.model_dump())
```

A whole directory:

```python
batch = rag.index_directory(
    "data/synthetic-dataset/contracts",
    policy_id="POL-SYN-AUTO-001",
)
print(batch.results)
print(batch.errors)
```

Raw text:

```python
rag.index_text(
    policy_text,
    policy_id="POL-HEALTH-001",
    document_name="health-policy.txt",
)
```

`policy_id` must be the same identifier used by the claim and the rest of the
backend. If the backend uses UUID policy IDs, pass `str(policy_id)`.

Indexing errors are explicit:

- `DocumentLoadError`: missing file, unsupported file type, unreadable PDF or no text.
- `EmbeddingError`: model loading or embedding failure.
- `VectorStoreError`: database, pgvector or schema failure.

### Retrieve clauses

```python
claim = {
    "claim_id": "CLM-001",
    "policy_id": "POL-001",
    "claim_type": "health",
    "extracted_information": {
        "claim_amount": 5000,
        "incident_date": "2026-12-01",
    },
    "questions": [
        "Is this treatment covered?",
        "Are there applicable exclusions?",
    ],
}

retrieval = rag.retrieve(claim)

for clause in retrieval.relevant_clauses:
    print(clause.reference, clause.category, clause.similarity_score)
    print(clause.content)

for exclusion in retrieval.exclusions:
    print("Exclusion:", exclusion.reference, exclusion.content)
```

Direct searches are also available:

```python
# Semantic only (kept for backward compatibility)
semantic_clauses = rag.retriever.semantic_search(
    policy_id="POL-001",
    query="Is physiotherapy covered after a car accident?",
    top_k=5,
)

# Lexical only (PostgreSQL full-text / SQLite BM25)
lexical_clauses = rag.retriever.lexical_search(
    policy_id="POL-001",
    query="physiotherapy car accident covered exclusion",
    top_k=5,
)

# Backward-compatible alias for semantic_search
clauses = rag.retriever.search(
    policy_id="POL-001",
    query="Is physiotherapy covered after a car accident?",
    top_k=5,
)
```

Hybrid behavior is controlled through settings:

```python
from rag import RAGModule, RAGSettings

rag = RAGModule(
    settings=RAGSettings(
        database_url="postgresql://postgres:password@localhost:5432/insurance_db",
        hybrid_enabled=True,
        hybrid_fusion="rrf",          # or "weighted"
        hybrid_alpha=0.6,             # semantic weight for weighted fusion
        hybrid_candidate_multiplier=4,
        hybrid_semantic_weight=1.0,
        hybrid_lexical_weight=1.0,
    )
)
```

If no clauses match, `retrieval.relevant_clauses` is empty and
`retrieval.warnings` explains that the policy may not be indexed or the
similarity threshold may be too high.

### Analyze a claim

```python
analysis = rag.analyze(claim)
payload = analysis.model_dump(mode="json")
```

The method returns a `PolicyAnalysisResult`. It does not raise for retrieval,
LLM or citation failures; it returns `coverage_status="manual_review"` with an
explanation and metadata instead. This lets the orchestrator route the claim to
a human without crashing the claim pipeline.

Input validation errors, such as a missing `claim_id` or `policy_id`, still raise
a Pydantic `ValidationError`.

## Integrating With the VeriClaim Backend

The RAG module is designed to be called by the Backend Orchestrator. It does not
modify claim processing, parsing, vision, fraud detection or the database models.

### 1. Reuse the backend database settings

The backend already exposes `config.settings`. Pass its `database_url` into
`RAGSettings` so RAG uses the same database:

```python
from functools import lru_cache

from config import settings
from rag import RAGSettings, RAGModule

@lru_cache(maxsize=1)
def get_rag_module() -> RAGModule:
    return RAGModule(
        settings=RAGSettings(
            database_url=settings.database_url,
            vector_store="auto",
        )
    )
```

Instantiate the module once and reuse it. The embedding model and database
connections are then reused across claims.

### 2. Index policies when they are registered

Add an ingestion step wherever policies are created or uploaded. The RAG module
only needs the policy ID and the document path:

```python
def index_policy_document(policy_id: str, document_path: str) -> None:
    rag = get_rag_module()
    rag.index_file(document_path, policy_id=policy_id)
```

If policies are stored in the backend's `policies` table, use that row's `id` as
the RAG `policy_id`. The RAG module stores its chunks separately and does not
alter the policy row.

### 3. Call the RAG module from the orchestrator

```python
def assess_claim_with_rag(claim_payload: dict) -> dict:
    rag = get_rag_module()
    analysis = rag.analyze(claim_payload)

    return {
        "claim_id": analysis.claim_id,
        "policy_id": analysis.policy_id,
        "coverage_status": analysis.coverage_status,
        "needs_human_review": analysis.needs_human_review,
        "policy_references": analysis.policy_references,
        "exclusions": analysis.exclusions,
        "explanation": analysis.explanation,
        "confidence": analysis.confidence,
        "relevant_clauses": [
            clause.model_dump(mode="json")
            for clause in analysis.relevant_clauses
        ],
        "metadata": analysis.metadata,
    }
```

Suggested routing in the orchestrator:

| RAG `coverage_status` | Suggested action |
| --- | --- |
| `covered` | Continue to the decision engine with citations and explanation. |
| `excluded` | Continue to the decision engine or deny according to the final decision policy. |
| `manual_review` | Route to human review; do not present a coverage conclusion as certain. |

The decision engine can use `policy_references` and `relevant_clauses` as the
policy evidence for its final output and for the generated decision letter.

### 4. Keep module boundaries

- RAG returns structured policy evidence and a coverage assessment.
- Fraud detection should remain responsible for fraud scoring.
- The decision engine should remain responsible for the final claim decision,
  eligible amount, routing and user-facing letter.
- The orchestrator should decide retries and human review. RAG does not run the
  claim workflow.

## Example End-to-End Flow

```python
from rag import RAGModule, RAGSettings

rag = RAGModule(
    settings=RAGSettings(
        database_url="postgresql://postgres:password@localhost:5432/insurance_db",
        vector_store="pgvector",
    )
)

# One-time policy ingestion
rag.index_file(
    "data/synthetic-dataset/contracts/auto-policy-synthetic.md",
    policy_id="POL-SYN-AUTO-001",
)

claim = {
    "claim_id": "CLM-SYN-001",
    "policy_id": "POL-SYN-AUTO-001",
    "claim_type": "auto",
    "extracted_information": {
        "claim_amount": 1850,
        "incident_type": "collision",
    },
    "questions": [
        "Is collision damage covered?",
        "Are there applicable exclusions?",
    ],
}

retrieval = rag.retrieve(claim)
print([clause.reference for clause in retrieval.relevant_clauses])

analysis = rag.analyze(claim)
print(analysis.coverage_status)
print(analysis.policy_references)
print(analysis.explanation)
```

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| No clauses retrieved | The policy is not indexed, the `policy_id` does not match, or `RAG_MIN_SIMILARITY` is too high. |
| Hybrid returns only semantic results | Lexical search is unsupported/failed or found no keyword matches. Check `RetrievalResult.warnings`. |
| Lexical results are too broad | Reduce the lexical noise by using more specific questions/fields, or switch `RAG_HYBRID_FUSION=weighted` and tune `RAG_HYBRID_ALPHA`. |
| `pgvector extension is required` | Install pgvector and run `CREATE EXTENSION vector;` as an administrator. |
| Embedding dimension mismatch | Re-index with the same model or set `RAG_EMBEDDING_DIMENSIONS` correctly. |
| `manual_review` with `fallback_reason` | No LLM is configured, the LLM failed, retrieval failed, or no policy clauses matched. Check `analysis.metadata`. |
| Weaker retrieval quality | Sentence Transformers may be missing and the hashing fallback is active. Install `sentence-transformers`. |
| PDF has no text | The PDF may be scanned or image-only. OCR is outside the RAG module. |
| Citations rejected | The LLM cited a clause that was not retrieved. The reasoner removes it and downgrades unsupported conclusions. |

## Security and Privacy Notes

- API keys and database credentials come from environment variables only.
- The module does not log API keys.
- When a cloud LLM provider is configured, retrieved policy excerpts and claim
  information are sent to that provider. Use a local `ollama` or
  OpenAI-compatible endpoint if policy text must remain on-premises.
- The module does not make a final insurance decision and does not accuse a
  claimant of fraud. It returns policy evidence and a coverage assessment for
  the orchestrator and human reviewers.
