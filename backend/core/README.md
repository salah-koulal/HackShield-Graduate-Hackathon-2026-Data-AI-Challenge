# Shared interface — step 1

The official `contracts/evidence-store.schema.json` remains unchanged and is
the source of truth. `schemas.py` adds strict runtime types and rejects duplicate
evidence IDs. Official extra properties are preserved. `extraction_issues` is an
allowed extension so failed or partial extraction remains observable.

Planned Developer 1 functions (not implemented yet):

```python
parse_form(form_data: dict) -> ExtractionResult
parse_pdf(file_path: Path) -> ExtractionResult  # PDF and TXT
analyze_image(image_path: Path) -> ExtractionResult
```

Return findings and issues separately. Do not fabricate evidence for missing
fields. Use `make_evidence_id(source_type, source_key, field)` with a stable,
claim-relative attachment identifier; repeated basenames must have distinct
source keys. IDs are unique within a claim, not globally. TXT repair documents
use the official `pdf` source category, with their actual filename in source_ref.
Use `amount_eur` for EUR amounts, matching the official sample.

Confidence is required: parsers should document its meaning. A value of 1 can
mean exact transcription of an explicit form field, not certainty that the
reported incident is true. Model scores must identify their origin in attributes;
do not invent or describe uncalibrated scores as calibrated probabilities.

Developer 2 passes extraction and contract findings to `build_evidence_store`
along with explicit `Fraud` and `Consistency` results. There are deliberately no
safe-looking defaults for these outcomes. The builder preserves issues but does
not decide routing. The orchestrator must inspect them and log rejected outputs.
Contract evidence uses an `ev-...` ID with `attributes.clause_id = "C-01"`, for
example. Decisions cite evidence IDs; clause IDs remain traceable metadata.

Call `validate_citations` for every decision assertion. It checks existence and
rejects empty references; it cannot establish whether evidence supports the text.
Semantic support, decision policy, routing, logs and arbiter isolation belong to
the later orchestration/decision implementation. Pass only a freshly validated
store's JSON to the future arbiter, never attachment contents or raw file handles.

`tests/fixtures/mock-extraction.json` is explicitly synthetic integration data
for Developer 2, not parser/model output. Official expected-result files are only
test references and must never be loaded by inference modules.

Run from repository root (Python 3.11+):

```sh
python -m venv /tmp/vericlaim-venv
/tmp/vericlaim-venv/bin/python -m pip install -r requirements-dev.txt
/tmp/vericlaim-venv/bin/python -m pytest tests/ -q
```

Next steps: input validation and normalization of the two supplied claim formats;
form parsing; TXT/PDF parsing; real pretrained vision with quality/error handling.
Each step gets focused tests before integration. No backend service, database,
RAG, decision engine or frontend is implemented in this step.
