"""VeriClaim RAG module: policy indexing, retrieval and policy reasoning.

The package exposes three main modules plus a small coordinator object that the
backend orchestrator can instantiate once and reuse:

    from rag import RAGModule

    rag = RAGModule()
    rag.index_file("contracts/auto-policy.pdf", policy_id="POL-001")
    result = rag.analyze(claim_payload)
    payload = result.model_dump(mode="json")

Configuration is read from environment variables; see ``indexer.py`` and
``reasoner.py`` for the full list. No credentials are hardcoded.
"""

from __future__ import annotations

from typing import Any, Mapping

from .indexer import (
    BaseVectorStore,
    DocumentLoader,
    DocumentLoadError,
    EmbeddingError,
    EmbeddingService,
    IndexBatchResult,
    IndexResult,
    LoadedPage,
    PolicyChunk,
    PolicyIndexer,
    RAGError,
    RAGSettings,
    RetrievedClause,
    SQLiteVectorStore,
    PgVectorStore,
    TextChunker,
    VectorStoreError,
    build_embedding_service,
    build_vector_store,
    classify_clause,
    lexical_terms,
    load_environment_files,
    normalise_database_url,
)
from .retriever import (
    ClaimRAGInput,
    PolicyRetriever,
    RetrievalError,
    RetrievalResult,
)
from .reasoner import (
    CoverageStatus,
    LLMClient,
    LLMError,
    LLMSettings,
    PolicyAnalysisResult,
    PolicyReasoner,
    analyze_claim,
)

__all__ = [
    "RAGModule",
    "RAGSettings",
    "RAGError",
    "DocumentLoadError",
    "EmbeddingError",
    "VectorStoreError",
    "RetrievalError",
    "LLMError",
    "ClaimRAGInput",
    "RetrievalResult",
    "PolicyAnalysisResult",
    "PolicyIndexer",
    "PolicyRetriever",
    "PolicyReasoner",
    "LLMSettings",
    "LLMClient",
    "CoverageStatus",
    "IndexResult",
    "IndexBatchResult",
    "RetrievedClause",
    "PolicyChunk",
    "LoadedPage",
    "DocumentLoader",
    "TextChunker",
    "EmbeddingService",
    "BaseVectorStore",
    "PgVectorStore",
    "SQLiteVectorStore",
    "build_embedding_service",
    "build_vector_store",
    "classify_clause",
    "lexical_terms",
    "normalise_database_url",
    "load_environment_files",
    "analyze_claim",
]


class RAGModule:
    """Facade used by the VeriClaim backend orchestrator.

    Indexing, retrieval and reasoning components are created lazily so creating
    the module does not load the embedding model or connect to the database.
    """

    def __init__(
        self,
        settings: RAGSettings | None = None,
        llm_settings: LLMSettings | None = None,
    ) -> None:
        self.settings = settings or RAGSettings.from_env()
        self.llm_settings = llm_settings or LLMSettings.from_env()
        self._embedding_service: EmbeddingService | None = None
        self._store: BaseVectorStore | None = None
        self._indexer: PolicyIndexer | None = None
        self._retriever: PolicyRetriever | None = None
        self._reasoner: PolicyReasoner | None = None

    @property
    def embedding_service(self) -> EmbeddingService:
        if self._embedding_service is None:
            self._embedding_service = build_embedding_service(self.settings)
        return self._embedding_service

    @property
    def store(self) -> BaseVectorStore:
        if self._store is None:
            self._store = build_vector_store(
                self.settings, self.embedding_service.dimensions
            )
        return self._store

    @property
    def indexer(self) -> PolicyIndexer:
        if self._indexer is None:
            self._indexer = PolicyIndexer(
                settings=self.settings,
                embedding_service=self.embedding_service,
                store=self.store,
            )
        return self._indexer

    @property
    def retriever(self) -> PolicyRetriever:
        if self._retriever is None:
            self._retriever = PolicyRetriever(
                settings=self.settings,
                embedding_service=self.embedding_service,
                store=self.store,
            )
        return self._retriever

    @property
    def reasoner(self) -> PolicyReasoner:
        if self._reasoner is None:
            self._reasoner = PolicyReasoner(
                settings=self.settings,
                llm_settings=self.llm_settings,
                retriever=self.retriever,
            )
        return self._reasoner

    def index_file(
        self,
        path: str,
        policy_id: str,
        document_id: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> IndexResult:
        """Index a single PDF, TXT or Markdown policy document."""
        return self.indexer.index_file(
            path=path,
            policy_id=policy_id,
            document_id=document_id,
            metadata=metadata,
        )

    def index_text(
        self,
        text: str,
        policy_id: str,
        document_id: str | None = None,
        document_name: str = "inline-policy.txt",
        metadata: Mapping[str, Any] | None = None,
    ) -> IndexResult:
        """Index policy text supplied directly by an application."""
        return self.indexer.index_text(
            text=text,
            policy_id=policy_id,
            document_id=document_id,
            document_name=document_name,
            metadata=metadata,
        )

    def index_directory(
        self,
        directory: str,
        policy_id: str,
        metadata: Mapping[str, Any] | None = None,
    ) -> IndexBatchResult:
        """Index every supported policy document in a directory."""
        return self.indexer.index_directory(
            directory=directory, policy_id=policy_id, metadata=metadata
        )

    def retrieve(
        self,
        claim: ClaimRAGInput | Mapping[str, Any],
        top_k: int | None = None,
        min_similarity: float | None = None,
    ) -> RetrievalResult:
        """Retrieve policy clauses relevant to a claim."""
        return self.retriever.retrieve(
            claim=claim, top_k=top_k, min_similarity=min_similarity
        )

    def analyze(
        self, claim: ClaimRAGInput | Mapping[str, Any]
    ) -> PolicyAnalysisResult:
        """Retrieve policy evidence and analyze claim coverage with the LLM."""
        return self.reasoner.analyze(claim)
