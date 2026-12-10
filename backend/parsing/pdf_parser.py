"""Conservative labeled repair-quote extraction from UTF-8 TXT and text PDFs."""

from datetime import datetime
from decimal import Decimal
from pathlib import Path
import re
import unicodedata

import pymupdf

from backend.core.evidence_store import make_evidence_id
from backend.core.schemas import Evidence, ExtractionIssue, ExtractionResult

MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 50
MAX_TEXT_CHARS = 500_000
LABELS = {
    "montant total ttc": "amount_eur", "total ttc": "amount_eur",
    "total amount": "amount_eur", "grand total": "amount_eur",
    "date du devis": "estimate_date", "quote date": "estimate_date",
    "reference": "estimate_reference", "quote reference": "estimate_reference",
    "vehicule": "vehicle", "vehicle": "vehicle",
    "zone": "damage_zone", "damage zone": "damage_zone",
}


def _label(value: str) -> str:
    value = unicodedata.normalize("NFKD", value)
    return " ".join("".join(c for c in value if not unicodedata.combining(c)).lower().split())


def _amount(value: str) -> float:
    # Require currency; reject ambiguous single separators such as 1,850.
    match = re.fullmatch(r"(?:EUR|€)\s*(.+)|(.+?)\s*(?:EUR|€)", value, re.I)
    if not match:
        raise ValueError("Total must explicitly specify EUR or €")
    number = (match.group(1) or match.group(2)).strip().replace("\u00a0", " ").replace("\u202f", " ")
    patterns = (
        (r"\d+(?:[.,]\d{1,2})?", None),
        (r"\d{1,3}(?: \d{3})+(?:[.,]\d{1,2})?", " "),
        (r"\d{1,3}(?:,\d{3})+\.\d{1,2}", ","),
        (r"\d{1,3}(?:\.\d{3})+,\d{1,2}", "."),
    )
    for pattern, grouping in patterns:
        if re.fullmatch(pattern, number):
            normalized = number.replace(grouping, "") if grouping else number
            amount = Decimal(normalized.replace(",", "."))
            if amount > Decimal("1000000000"):
                raise ValueError("Total exceeds prototype limit of EUR 1 billion")
            return float(amount)
    raise ValueError("Invalid or ambiguous total amount format")


def _date(value: str) -> str:
    for pattern, fmt in ((r"\d{4}-\d{2}-\d{2}", "%Y-%m-%d"),
                         (r"\d{2}/\d{2}/\d{4}", "%d/%m/%Y")):
        if re.fullmatch(pattern, value):
            return datetime.strptime(value, fmt).date().isoformat()
    raise ValueError("Quote date must be YYYY-MM-DD or DD/MM/YYYY")


def parse_pdf(file_path: Path, *, source_key: str | None = None) -> ExtractionResult:
    """Return partial evidence and explicit issues from a validated PDF/TXT path.

    Pass a stable claim-relative source_key during integration. Otherwise the
    supplied path is used; absolute paths are machine-specific.
    """
    path = Path(file_path)
    source = source_key if source_key is not None else path.as_posix()
    result = ExtractionResult()

    def issue(code: str, message: str, ref: str = source) -> None:
        result.issues.append(ExtractionIssue(source_ref=ref, code=code, message=message))

    if not source.strip():
        issue("invalid_input", "source_key must not be empty")
        return result
    if path.suffix.lower() not in {".pdf", ".txt"}:
        issue("invalid_input", "Only PDF and TXT repair documents are supported")
        return result
    try:
        if not path.is_file():
            issue("invalid_input", "Document is missing or is not a regular file")
            return result
        if path.stat().st_size > MAX_BYTES:
            issue("invalid_input", "Document exceeds the 10 MiB limit")
            return result
        with path.open("rb") as stream:
            content = stream.read(MAX_BYTES + 1)
        if len(content) > MAX_BYTES:
            issue("invalid_input", "Document exceeds the 10 MiB limit")
            return result
    except (OSError, ValueError):
        issue("extraction_failed", "Document could not be read")
        return result
    if not content:
        issue("low_quality", "Document is empty")
        return result

    pages = []
    if path.suffix.lower() == ".txt":
        try:
            pages = [(None, content.decode("utf-8-sig"))]
        except UnicodeDecodeError:
            issue("extraction_failed", "TXT must use UTF-8 encoding")
            return result
    else:
        if not content.startswith(b"%PDF-"):
            issue("extraction_failed", "File does not have a PDF header")
            return result
        try:
            with pymupdf.open(stream=content, filetype="pdf") as document:
                if document.needs_pass:
                    issue("extraction_failed", "Password-protected PDF is unsupported")
                    return result
                if document.page_count > MAX_PAGES:
                    issue("invalid_input", "PDF exceeds the 50-page limit")
                    return result
                total_chars = 0
                for index, page in enumerate(document):
                    text = page.get_text("text", sort=True)
                    total_chars += len(text)
                    if total_chars > MAX_TEXT_CHARS:
                        issue("invalid_input", "Extracted text exceeds the character limit")
                        return result
                    pages.append((index + 1, text))
        except (pymupdf.FileDataError, RuntimeError, ValueError):
            issue("extraction_failed", "PDF could not be decoded")
            return result
    if sum(len(text) for _, text in pages) > MAX_TEXT_CHARS:
        issue("invalid_input", "Extracted text exceeds the character limit")
        return result

    candidates: dict[str, list[tuple]] = {}
    invalid_fields = set()
    for page_number, text in pages:
        page_ref = f"{source}#page={page_number}" if page_number else source
        if not text.strip() or "\x00" in text or "\ufffd" in text:
            issue("low_quality", "No usable text; image-only PDFs require OCR or manual review", page_ref)
            continue
        for line_number, line in enumerate(text.splitlines(), 1):
            label, separator, raw = line.partition(":")
            field = LABELS.get(_label(label)) if separator else None
            if field is None:
                continue
            value = raw.strip()
            ref = (f"{page_ref}&line={line_number}" if page_number
                   else f"{source}#line={line_number}")
            try:
                if not value:
                    raise ValueError("Labeled field is empty")
                parsed = _amount(value) if field == "amount_eur" else _date(value) if field == "estimate_date" else value
                candidates.setdefault(field, []).append((parsed, ref, line.strip(), page_number))
            except ValueError as exc:
                invalid_fields.add(field)
                issue("extraction_failed", f"{field}: {exc}", ref)

    for field, entries in candidates.items():
        if len({entry[0] for entry in entries}) > 1:
            issue("extraction_failed", f"Conflicting values for {field}; field withheld")
            invalid_fields.add(field)
        if field in invalid_fields:
            continue
        value, ref, excerpt, page_number = entries[0]
        attributes = {field: value, "source_excerpt": excerpt,
                      "confidence_basis": "explicit_labeled_text",
                      "occurrence_refs": [entry[1] for entry in entries]}
        if page_number:
            attributes["page"] = page_number
        if field == "amount_eur":
            attributes["currency"] = "EUR"
        result.evidences.append(Evidence(
            evidence_id=make_evidence_id("pdf", source, field.replace("_", "-")),
            source_type="pdf", source_ref=ref,
            claim=f"Repair document states {field}: {value}", confidence=1.0,
            attributes=attributes,
        ))
    if not any("amount_eur" in e.attributes for e in result.evidences):
        issue("extraction_failed", "No unambiguous labeled EUR total could be extracted")
    return result
