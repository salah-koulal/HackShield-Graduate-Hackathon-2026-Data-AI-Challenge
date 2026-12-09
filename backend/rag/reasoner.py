"""LLM-based policy analysis for the VeriClaim RAG module.

The reasoner retrieves relevant policy clauses, sends them to a configured LLM
and returns a structured assessment. The LLM is instructed to rely exclusively
on the retrieved excerpts. Any citation that does not match a retrieved clause
is rejected, and a conclusion without valid evidence is downgraded to
``manual_review``. If retrieval or the LLM fails, the reasoner returns a safe
manual-review result instead of guessing.

Environment variables
---------------------
LLM_PROVIDER
    ``openai`` (default), ``anthropic``, ``openrouter``, ``ollama`` or
    ``custom`` (an OpenAI-compatible endpoint).
LLM_MODEL
    Model identifier, for example ``gpt-4o-mini`` or ``claude-3-5-sonnet``.
LLM_API_KEY / OPENAI_API_KEY / ANTHROPIC_API_KEY
    Provider API key. Never hardcode credentials in source code.
LLM_BASE_URL / OPENAI_BASE_URL / ANTHROPIC_BASE_URL
    Optional custom endpoint.
LLM_TEMPERATURE / LLM_MAX_TOKENS / LLM_TIMEOUT
    Optional generation settings.
"""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any, Literal, Mapping, Sequence

from pydantic import BaseModel, Field, field_validator

from .indexer import RAGSettings, RetrievedClause, load_environment_files
from .retriever import (
    ClaimRAGInput,
    PolicyRetriever,
    RetrievalResult,
)

logger = logging.getLogger(__name__)

CoverageStatus = Literal["covered", "excluded", "manual_review"]

_ALLOWED_STATUSES = {"covered", "excluded", "manual_review"}
_STATUS_ALIASES = {
    "covered": "covered",
    "cover": "covered",
    "approved": "covered",
    "accepted": "covered",
    "eligible": "covered",
    "excluded": "excluded",
    "exclusion": "excluded",
    "not_covered": "excluded",
    "not covered": "excluded",
    "declined": "excluded",
    "ineligible": "excluded",
    "manual_review": "manual_review",
    "manual review": "manual_review",
    "requires_manual_review": "manual_review",
    "review": "manual_review",
    "undetermined": "manual_review",
    "unknown": "manual_review",
    "insufficient_evidence": "manual_review",
}


class LLMError(Exception):
    """Raised when the policy analysis LLM cannot produce a response."""


def _env_str(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name)
    return value.strip() if value and value.strip() else default


def _env_float(name: str, default: float) -> float:
    value = _env_str(name)
    if value is None:
        return default
    try:
        return float(value)
    except ValueError as exc:
        raise LLMError(f"{name} must be a number.") from exc


def _env_int(name: str, default: int) -> int:
    value = _env_str(name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise LLMError(f"{name} must be an integer.") from exc


class LLMSettings(BaseModel):
    """LLM configuration read from environment variables."""

    provider: str = "openai"
    model: str = "gpt-4o-mini"
    api_key: str | None = None
    base_url: str | None = None
    temperature: float = 0.0
    max_tokens: int = 1200
    timeout: float = 60.0

    @field_validator("provider")
    @classmethod
    def _validate_provider(cls, value: str) -> str:
        value = value.lower().strip()
        if value in {"openai-compatible", "openai_compatible", "local"}:
            value = "custom"
        if value not in {"openai", "anthropic", "openrouter", "ollama", "custom"}:
            raise ValueError(
                "LLM_PROVIDER must be one of: openai, anthropic, openrouter, "
                "ollama, custom"
            )
        return value

    @property
    def configured(self) -> bool:
        """Whether enough configuration exists to attempt an LLM call."""
        return bool(self.api_key) or self.provider == "ollama" or bool(self.base_url)

    @classmethod
    def from_env(cls) -> "LLMSettings":
        """Load LLM settings from environment variables."""
        load_environment_files()
        provider = (_env_str("LLM_PROVIDER", "openai") or "openai").lower()
        if provider in {"openai-compatible", "openai_compatible", "local"}:
            provider = "custom"

        if provider == "anthropic":
            api_key = _env_str("LLM_API_KEY") or _env_str("ANTHROPIC_API_KEY")
            base_url = _env_str("LLM_BASE_URL") or _env_str("ANTHROPIC_BASE_URL")
            default_model = "claude-3-5-sonnet-latest"
        elif provider == "ollama":
            api_key = _env_str("LLM_API_KEY")
            base_url = _env_str("LLM_BASE_URL") or "http://localhost:11434"
            default_model = "llama3.1"
        else:
            api_key = (
                _env_str("LLM_API_KEY")
                or _env_str("OPENAI_API_KEY")
                or _env_str("OPENROUTER_API_KEY")
            )
            base_url = _env_str("LLM_BASE_URL") or _env_str("OPENAI_BASE_URL")
            default_model = "gpt-4o-mini"

        return cls(
            provider=provider,
            model=_env_str("LLM_MODEL", default_model) or default_model,
            api_key=api_key,
            base_url=base_url,
            temperature=_env_float("LLM_TEMPERATURE", 0.0),
            max_tokens=_env_int("LLM_MAX_TOKENS", 1200),
            timeout=_env_float("LLM_TIMEOUT", 60.0),
        )


class PolicyAnalysisResult(BaseModel):
    """Structured policy analysis returned to the backend orchestrator."""

    claim_id: str
    policy_id: str
    relevant_clauses: list[RetrievedClause] = Field(default_factory=list)
    coverage_status: CoverageStatus = "manual_review"
    exclusions: list[str] = Field(default_factory=list)
    policy_references: list[str] = Field(default_factory=list)
    explanation: str
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    needs_human_review: bool = True
    metadata: dict[str, Any] = Field(default_factory=dict)


def _normalise_status(value: Any) -> CoverageStatus:
    text = str(value or "").strip().lower().replace("-", "_")
    status = _STATUS_ALIASES.get(text)
    if status in _ALLOWED_STATUSES:
        return status  # type: ignore[return-value]
    return "manual_review"


def _unique(values: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        key = value.strip().lower()
        if key and key not in seen:
            seen.add(key)
            result.append(value)
    return result


_REFERENCE_TOKEN_RE = re.compile(r"\b[A-Za-z]{1,4}-?\d{1,4}(?:\.\d+)*\b")


def _normalise_reference(reference: str) -> str:
    value = reference.strip().strip("\"'`.,;:()[]{}")
    value = re.sub(r"^(policy\s+)?(clause|article|section)\s+", "", value, flags=re.I)
    return value.strip().lower()


def _resolve_clause(
    reference: str, lookup: Mapping[str, RetrievedClause]
) -> RetrievedClause | None:
    clause = lookup.get(_normalise_reference(reference))
    if clause is not None:
        return clause
    match = _REFERENCE_TOKEN_RE.search(reference)
    if match:
        return lookup.get(match.group(0).lower())
    return None


def _extract_json_object(text: str) -> dict[str, Any]:
    """Extract and parse the first JSON object found in an LLM response."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("No JSON object found in LLM response.")
    payload = cleaned[start : end + 1]
    parsed = json.loads(payload)
    if not isinstance(parsed, dict):
        raise ValueError("LLM response JSON must be an object.")
    return parsed


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, Mapping):
                text = item.get("text") or item.get("content")
                if isinstance(text, str):
                    parts.append(text)
        return "\n".join(parts)
    return str(content)


def _openai_endpoint(base_url: str | None) -> str:
    base = (base_url or "https://api.openai.com/v1").rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    if re.search(r"/v\d+$", base):
        return f"{base}/chat/completions"
    return f"{base}/v1/chat/completions"


class LLMClient:
    """Small provider-agnostic chat client.

    LangChain is used when available. If it is not installed or a provider
    integration is missing, the client falls back to direct HTTP calls using
    ``httpx`` for OpenAI-compatible, Anthropic and Ollama APIs.
    """

    def __init__(self, settings: LLMSettings | None = None) -> None:
        self.settings = settings or LLMSettings.from_env()

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        """Return the model text response for the given prompts."""
        if not self.settings.configured:
            raise LLMError(
                "No LLM is configured. Set LLM_API_KEY (and optionally "
                "LLM_PROVIDER, LLM_MODEL or LLM_BASE_URL)."
            )

        text = self._call_langchain(system_prompt, user_prompt)
        if text:
            return text

        return self._call_http(system_prompt, user_prompt)

    def _call_langchain(
        self, system_prompt: str, user_prompt: str
    ) -> str | None:
        try:
            from langchain.chat_models import init_chat_model
        except ImportError:
            return None

        provider = {
            "openai": "openai",
            "anthropic": "anthropic",
            "openrouter": "openai",
            "custom": "openai",
            "ollama": "ollama",
        }[self.settings.provider]

        kwargs: dict[str, Any] = {
            "temperature": self.settings.temperature,
            "max_tokens": self.settings.max_tokens,
            "timeout": self.settings.timeout,
        }
        if self.settings.api_key:
            kwargs["api_key"] = self.settings.api_key
        if self.settings.base_url and self.settings.provider != "anthropic":
            kwargs["base_url"] = self.settings.base_url

        try:
            model = init_chat_model(
                self.settings.model, model_provider=provider, **kwargs
            )
            response = model.invoke(
                [("system", system_prompt), ("human", user_prompt)]
            )
            return _content_to_text(getattr(response, "content", response))
        except Exception as exc:  # pragma: no cover - provider dependent
            logger.warning(
                "LangChain LLM call failed; falling back to HTTP: %s", exc
            )
            return None

    def _call_http(self, system_prompt: str, user_prompt: str) -> str:
        try:
            import httpx
        except ImportError as exc:
            raise LLMError(
                "LLM calls require 'httpx' when LangChain is unavailable. "
                "Install it with: pip install httpx"
            ) from exc

        provider = self.settings.provider
        try:
            with httpx.Client(timeout=self.settings.timeout) as client:
                if provider == "anthropic":
                    return self._call_anthropic(
                        client, system_prompt, user_prompt
                    )
                if provider == "ollama":
                    return self._call_ollama(client, system_prompt, user_prompt)
                return self._call_openai_compatible(
                    client, system_prompt, user_prompt
                )
        except LLMError:
            raise
        except Exception as exc:
            raise LLMError(f"LLM request failed: {exc}") from exc

    def _call_openai_compatible(
        self, client: Any, system_prompt: str, user_prompt: str
    ) -> str:
        if self.settings.provider == "openrouter":
            base_url = self.settings.base_url or "https://openrouter.ai/api/v1"
        else:
            base_url = self.settings.base_url

        headers = {"Content-Type": "application/json"}
        if self.settings.api_key:
            headers["Authorization"] = f"Bearer {self.settings.api_key}"

        payload: dict[str, Any] = {
            "model": self.settings.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": self.settings.temperature,
            "max_tokens": self.settings.max_tokens,
            "response_format": {"type": "json_object"},
        }
        url = _openai_endpoint(base_url)
        response = client.post(url, headers=headers, json=payload)
        if response.status_code == 400:
            payload.pop("response_format", None)
            response = client.post(url, headers=headers, json=payload)
        if response.status_code >= 400:
            raise LLMError(
                f"LLM endpoint returned HTTP {response.status_code}: "
                f"{response.text[:300]}"
            )
        data = response.json()
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("Unexpected response from OpenAI-compatible LLM.") from exc
        return _content_to_text(content)

    def _call_anthropic(
        self, client: Any, system_prompt: str, user_prompt: str
    ) -> str:
        base_url = (self.settings.base_url or "https://api.anthropic.com").rstrip("/")
        url = (
            f"{base_url}/messages"
            if base_url.endswith("/v1")
            else f"{base_url}/v1/messages"
        )
        headers = {
            "Content-Type": "application/json",
            "anthropic-version": "2023-06-01",
        }
        if self.settings.api_key:
            headers["x-api-key"] = self.settings.api_key
        payload = {
            "model": self.settings.model,
            "max_tokens": self.settings.max_tokens,
            "temperature": self.settings.temperature,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        response = client.post(url, headers=headers, json=payload)
        if response.status_code >= 400:
            raise LLMError(
                f"Anthropic endpoint returned HTTP {response.status_code}: "
                f"{response.text[:300]}"
            )
        data = response.json()
        try:
            content = data["content"]
        except (KeyError, TypeError) as exc:
            raise LLMError("Unexpected response from Anthropic LLM.") from exc
        return _content_to_text(content)

    def _call_ollama(
        self, client: Any, system_prompt: str, user_prompt: str
    ) -> str:
        base_url = (self.settings.base_url or "http://localhost:11434").rstrip("/")
        url = f"{base_url}/api/chat"
        payload = {
            "model": self.settings.model,
            "stream": False,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "options": {"temperature": self.settings.temperature},
        }
        response = client.post(url, json=payload)
        if response.status_code >= 400:
            raise LLMError(
                f"Ollama endpoint returned HTTP {response.status_code}: "
                f"{response.text[:300]}"
            )
        data = response.json()
        try:
            content = data["message"]["content"]
        except (KeyError, TypeError) as exc:
            raise LLMError("Unexpected response from Ollama LLM.") from exc
        return _content_to_text(content)


_SYSTEM_PROMPT = """You are VeriClaim's insurance policy analysis assistant.
Your task is to decide whether a claim is covered, excluded, or requires manual
review, using ONLY the policy excerpts provided by the user.

Strict rules:
1. Never invent policy clauses, identifiers, coverage rules or exclusions.
2. Every conclusion other than manual_review MUST cite at least one reference
   from the provided excerpts in "policy_references".
3. If the excerpts do not contain enough evidence, use "manual_review".
4. Do not treat suspicion or missing evidence as proof of fraud.
5. Explain the decision by referring only to the supplied excerpts.
6. Return ONLY a valid JSON object with these keys:
   {
     "coverage_status": "covered" | "excluded" | "manual_review",
     "policy_references": ["<reference from the excerpts>"],
     "exclusions": ["<short description grounded in the excerpts>"],
     "explanation": "<clear explanation citing the references>",
     "confidence": <number between 0 and 1>
   }
"""


class PolicyReasoner:
    """Retrieve policy clauses and analyze a claim with an LLM."""

    def __init__(
        self,
        settings: RAGSettings | None = None,
        llm_settings: LLMSettings | None = None,
        retriever: PolicyRetriever | None = None,
        llm_client: LLMClient | None = None,
    ) -> None:
        self.settings = settings or RAGSettings.from_env()
        self.llm_settings = llm_settings or LLMSettings.from_env()
        self.retriever = retriever or PolicyRetriever(settings=self.settings)
        self.llm_client = llm_client or LLMClient(self.llm_settings)

    def analyze(
        self, claim: ClaimRAGInput | Mapping[str, Any]
    ) -> PolicyAnalysisResult:
        """Analyze a claim against retrieved policy clauses.

        The method never raises for retrieval or LLM failures: it returns a
        ``manual_review`` result with the retrieved evidence and a warning so
        the orchestrator can route the claim to a human reviewer.
        """
        claim_model = (
            claim
            if isinstance(claim, ClaimRAGInput)
            else ClaimRAGInput.model_validate(claim)
        )

        try:
            retrieval = self.retriever.retrieve(claim_model)
        except Exception as exc:
            logger.exception("Policy retrieval failed for claim %s", claim_model.claim_id)
            return self._fallback_result(
                claim_model,
                retrieval=None,
                reason="the policy knowledge base could not be queried",
                error_type=type(exc).__name__,
            )

        if not retrieval.relevant_clauses:
            return self._fallback_result(
                claim_model,
                retrieval=retrieval,
                reason="no relevant policy clauses were found for this policy",
            )

        if not self.llm_settings.configured:
            return self._fallback_result(
                claim_model,
                retrieval=retrieval,
                reason="no policy-analysis LLM is configured",
            )

        user_prompt = self._build_user_prompt(claim_model, retrieval.relevant_clauses)
        try:
            raw_response = self.llm_client.complete(_SYSTEM_PROMPT, user_prompt)
            try:
                payload = _extract_json_object(raw_response)
            except (ValueError, json.JSONDecodeError):
                retry_prompt = (
                    f"{user_prompt}\n\nYour previous response was not valid JSON. "
                    "Return only the JSON object requested, with no markdown."
                )
                raw_response = self.llm_client.complete(
                    _SYSTEM_PROMPT, retry_prompt
                )
                payload = _extract_json_object(raw_response)
        except LLMError as exc:
            logger.error("Policy analysis LLM failed: %s", exc)
            return self._fallback_result(
                claim_model,
                retrieval=retrieval,
                reason="the policy-analysis LLM is unavailable",
                error_type=type(exc).__name__,
            )
        except (ValueError, json.JSONDecodeError) as exc:
            logger.error("Could not parse LLM policy analysis: %s", exc)
            return self._fallback_result(
                claim_model,
                retrieval=retrieval,
                reason="the policy-analysis LLM returned an invalid response",
                error_type=type(exc).__name__,
            )

        return self._build_result(
            claim_model, retrieval, payload, raw_response
        )

    def _build_user_prompt(
        self, claim: ClaimRAGInput, clauses: Sequence[RetrievedClause]
    ) -> str:
        excerpts: list[dict[str, Any]] = []
        for clause in clauses:
            content = clause.content
            if len(content) > 1600:
                content = content[:1600].rstrip() + " ..."
            excerpts.append(
                {
                    "reference": clause.reference,
                    "clause_id": clause.clause_id,
                    "category": clause.category,
                    "document": clause.document_name,
                    "page": clause.page_number,
                    "content": content,
                }
            )

        claim_payload = {
            "claim_id": claim.claim_id,
            "policy_id": claim.policy_id,
            "claim_type": claim.claim_type,
            "extracted_information": claim.extracted_information,
            "questions": claim.questions,
        }
        return (
            "Claim:\n"
            f"{json.dumps(claim_payload, ensure_ascii=False, indent=2, default=str)}\n\n"
            "Retrieved policy excerpts:\n"
            f"{json.dumps(excerpts, ensure_ascii=False, indent=2, default=str)}\n\n"
            "Decide the coverage status according to the strict rules and return "
            "only the requested JSON object."
        )

    def _build_result(
        self,
        claim: ClaimRAGInput,
        retrieval: RetrievalResult,
        payload: Mapping[str, Any],
        raw_response: str,
    ) -> PolicyAnalysisResult:
        clauses = retrieval.relevant_clauses
        status = _normalise_status(
            payload.get("coverage_status")
            or payload.get("status")
            or payload.get("decision")
        )
        warnings = list(retrieval.warnings)

        lookup: dict[str, RetrievedClause] = {}
        for clause in clauses:
            for key in {clause.chunk_id, clause.clause_id, clause.reference}:
                if key:
                    lookup[_normalise_reference(key)] = clause

        raw_references = (
            payload.get("policy_references")
            or payload.get("relevant_clause_ids")
            or payload.get("citations")
            or payload.get("references")
            or []
        )
        if isinstance(raw_references, str):
            raw_references = re.split(r"[,;\s]+", raw_references)
        if not isinstance(raw_references, (list, tuple)):
            raw_references = []

        valid: list[RetrievedClause] = []
        invalid_references: list[str] = []
        for reference in raw_references:
            if not isinstance(reference, str):
                continue
            clause = _resolve_clause(reference, lookup)
            if clause is None:
                invalid_references.append(reference)
            elif clause not in valid:
                valid.append(clause)

        if invalid_references:
            warnings.append(
                "The LLM cited references that were not present in the retrieved "
                "policy excerpts; those citations were rejected."
            )

        if status != "manual_review" and not valid:
            warnings.append(
                "The LLM did not provide a valid citation for its conclusion; "
                "the result was downgraded to manual review."
            )
            status = "manual_review"

        references = _unique([clause.reference for clause in valid])
        if not references:
            references = _unique(
                [clause.reference for clause in clauses[:5]]
            )

        cited_ids = {id(clause) for clause in valid}
        exclusion_source = [
            clause
            for clause in clauses
            if clause.category == "exclusion"
            and (not cited_ids or id(clause) in cited_ids)
        ]
        if not exclusion_source and status != "covered":
            exclusion_source = [
                clause for clause in clauses if clause.category == "exclusion"
            ]
        exclusions = _unique(
            [
                clause.content[:600].strip()
                for clause in exclusion_source
                if clause.content.strip()
            ]
        )

        explanation_value = payload.get("explanation") or payload.get("reasoning")
        explanation = (
            explanation_value.strip()
            if isinstance(explanation_value, str) and explanation_value.strip()
            else ""
        )
        if not explanation:
            if status == "manual_review":
                explanation = (
                    "The available policy excerpts are insufficient for an "
                    "automatic coverage decision. Manual review is required."
                )
            else:
                explanation = (
                    f"The claim was assessed as {status} based on the retrieved "
                    f"policy clauses: {', '.join(references)}."
                )
        if invalid_references and status == "manual_review":
            explanation = (
                "The automated conclusion could not be supported by the retrieved "
                "policy excerpts and was routed to manual review. "
                + explanation
            )

        confidence: float | None = None
        raw_confidence = payload.get("confidence")
        if raw_confidence is not None:
            try:
                confidence = max(0.0, min(1.0, float(raw_confidence)))
            except (TypeError, ValueError):
                confidence = None

        metadata = {
            "llm_provider": self.llm_settings.provider,
            "llm_model": self.llm_settings.model,
            "invalid_references": invalid_references,
            "used_references": references,
            "retrieval_warnings": retrieval.warnings,
            "retrieved_clause_count": len(clauses),
            "raw_response_length": len(raw_response),
        }

        return PolicyAnalysisResult(
            claim_id=claim.claim_id,
            policy_id=claim.policy_id,
            relevant_clauses=clauses,
            coverage_status=status,
            exclusions=exclusions,
            policy_references=references,
            explanation=explanation,
            confidence=confidence,
            needs_human_review=status == "manual_review",
            metadata=metadata,
        )

    def _fallback_result(
        self,
        claim: ClaimRAGInput,
        retrieval: RetrievalResult | None,
        reason: str,
        error_type: str | None = None,
    ) -> PolicyAnalysisResult:
        clauses = retrieval.relevant_clauses if retrieval else []
        references = _unique([clause.reference for clause in clauses[:5]])
        exclusions = _unique(
            [
                clause.content[:600].strip()
                for clause in clauses
                if clause.category == "exclusion" and clause.content.strip()
            ]
        )
        if clauses:
            explanation = (
                f"Automated policy analysis could not be completed because "
                f"{reason}. {len(clauses)} relevant policy clause(s) were "
                "retrieved, but no coverage conclusion is asserted. Manual review "
                "is required."
            )
        else:
            explanation = (
                f"Automated policy analysis could not be completed because "
                f"{reason}. No relevant policy clauses were retrieved. Manual "
                "review is required."
            )

        metadata: dict[str, Any] = {
            "fallback_reason": reason,
            "retrieval_warnings": retrieval.warnings if retrieval else [],
            "retrieved_clause_count": len(clauses),
        }
        if error_type:
            metadata["error_type"] = error_type

        return PolicyAnalysisResult(
            claim_id=claim.claim_id,
            policy_id=claim.policy_id,
            relevant_clauses=clauses,
            coverage_status="manual_review",
            exclusions=exclusions,
            policy_references=references,
            explanation=explanation,
            confidence=None,
            needs_human_review=True,
            metadata=metadata,
        )


def analyze_claim(
    claim: ClaimRAGInput | Mapping[str, Any],
    *,
    settings: RAGSettings | None = None,
    llm_settings: LLMSettings | None = None,
    retriever: PolicyRetriever | None = None,
    reasoner: PolicyReasoner | None = None,
) -> PolicyAnalysisResult:
    """Convenience function for the backend orchestrator.

    Args:
        claim: Structured claim or a mapping that validates against
            :class:`ClaimRAGInput`.
        settings: Optional RAG/database settings.
        llm_settings: Optional LLM settings.
        retriever: Optional pre-built retriever.
        reasoner: Optional pre-built reasoner. When supplied it takes
            precedence over the other arguments.

    Returns:
        A :class:`PolicyAnalysisResult` with citations, exclusions and an
        explanation.
    """
    engine = reasoner or PolicyReasoner(
        settings=settings,
        llm_settings=llm_settings,
        retriever=retriever,
    )
    return engine.analyze(claim)


__all__ = [
    "LLMError",
    "LLMSettings",
    "LLMClient",
    "PolicyAnalysisResult",
    "PolicyReasoner",
    "CoverageStatus",
    "analyze_claim",
]
