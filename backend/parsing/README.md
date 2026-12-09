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

Next slice: extract actual text and fields from TXT/PDF repair documents, returning
the same `ExtractionResult`, with tests for missing and unreadable documents.
