# Developer 1: validation and form parsing

Run this example from the repository root with the project's dependencies installed:

```python
import json
from pathlib import Path

from backend.parsing.form_parser import parse_form
from backend.parsing.validator import validate_form, validate_attachments

base = Path("data/sample-claim")
raw = json.loads((base / "claim.json").read_text())
validation = validate_form(raw)
result = parse_form(raw)
if validation.claim is not None:
    result.issues.extend(validate_attachments(
        validation.claim, base_dir=base, allowed_root=Path("data"),
    ))
print(result.model_dump_json(indent=2))
```

## How the modules fit together

1. `validate_form(dict)` returns `InputValidationResult`: either a normalized
   claim or observable `invalid_input` issues. It accepts nested sample policy/
   estimate fields and the flat synthetic-dataset fields. Conflicting aliases
   reject the form. Invalid forms produce no form evidence in this first version.
2. `parse_form(dict)` validates and extracts explicitly reported dates, description,
   incident type/location, policy ID, estimate, declaration timestamp and reporter.
   Optional absent fields produce no evidence. It does not infer coverage,
   deductibles, fraud, repair cost or a decision. Policy details need independent
   contract evidence from Developer 2.
3. `validate_attachments(claim, base_dir=..., allowed_root=...)` checks referenced
   paths. The orchestrator must add these issues to the extraction result, as above.
   Parsing a JSON form alone does not inspect the filesystem. Empty attachment
   lists preserve useful form facts but generate an issue during attachment checks.
4. Developer 2 combines this result with later document/image results using
   `build_evidence_store`. Their orchestration code decides whether issues require
   human review; these modules do not make that decision.

## Provenance and confidence

For the demo's EUR 1,850 estimate, the evidence has `source_type="form"`,
`source_ref="form.json#/incident/estimated_amount_eur"`, and
`attributes.amount_eur=1850`. For the flat dataset the pointer is
`form.json#/estimated_amount_eur`. `form.json` names the logical input form;
the caller retains its original JSON with the claim for inspection.

Confidence 1.0 means direct extraction of a structured field, not verification
of the incident. Evidence also records `reported=true` and
`confidence_basis="direct_structured_field"`. Dates and numbers are normalized
without changing the input dictionary. The form estimate and later document
quote remain separate evidence, allowing contradictions to be detected.

## Current scope and limits

- Required: claim ID, policy ID (flat or nested), incident date/description,
  attachment list. Domain defaults to the auto-only prototype's domain.
- Optional amounts must be finite, nonnegative numbers, not strings or booleans.
- Relative references may use `..` only if resolution stays inside the caller's
  trusted root. Absolute paths, symlink escapes, missing/empty files and duplicate
  references produce issues. The backend must choose the trusted root itself.
- Extension checks support PDF, TXT, JPG/JPEG, PNG and the official SVG fixtures.
  They do not establish content validity, image quality or model support for SVG.
- This is reference validation, not a complete upload-security layer. Parsers must
  still handle read failures, file size limits and corrupt contents when opening files.
- No model, OCR, expected-result labels, network calls or database are used.

The document parser is now implemented; see its usage below.

## TXT/PDF repair-document parser

`parse_pdf(path, source_key="attachments/quote.pdf")` now reads UTF-8 TXT files
and PDFs containing a text layer. It returns the same `ExtractionResult` as
the form parser; TXT uses the official `pdf` source category.

```python
from pathlib import Path
from backend.parsing.pdf_parser import parse_pdf

result = parse_pdf(
    Path("data/sample-claim/repair-estimate.txt"),
    source_key="repair-estimate.txt",
)
print(result.model_dump_json(indent=2))
```

The supplied quote produces five findings: reference DEV-001, the vehicle text,
damage zone, EUR 1,850 total, and quote date 2026-11-18. No expected-results file
is used. The amount is document evidence, separate from the form's estimate.

The parser recognizes explicit `Label: value` lines:
- Total: Montant total TTC, Total TTC, Total amount, Grand total.
- Date: Date du devis, Quote date.
- Reference: Reference, Quote reference (accented French labels also work).
- Vehicle: Vehicule, Vehicle. Zone: Zone, Damage zone.

Labels are case-insensitive. Dates accept YYYY-MM-DD or DD/MM/YYYY. Amounts
require EUR/€ and support plain decimals and common grouped formats, such as
`1 850,50 EUR` or `1,850.50 EUR`. Ambiguous `1,850 EUR` is rejected.
No general table-layout understanding, OCR, LLM extraction or currency conversion
is included. Unknown layouts result in a missing-total issue rather than a guess.

Each evidence includes a source excerpt and line reference; PDF evidence also
includes the page number. Line numbers refer to extracted text order. Confidence
1.0 means a deterministic match to explicit extracted text, not calibrated
extraction accuracy or proof that a quote is authentic.

Repeated identical fields are merged and retain their occurrence references.
Conflicting values, or a malformed occurrence of the same field, cause that field
to be withheld. Other valid fields remain available. The orchestrator must inspect
issues even when evidence is present: an unreadable second page may contain
material information. Optional absent fields are omitted; no usable total always
produces an issue.

Limits: 10 MiB input, 50 PDF pages, 500,000 extracted characters, EUR 1 billion
maximum parsed total. These are prototype guardrails, not a complete resource
sandbox. Password-protected, corrupt, empty and unreadable files produce explicit
issues. Scans with no text layer need OCR or human review.

Validate attachment paths against the trusted upload root before calling this
function. Provide a stable, unique claim-relative `source_key` for each attachment;
do not pass just a basename when two files share that name. The default uses the
supplied path and may therefore vary across machines.

Tests generate PDFs locally, including text-layer and image-only examples.
Run all tests with:
```sh
/tmp/vericlaim-venv/bin/python -m pip install -r requirements-dev.txt
/tmp/vericlaim-venv/bin/python -m pytest tests/ -q
```

Next slice: pretrained vehicle-image analysis, with preprocessing, quality issues,
and honest model limitations.
