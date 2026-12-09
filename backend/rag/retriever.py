"""Relevant policy clause retrieval for the VeriClaim RAG module.

The retriever receives a structured claim description and performs hybrid
retrieval:

* semantic search embeds the claim queries with the same Sentence Transformers
  model used at indexing time and searches the policy chunks in pgvector;
* lexical search uses PostgreSQL full-text search (or BM25 for the SQLite
  fallback) to preserve exact insurance terms, clause IDs, dates and amounts;
* the two ranked lists are fused with Reciprocal Rank Fusion (default) or
  weighted score normalization.

The result contains ranked clauses with policy references, categories,
semantic/lexical/hybrid scores and retrieval metadata so the reasoner and
backend orchestrator can cite exactly what was retrieved.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Mapping, Sequence

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

from .indexer import (
    RAGSettings,
    EmbeddingService,
    BaseVectorStore,
    RetrievedClause,
    build_embedding_service,
    build_vector_store,
    classify_clause,
)

logger = logging.getLogger(__name__)


class RetrievalError(Exception):
    """Raised when policy retrieval cannot be completed."""


class ClaimRAGInput(BaseModel):
    """Structured claim information consumed by the RAG module.

    This model matches the input contract used by the VeriClaim backend
    orchestrator. Extra fields are accepted so the orchestrator can pass the
    complete parsed claim without breaking the RAG interface.
    """

    model_config = ConfigDict(extra="allow")

    claim_id: str
    policy_id: str
    claim_type: str | None = None
    extracted_information: dict[str, Any] = Field(default_factory=dict)
    questions: list[str] = Field(default_factory=list)
    top_k: int | None = Field(default=None, ge=1, le=50)
    min_similarity: float | None = Field(default=None, ge=-1.0, le=1.0)

    @field_validator("claim_id", "policy_id")
    @classmethod
    def _require_identifier(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("claim_id and policy_id must be non-empty")
        return value.strip()

    @field_validator("questions")
    @classmethod
    def _clean_questions(cls, value: list[str]) -> list[str]:
        return [question.strip() for question in value if question.strip()]


class RetrievalResult(BaseModel):
    """Ranked policy clauses returned for one claim."""

    claim_id: str
    policy_id: str
    query: str
    relevant_clauses: list[RetrievedClause] = Field(default_factory=list)
    exclusions: list[RetrievedClause] = Field(default_factory=list)
    coverage_conditions: list[RetrievedClause] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def policy_references(self) -> list[str]:
        """Unique citation identifiers for the retrieved clauses."""
        return _unique_references(self.relevant_clauses)


def _unique_references(clauses: Sequence[RetrievedClause]) -> list[str]:
    references: list[str] = []
    seen: set[str] = set()
    for clause in clauses:
        reference = clause.reference
        if reference and reference.lower() not in seen:
            seen.add(reference.lower())
            references.append(reference)
    return references


def _format_extracted_information(information: Mapping[str, Any]) -> str:
    if not information:
        return "No structured fields provided."
    try:
        return json.dumps(information, ensure_ascii=False, default=str, indent=2)
    except (TypeError, ValueError):
        return str(dict(information))


class PolicyRetriever:
    """Embed claim queries and retrieve the most relevant policy clauses."""

    def __init__(
        self,
        settings: RAGSettings | None = None,
        embedding_service: EmbeddingService | None = None,
        store: BaseVectorStore | None = None,
    ) -> None:
        self.settings = settings or RAGSettings.from_env()
        self.embedding_service = embedding_service or build_embedding_service(
            self.settings
        )
        self.store = store or build_vector_store(
            self.settings, self.embedding_service.dimensions
        )
        self._schema_ready = False

    def _ensure_schema(self) -> None:
        if not self._schema_ready:
            self.store.ensure_schema()
            self._schema_ready = True

    def retrieve(
        self,
        claim: ClaimRAGInput | Mapping[str, Any],
        top_k: int | None = None,
        min_similarity: float | None = None,
    ) -> RetrievalResult:
        """Retrieve clauses relevant to a claim.

        Args:
            claim: Structured claim information or a mapping that validates
                against :class:`ClaimRAGInput`.
            top_k: Maximum number of clauses to return. Defaults to the claim
                value or ``RAG_TOP_K``.
            min_similarity: Minimum cosine similarity. Defaults to the claim
                value or ``RAG_MIN_SIMILARITY``.

        Returns:
            A :class:`RetrievalResult` containing ranked clauses, exclusions
            and coverage conditions.
        """
        claim_model = (
            claim
            if isinstance(claim, ClaimRAGInput)
            else ClaimRAGInput.model_validate(claim)
        )
        limit = top_k or claim_model.top_k or self.settings.default_top_k
        threshold = (
            min_similarity
            if min_similarity is not None
            else claim_model.min_similarity
            if claim_model.min_similarity is not None
            else self.settings.min_similarity
        )

        queries = self.build_queries(claim_model)
        merged: dict[str, RetrievedClause] = {}
        warnings: list[str] = []

        self._ensure_schema()
        candidate_limit = limit
        if self.settings.hybrid_enabled:
            candidate_limit = max(
                limit,
                limit * max(self.settings.hybrid_candidate_multiplier, 1),
            )

        for query in queries:
            try:
                matches = self.semantic_search(
                    policy_id=claim_model.policy_id,
                    query=query,
                    top_k=candidate_limit,
                    min_similarity=threshold,
                )
            except RetrievalError as exc:
                logger.error("Policy retrieval failed: %s", exc)
                raise

            for clause in matches:
                existing = merged.get(clause.chunk_id)
                semantic_score = clause.semantic_score or clause.similarity_score
                existing_score = (
                    existing.semantic_score or existing.similarity_score
                    if existing
                    else float("-inf")
                )
                if existing is None or semantic_score > existing_score:
                    merged[clause.chunk_id] = clause

        semantic_clauses = sorted(
            merged.values(),
            key=lambda item: item.semantic_score or item.similarity_score,
            reverse=True,
        )

        if self.settings.hybrid_enabled:
            lexical_query = self.build_lexical_query(claim_model)
            try:
                lexical_clauses = self.lexical_search(
                    policy_id=claim_model.policy_id,
                    query=lexical_query,
                    top_k=candidate_limit,
                    min_score=self.settings.lexical_min_score,
                )
            except RetrievalError as exc:
                logger.warning("Lexical retrieval failed; using semantic only: %s", exc)
                warnings.append(
                    "Lexical retrieval was unavailable; semantic results were used."
                )
                lexical_clauses = []

            if lexical_clauses:
                clauses = self._fuse_results(
                    semantic_clauses, lexical_clauses, limit
                )
            else:
                if semantic_clauses:
                    warnings.append(
                        "Lexical retrieval returned no keyword matches; semantic "
                        "results were used."
                    )
                clauses = self._mark_semantic(semantic_clauses[:limit])
        else:
            clauses = self._mark_semantic(semantic_clauses[:limit])

        for clause in clauses:
            if clause.category == "general":
                clause.category = classify_clause(clause.content)

        if not clauses:
            warnings.append(
                "No policy clauses matched the claim. The policy may not be "
                "indexed, or the configured similarity threshold may be too high."
            )

        exclusions = [
            clause for clause in clauses if clause.category == "exclusion"
        ]
        coverage_conditions = [
            clause
            for clause in clauses
            if clause.category in {"coverage", "condition", "deductible"}
        ]

        return RetrievalResult(
            claim_id=claim_model.claim_id,
            policy_id=claim_model.policy_id,
            query=queries[0] if queries else "",
            relevant_clauses=clauses,
            exclusions=exclusions,
            coverage_conditions=coverage_conditions,
            warnings=warnings,
        )

    def semantic_search(
        self,
        policy_id: str,
        query: str,
        top_k: int | None = None,
        min_similarity: float | None = None,
    ) -> list[RetrievedClause]:
        """Run a vector similarity search for a free-text query."""
        if not policy_id or not policy_id.strip():
            raise ValueError("policy_id is required")
        if not query or not query.strip():
            raise ValueError("query must be a non-empty string")

        limit = top_k or self.settings.default_top_k
        threshold = (
            self.settings.min_similarity
            if min_similarity is None
            else min_similarity
        )
        self._ensure_schema()
        try:
            embedding = self.embedding_service.embed_query(query)
            clauses = self.store.search(
                policy_id=policy_id.strip(),
                query_embedding=embedding,
                limit=limit,
                min_similarity=threshold,
            )
        except Exception as exc:
            raise RetrievalError(
                f"Could not retrieve policy clauses: {exc}"
            ) from exc
        return clauses

    def lexical_search(
        self,
        policy_id: str,
        query: str,
        top_k: int | None = None,
        min_score: float | None = None,
    ) -> list[RetrievedClause]:
        """Run a keyword (BM25/full-text) search for a free-text query."""
        if not policy_id or not policy_id.strip():
            raise ValueError("policy_id is required")
        if not query or not query.strip():
            raise ValueError("query must be a non-empty string")

        limit = top_k or self.settings.default_top_k
        threshold = (
            self.settings.lexical_min_score
            if min_score is None
            else min_score
        )
        self._ensure_schema()
        try:
            clauses = self.store.search_lexical(
                policy_id=policy_id.strip(),
                query=query,
                limit=limit,
                min_score=threshold,
            )
        except NotImplementedError as exc:
            raise RetrievalError(
                "Lexical retrieval is not supported by the configured store."
            ) from exc
        except Exception as exc:
            raise RetrievalError(
                f"Could not retrieve policy clauses lexically: {exc}"
            ) from exc
        return clauses

    def search(
        self,
        policy_id: str,
        query: str,
        top_k: int | None = None,
        min_similarity: float | None = None,
    ) -> list[RetrievedClause]:
        """Backward-compatible alias for semantic search."""
        return self.semantic_search(
            policy_id=policy_id,
            query=query,
            top_k=top_k,
            min_similarity=min_similarity,
        )

    def retrieve_for_policy(
        self,
        policy_id: str,
        query: str,
        top_k: int | None = None,
        min_similarity: float | None = None,
    ) -> list[RetrievedClause]:
        """Convenience wrapper used by services that already have a query."""
        return self.search(
            policy_id=policy_id,
            query=query,
            top_k=top_k,
            min_similarity=min_similarity,
        )

    @staticmethod
    def _mark_semantic(
        clauses: Sequence[RetrievedClause],
    ) -> list[RetrievedClause]:
        for clause in clauses:
            if clause.semantic_score is None:
                clause.semantic_score = clause.similarity_score
            clause.retrieval_method = "semantic"
        return list(clauses)

    def _fuse_results(
        self,
        semantic: Sequence[RetrievedClause],
        lexical: Sequence[RetrievedClause],
        limit: int,
    ) -> list[RetrievedClause]:
        """Fuse semantic and lexical results with RRF or weighted scores."""
        merged: dict[str, RetrievedClause] = {}
        semantic_rank: dict[str, int] = {}
        lexical_rank: dict[str, int] = {}

        for rank, clause in enumerate(semantic, start=1):
            if clause.semantic_score is None:
                clause.semantic_score = clause.similarity_score
            clause.retrieval_method = "hybrid"
            merged[clause.chunk_id] = clause
            semantic_rank[clause.chunk_id] = rank

        for rank, clause in enumerate(lexical, start=1):
            if clause.lexical_score is None:
                clause.lexical_score = clause.similarity_score
            lexical_rank[clause.chunk_id] = rank
            existing = merged.get(clause.chunk_id)
            if existing is None:
                clause.retrieval_method = "hybrid"
                merged[clause.chunk_id] = clause
            else:
                existing.lexical_score = clause.lexical_score
                existing.metadata.setdefault("lexical_document", clause.document_name)

        k = self.settings.hybrid_rrf_k
        semantic_weight = self.settings.hybrid_semantic_weight
        lexical_weight = self.settings.hybrid_lexical_weight
        semantic_max = max(
            (max(clause.semantic_score or 0.0, 0.0) for clause in semantic),
            default=0.0,
        )
        lexical_max = max(
            (max(clause.lexical_score or 0.0, 0.0) for clause in lexical),
            default=0.0,
        )
        max_rrf = (
            (semantic_weight + lexical_weight) / (k + 1)
            if k + 1 > 0
            else 1.0
        )

        for chunk_id, clause in merged.items():
            if self.settings.hybrid_fusion == "weighted":
                semantic_norm = (
                    max(clause.semantic_score or 0.0, 0.0) / semantic_max
                    if semantic_max > 0.0
                    else 0.0
                )
                lexical_norm = (
                    max(clause.lexical_score or 0.0, 0.0) / lexical_max
                    if lexical_max > 0.0
                    else 0.0
                )
                fused = (
                    self.settings.hybrid_alpha * semantic_norm
                    + (1.0 - self.settings.hybrid_alpha) * lexical_norm
                )
            else:
                fused = 0.0
                if chunk_id in semantic_rank:
                    fused += semantic_weight / (
                        k + semantic_rank[chunk_id]
                    )
                if chunk_id in lexical_rank:
                    fused += lexical_weight / (
                        k + lexical_rank[chunk_id]
                    )
                if max_rrf > 0.0:
                    fused /= max_rrf

            clause.hybrid_score = fused
            clause.similarity_score = fused
            clause.metadata["semantic_rank"] = semantic_rank.get(chunk_id)
            clause.metadata["lexical_rank"] = lexical_rank.get(chunk_id)
            clause.metadata["retrieval_methods"] = [
                method
                for method, present in (
                    ("semantic", chunk_id in semantic_rank),
                    ("lexical", chunk_id in lexical_rank),
                )
                if present
            ]

        clauses = sorted(
            merged.values(),
            key=lambda item: (
                item.hybrid_score or 0.0,
                item.semantic_score or 0.0,
                item.lexical_score or 0.0,
            ),
            reverse=True,
        )
        return clauses[:limit]

    @staticmethod
    def build_lexical_query(claim: ClaimRAGInput) -> str:
        """Build a concise keyword query for lexical (BM25/full-text) search."""
        parts = [claim.claim_type or ""]
        parts.extend(claim.questions)
        try:
            parts.append(
                json.dumps(claim.extracted_information, ensure_ascii=False, default=str)
            )
        except (TypeError, ValueError):
            parts.append(str(claim.extracted_information))
        return "\n".join(part for part in parts if part.strip())

    @staticmethod
    def build_queries(claim: ClaimRAGInput) -> list[str]:
        """Build complementary retrieval queries from one claim.

        Multiple queries improve recall: one describes the claim, one targets
        exclusions and limitations, and one targets coverage conditions. Results
        are merged and de-duplicated by chunk ID.
        """
        claim_type = claim.claim_type or "unspecified"
        information = _format_extracted_information(claim.extracted_information)
        questions = "\n".join(f"- {question}" for question in claim.questions)
        if not questions:
            questions = "- Is the claim covered by this policy?"

        base = (
            f"Claim type: {claim_type}\n"
            f"Claim information:\n{information}\n"
            f"Questions:\n{questions}"
        )
        coverage_query = (
            f"{base}\n"
            "Find policy clauses about coverage, eligible benefits, conditions, "
            "requirements, waiting periods and deductibles that apply to this claim."
        )
        exclusion_query = (
            f"{base}\n"
            "Find policy clauses about exclusions, limitations, what is not covered, "
            "ineligibility and exceptions that may apply to this claim."
        )
        return [coverage_query, exclusion_query]


__all__ = [
    "ClaimRAGInput",
    "RetrievalResult",
    "RetrievalError",
    "PolicyRetriever",
]
