"""Normalize the two official form formats without reading expected labels."""

from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from backend.core.schemas import ExtractionIssue

Text = Annotated[str, Field(min_length=1)]
Money = Annotated[float, Field(ge=0, allow_inf_nan=False)]
FILE_TYPES = {".pdf": "pdf", ".txt": "pdf", ".jpg": "image", ".jpeg": "image",
              ".png": "image", ".svg": "image"}


class InputModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="ignore", str_strip_whitespace=True)


class Attachment(InputModel):
    path: Text
    type: Literal["pdf", "image"]


class Incident(InputModel):
    date: Text
    description: Text
    type: Text | None = None
    location: Text | None = None

    @field_validator("date")
    @classmethod
    def calendar_date(cls, value: str) -> str:
        if len(value) != 10 or date.fromisoformat(value).isoformat() != value:
            raise ValueError("Use a valid YYYY-MM-DD date")
        return value


class NormalizedClaim(InputModel):
    claim_id: Text
    domain: Literal["auto"] = "auto"
    policy_id: Text
    incident: Incident
    estimated_amount_eur: Money | None = None
    declared_at: Text | None = None
    reported_by: Text | None = None
    attachments: list[Attachment]
    # JSON pointer for each normalized field, preserving the original provenance.
    field_sources: dict[str, str] = Field(default_factory=dict)

    @field_validator("declared_at")
    @classmethod
    def timestamp(cls, value: str | None) -> str | None:
        if value is not None:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if "T" not in value or parsed.tzinfo is None:
                raise ValueError("Use an ISO timestamp with timezone")
        return value


class InputValidationResult(BaseModel):
    claim: NormalizedClaim | None = None
    issues: list[ExtractionIssue] = Field(default_factory=list)


def _issue(source: str, message: str) -> ExtractionIssue:
    return ExtractionIssue(source_ref=source, code="invalid_input", message=message)


def validate_form(form_data: dict) -> InputValidationResult:
    """Validate structure only. Missing/invalid required fields reject the form."""
    if not isinstance(form_data, dict):
        return InputValidationResult(issues=[_issue("form.json", "Expected a JSON object")])
    data = dict(form_data)
    issues = []
    sources = {}
    incident = data.get("incident")
    policy = data.get("policy")
    if "policy" in data and not isinstance(policy, dict):
        issues.append(_issue("form.json#/policy", "Expected a policy object"))
    for name, nested, pointer in (
        ("policy_id", policy, "/policy/policy_id"),
        ("estimated_amount_eur", incident, "/incident/estimated_amount_eur"),
    ):
        nested_present = isinstance(nested, dict) and name in nested
        if name in data:
            sources[name] = f"/{name}"
            if nested_present and (data[name] != nested[name] or type(data[name]) is not type(nested[name])):
                issues.append(_issue(f"form.json#/{name}", f"Conflicting values at /{name} and {pointer}"))
        elif nested_present:
            data[name] = nested[name]
            sources[name] = pointer
    data["field_sources"] = sources
    attachments = data.get("attachments")
    if isinstance(attachments, list):
        normalized = []
        for index, item in enumerate(attachments):
            source = f"form.json#/attachments/{index}"
            item = {"path": item} if isinstance(item, str) else item
            if not isinstance(item, dict) or not isinstance(item.get("path"), str):
                issues.append(_issue(source, "Expected a path string or attachment object"))
                continue
            item = dict(item)
            kind = FILE_TYPES.get(Path(item["path"]).suffix.lower())
            if not kind:
                issues.append(_issue(source, "Unsupported attachment extension"))
            elif "type" in item and item["type"] != kind:
                issues.append(_issue(source, "Attachment type does not match its extension"))
            item.setdefault("type", kind)
            normalized.append(item)
        data["attachments"] = normalized
    try:
        claim = NormalizedClaim.model_validate(data)
    except ValidationError as exc:
        for error in exc.errors():
            pointer = "/".join(str(part) for part in error["loc"])
            issues.append(_issue(f"form.json#/{pointer}", error["msg"]))
        return InputValidationResult(issues=issues)
    if issues:
        return InputValidationResult(issues=issues)
    return InputValidationResult(claim=claim)


def validate_attachments(
    claim: NormalizedClaim, *, base_dir: Path, allowed_root: Path,
) -> list[ExtractionIssue]:
    """Check references inside a caller-chosen trusted root; never open uploads.

    For official fixtures use base_dir=data/synthetic-dataset, allowed_root=data.
    For uploads both directories should be the backend's claim upload directory.
    File contents and image quality are checked by the later extraction modules.
    """
    issues = []
    root = allowed_root.resolve()
    seen = set()
    for attachment in claim.attachments:
        try:
            path = Path(attachment.path)
            if path.is_absolute():
                raise ValueError("Absolute attachment paths are not allowed")
            resolved = (base_dir / path).resolve()
            if not resolved.is_relative_to(root):
                raise ValueError("Attachment escapes the allowed directory")
            if resolved in seen:
                raise ValueError("Duplicate attachment reference")
            seen.add(resolved)
            if not resolved.is_file():
                raise ValueError("Attachment is missing or is not a regular file")
            if resolved.stat().st_size == 0:
                raise ValueError("Attachment is empty")
        except (OSError, ValueError, RuntimeError) as exc:
            issues.append(_issue(attachment.path, str(exc)))
    if not claim.attachments:
        issues.append(_issue("form.json#/attachments", "No supporting attachments supplied"))
    return issues
