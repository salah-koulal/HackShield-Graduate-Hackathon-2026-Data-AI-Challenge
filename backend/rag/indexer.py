"""Policy document indexing for the VeriClaim RAG module.

This module loads insurance policy documents (PDF, TXT and Markdown), splits
their text into meaningful chunks, embeds each chunk with Sentence Transformers
and stores the chunks in PostgreSQL with the ``pgvector`` extension.

A local SQLite fallback is provided so the module remains usable without a
PostgreSQL server. The fallback performs cosine similarity in Python and is
intended for development and tests only; PostgreSQL + pgvector is the primary
production backend.

Required runtime packages (install separately, for example with pip/uv):
    sentence-transformers, psycopg[binary], pgvector (database extension),
    pypdf (for PDF files), langchain-text-splitters (optional).

Environment variables
---------------------
DATABASE_URL / RAG_DATABASE_URL
    Database connection string. ``postgresql+psycopg://`` and ``postgres://``
    forms are normalised automatically.
RAG_VECTOR_STORE
    ``auto`` (default), ``pgvector`` or ``sqlite``.
RAG_EMBEDDING_MODEL
    Sentence Transformers model name (default ``all-MiniLM-L6-v2``).
RAG_EMBEDDING_DIMENSIONS
    Optional embedding dimension. Detected from the model when omitted.
RAG_EMBEDDING_BACKEND
    ``sentence-transformers`` (default) or ``hashing``.
RAG_ALLOW_HASHING_FALLBACK
    Set to ``0`` to fail instead of using the deterministic hashing fallback
    when Sentence Transformers is not installed.
RAG_TABLE_NAME / RAG_DB_SCHEMA
    Table and schema used for the policy chunks.
RAG_CHUNK_SIZE / RAG_CHUNK_OVERLAP
    Text chunking parameters.
RAG_SQLITE_PATH
    Optional explicit path for the SQLite fallback database.
RAG_HYBRID_ENABLED
    Enable semantic + lexical hybrid retrieval (default ``true``).
RAG_HYBRID_FUSION
    ``rrf`` (default) for Reciprocal Rank Fusion or ``weighted``.
RAG_HYBRID_ALPHA
    Semantic weight for weighted fusion (default ``0.6``).
RAG_HYBRID_RRF_K
    RRF rank constant (default ``60``).
RAG_HYBRID_CANDIDATES
    Candidate multiplier per retrieval method (default ``4``).
RAG_HYBRID_SEMANTIC_WEIGHT / RAG_HYBRID_LEXICAL_WEIGHT
    Weights used by RRF fusion.
RAG_LEXICAL_MIN_SCORE
    Minimum lexical score for PostgreSQL full-text or SQLite BM25 results.
RAG_LEXICAL_LANGUAGE
    PostgreSQL text-search configuration (default ``english``; use ``french``
    for French policies).
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
import sqlite3
from abc import ABC, abstractmethod
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Mapping, Sequence

from pydantic import BaseModel, Field, computed_field, field_validator

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".md"}
_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_CLAUSE_RE = re.compile(
    r"\b(?:clause|article|section)\s+([A-Z]{1,4}-?\d{1,4}(?:\.\d+)*)",
    re.IGNORECASE,
)
_SHORT_CLAUSE_RE = re.compile(r"\b([A-Z]-\d{2,4}(?:\.\d+)*)\b")
_HEADING_RE = re.compile(
    r"(?m)^(?P<line>#{1,6}\s*[^\n]+|(?:CLAUSE|ARTICLE|SECTION)\s+[^\n]+)\s*$",
    re.IGNORECASE,
)

_CATEGORY_PATTERNS: dict[str, tuple[re.Pattern[str], ...]] = {
    "exclusion": (
        re.compile(r"\bexclu(ded|sion|de)\b", re.IGNORECASE),
        re.compile(r"\bnot\s+covered\b", re.IGNORECASE),
        re.compile(r"\bdoes\s+not\s+cover\b", re.IGNORECASE),
        re.compile(r"\bnot\s+insured\b", re.IGNORECASE),
        re.compile(r"\bexcept(?:ion|ions)?\b", re.IGNORECASE),
        re.compile(r"\bnot\s+eligible\b", re.IGNORECASE),
    ),
    "deductible": (
        re.compile(r"\bdeductible\b", re.IGNORECASE),
        re.compile(r"\bfranchise\b", re.IGNORECASE),
        re.compile(r"\bexcess\b", re.IGNORECASE),
    ),
    "fraud": (
        re.compile(r"\bfraud\b", re.IGNORECASE),
        re.compile(r"\bmisrepresent", re.IGNORECASE),
        re.compile(r"\bcontradiction", re.IGNORECASE),
    ),
    "condition": (
        re.compile(r"\bcondition", re.IGNORECASE),
        re.compile(r"\brequirement", re.IGNORECASE),
        re.compile(r"\bwaiting\s+period\b", re.IGNORECASE),
        re.compile(r"\bmust\s+(?:provide|notify|report|declare)\b", re.IGNORECASE),
        re.compile(r"\bevidence\b", re.IGNORECASE),
    ),
    "coverage": (
        re.compile(r"\bcover(?:ed|age|s)?\b", re.IGNORECASE),
        re.compile(r"\binsured\b", re.IGNORECASE),
        re.compile(r"\bindemnif", re.IGNORECASE),
        re.compile(r"\bbenefit\b", re.IGNORECASE),
        re.compile(r"\beligible\b", re.IGNORECASE),
    ),
}


class RAGError(Exception):
    """Base exception for RAG module failures."""


class DocumentLoadError(RAGError):
    """Raised when a policy document cannot be read or contains no text."""


class EmbeddingError(RAGError):
    """Raised when text embeddings cannot be generated."""


class VectorStoreError(RAGError):
    """Raised when the vector store cannot be used."""


_ENV_FILES_LOADED = False


def _load_env_file(path: Path) -> None:
    """Load a simple KEY=VALUE ``.env`` file without overriding real env vars."""
    if not path.is_file():
        return
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("\"'")
        if key and key not in os.environ:
            os.environ[key] = value


def load_environment_files() -> None:
    """Load project-level ``.env`` files once, if they exist.

    Existing environment variables always take precedence. Both the repository
    root ``.env`` (LLM and service settings) and ``backend/.env`` (database and
    upload settings) are considered.
    """
    global _ENV_FILES_LOADED
    if _ENV_FILES_LOADED:
        return
    _ENV_FILES_LOADED = True
    module_dir = Path(__file__).resolve().parent
    _load_env_file(module_dir.parent.parent / ".env")
    _load_env_file(module_dir.parent / ".env")


def _env_str(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name)
    return value.strip() if value and value.strip() else default


def _env_int(name: str, default: int | None = None) -> int | None:
    value = _env_str(name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise RAGError(f"{name} must be an integer.") from exc


def _env_float(name: str, default: float | None = None) -> float | None:
    value = _env_str(name)
    if value is None:
        return default
    try:
        return float(value)
    except ValueError as exc:
        raise RAGError(f"{name} must be a number.") from exc


def _env_bool(name: str, default: bool = False) -> bool:
    value = _env_str(name)
    if value is None:
        return default
    return value.lower() not in {"0", "false", "no", "off"}


class RAGSettings(BaseModel):
    """Configuration for indexing and retrieval.

    Values are read from environment variables by :meth:`from_env`. Explicit
    constructor arguments are useful for tests and for the backend orchestrator.
    """

    database_url: str = "postgresql://postgres:password@localhost:5432/insurance_db"
    vector_store: str = "auto"
    table_name: str = "rag_policy_chunks"
    db_schema: str = "public"
    sqlite_path: str | None = None
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dimensions: int | None = None
    embedding_backend: str = "sentence-transformers"
    embedding_device: str | None = None
    allow_hashing_fallback: bool = True
    chunk_size: int = 800
    chunk_overlap: int = 150
    default_top_k: int = 8
    min_similarity: float = 0.0
    postgres_connect_timeout: int = 10
    hybrid_enabled: bool = True
    hybrid_fusion: str = "rrf"
    hybrid_alpha: float = 0.6
    hybrid_rrf_k: int = 60
    hybrid_candidate_multiplier: int = 4
    hybrid_semantic_weight: float = 1.0
    hybrid_lexical_weight: float = 1.0
    lexical_min_score: float = 0.0
    lexical_language: str = "english"

    @field_validator("table_name", "db_schema", "lexical_language")
    @classmethod
    def _validate_identifier(cls, value: str) -> str:
        if not _IDENTIFIER_RE.match(value):
            raise ValueError(f"Invalid SQL identifier: {value!r}")
        return value

    @field_validator("vector_store")
    @classmethod
    def _validate_store(cls, value: str) -> str:
        value = value.lower().strip()
        if value not in {"auto", "pgvector", "sqlite"}:
            raise ValueError("vector_store must be one of: auto, pgvector, sqlite")
        return value

    @field_validator("embedding_backend")
    @classmethod
    def _validate_embedding_backend(cls, value: str) -> str:
        value = value.lower().strip().replace("_", "-")
        if value not in {"sentence-transformers", "hashing"}:
            raise ValueError(
                "embedding_backend must be 'sentence-transformers' or 'hashing'"
            )
        return value

    @field_validator("chunk_overlap")
    @classmethod
    def _validate_overlap(cls, value: int) -> int:
        if value < 0:
            raise ValueError("chunk_overlap must be non-negative")
        return value

    @field_validator("hybrid_fusion")
    @classmethod
    def _validate_fusion(cls, value: str) -> str:
        value = value.lower().strip()
        if value not in {"rrf", "weighted"}:
            raise ValueError("hybrid_fusion must be 'rrf' or 'weighted'")
        return value

    @field_validator("hybrid_alpha")
    @classmethod
    def _validate_alpha(cls, value: float) -> float:
        if not 0.0 <= value <= 1.0:
            raise ValueError("hybrid_alpha must be between 0 and 1")
        return value

    @field_validator(
        "hybrid_rrf_k", "hybrid_candidate_multiplier", "hybrid_semantic_weight",
        "hybrid_lexical_weight",
    )
    @classmethod
    def _validate_positive(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("Hybrid retrieval parameters must be positive")
        return value

    @classmethod
    def from_env(cls) -> "RAGSettings":
        """Build settings from environment variables with safe defaults."""
        load_environment_files()
        database_url = (
            _env_str("RAG_DATABASE_URL")
            or _env_str("DATABASE_URL")
            or "postgresql://postgres:password@localhost:5432/insurance_db"
        )
        return cls(
            database_url=database_url,
            vector_store=_env_str("RAG_VECTOR_STORE", "auto") or "auto",
            table_name=_env_str("RAG_TABLE_NAME", "rag_policy_chunks")
            or "rag_policy_chunks",
            db_schema=_env_str("RAG_DB_SCHEMA", "public") or "public",
            sqlite_path=_env_str("RAG_SQLITE_PATH"),
            embedding_model=_env_str(
                "RAG_EMBEDDING_MODEL",
                "sentence-transformers/all-MiniLM-L6-v2",
            )
            or "sentence-transformers/all-MiniLM-L6-v2",
            embedding_dimensions=_env_int("RAG_EMBEDDING_DIMENSIONS"),
            embedding_backend=_env_str(
                "RAG_EMBEDDING_BACKEND", "sentence-transformers"
            )
            or "sentence-transformers",
            embedding_device=_env_str("RAG_EMBEDDING_DEVICE"),
            allow_hashing_fallback=_env_bool(
                "RAG_ALLOW_HASHING_FALLBACK", True
            ),
            chunk_size=_env_int("RAG_CHUNK_SIZE", 800) or 800,
            chunk_overlap=_env_int("RAG_CHUNK_OVERLAP", 150) or 150,
            default_top_k=_env_int("RAG_TOP_K", 8) or 8,
            min_similarity=_env_float("RAG_MIN_SIMILARITY", 0.0) or 0.0,
            postgres_connect_timeout=_env_int("RAG_PG_CONNECT_TIMEOUT", 10) or 10,
            hybrid_enabled=_env_bool("RAG_HYBRID_ENABLED", True),
            hybrid_fusion=_env_str("RAG_HYBRID_FUSION", "rrf") or "rrf",
            hybrid_alpha=_env_float("RAG_HYBRID_ALPHA", 0.6),
            hybrid_rrf_k=_env_int("RAG_HYBRID_RRF_K", 60) or 60,
            hybrid_candidate_multiplier=_env_int("RAG_HYBRID_CANDIDATES", 4)
            or 4,
            hybrid_semantic_weight=_env_float(
                "RAG_HYBRID_SEMANTIC_WEIGHT", 1.0
            ),
            hybrid_lexical_weight=_env_float(
                "RAG_HYBRID_LEXICAL_WEIGHT", 1.0
            ),
            lexical_min_score=_env_float("RAG_LEXICAL_MIN_SCORE", 0.0),
            lexical_language=_env_str("RAG_LEXICAL_LANGUAGE", "english")
            or "english",
        )


class LoadedPage(BaseModel):
    """A page or whole-document text extracted from a policy file."""

    text: str
    page_number: int | None = None
    source_path: str
    document_name: str


class PolicyChunk(BaseModel):
    """A chunk of policy text ready to be embedded and stored."""

    chunk_id: str
    policy_id: str
    document_id: str
    document_name: str
    source_path: str
    page_number: int | None = None
    chunk_index: int
    clause_id: str | None = None
    section: str | None = None
    content: str
    category: str = "general"
    metadata: dict[str, Any] = Field(default_factory=dict)
    embedding: list[float] | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def reference(self) -> str:
        """Stable human-readable citation for this chunk."""
        return self.clause_id or self.chunk_id


class RetrievedClause(BaseModel):
    """A policy clause returned by a vector similarity search."""

    chunk_id: str
    policy_id: str
    document_id: str
    document_name: str
    source_path: str | None = None
    page_number: int | None = None
    clause_id: str | None = None
    section: str | None = None
    content: str
    category: str = "general"
    similarity_score: float = 0.0
    semantic_score: float | None = None
    lexical_score: float | None = None
    hybrid_score: float | None = None
    retrieval_method: str = "semantic"
    metadata: dict[str, Any] = Field(default_factory=dict)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def reference(self) -> str:
        """Citation identifier used by the reasoner and orchestrator."""
        return self.clause_id or self.chunk_id


class IndexResult(BaseModel):
    """Summary returned after indexing one policy document."""

    policy_id: str
    document_id: str
    document_name: str
    source_path: str
    pages: int
    chunks_indexed: int


class IndexBatchResult(BaseModel):
    """Summary returned after indexing a directory of documents."""

    results: list[IndexResult] = Field(default_factory=list)
    errors: list[dict[str, str]] = Field(default_factory=list)


def normalise_database_url(url: str) -> str:
    """Convert SQLAlchemy-style URLs into a psycopg-compatible DSN."""
    if url.startswith("postgresql+") or url.startswith("postgres+"):
        return "postgresql://" + url.split("://", 1)[1]
    if url.startswith("postgres://"):
        return "postgresql://" + url[len("postgres://") :]
    return url


def classify_clause(text: str) -> str:
    """Classify a policy chunk into a coarse category.

    The category is intentionally lightweight and deterministic. It helps the
    retriever return coverage conditions and exclusions separately without
    relying on an LLM for indexing.
    """
    for category in ("exclusion", "deductible", "fraud", "condition", "coverage"):
        if any(pattern.search(text) for pattern in _CATEGORY_PATTERNS[category]):
            return category
    return "general"


def _extract_clause_id(text: str) -> str | None:
    match = _CLAUSE_RE.search(text) or _SHORT_CLAUSE_RE.search(text)
    return match.group(1).upper() if match else None


def _extract_heading(text: str) -> str | None:
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            return stripped.lstrip("#").strip()
        if re.match(r"^(clause|article|section)\b", stripped, re.IGNORECASE):
            return stripped
    return None


def _clean_text(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


class DocumentLoader:
    """Load PDF, TXT and Markdown policy documents into text pages."""

    def load(self, path: str | Path) -> list[LoadedPage]:
        """Extract text from a supported policy document.

        Raises:
            DocumentLoadError: If the file is missing, unsupported, unreadable
                or contains no extractable text.
        """
        file_path = Path(path)
        if not file_path.exists() or not file_path.is_file():
            raise DocumentLoadError(f"Policy document not found: {file_path}")

        suffix = file_path.suffix.lower()
        if suffix not in SUPPORTED_EXTENSIONS:
            raise DocumentLoadError(
                f"Unsupported document type {suffix!r}. "
                f"Supported types: {sorted(SUPPORTED_EXTENSIONS)}"
            )

        if suffix == ".pdf":
            pages = self._load_pdf(file_path)
        else:
            pages = self._load_text(file_path)

        pages = [page for page in pages if _clean_text(page.text)]
        if not pages:
            raise DocumentLoadError(
                f"No extractable text found in policy document: {file_path}"
            )
        return pages

    def _load_text(self, path: Path) -> list[LoadedPage]:
        try:
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                text = path.read_text(encoding="latin-1")
        except OSError as exc:
            raise DocumentLoadError(f"Cannot read {path}: {exc}") from exc
        return [
            LoadedPage(
                text=_clean_text(text),
                page_number=1,
                source_path=str(path.resolve()),
                document_name=path.name,
            )
        ]

    def _load_pdf(self, path: Path) -> list[LoadedPage]:
        try:
            from pypdf import PdfReader
        except ImportError:
            try:
                from PyPDF2 import PdfReader  # type: ignore[no-redef]
            except ImportError as exc:
                raise DocumentLoadError(
                    "PDF indexing requires the 'pypdf' package. "
                    "Install it with: pip install pypdf"
                ) from exc

        try:
            reader = PdfReader(str(path))
        except Exception as exc:
            raise DocumentLoadError(f"Cannot open PDF {path}: {exc}") from exc

        pages: list[LoadedPage] = []
        for index, pdf_page in enumerate(reader.pages, start=1):
            try:
                text = pdf_page.extract_text() or ""
            except Exception as exc:
                logger.warning("Could not extract page %s from %s: %s", index, path, exc)
                text = ""
            pages.append(
                LoadedPage(
                    text=_clean_text(text),
                    page_number=index,
                    source_path=str(path.resolve()),
                    document_name=path.name,
                )
            )
        return pages


class TextChunker:
    """Split loaded pages into overlapping policy chunks."""

    def __init__(self, settings: RAGSettings | None = None) -> None:
        self.settings = settings or RAGSettings.from_env()
        self._splitter = self._build_splitter()

    def _build_splitter(self) -> Any:
        try:
            from langchain_text_splitters import RecursiveCharacterTextSplitter
        except ImportError:
            try:
                from langchain.text_splitter import (  # type: ignore[no-redef]
                    RecursiveCharacterTextSplitter,
                )
            except ImportError:
                return None

        return RecursiveCharacterTextSplitter(
            chunk_size=self.settings.chunk_size,
            chunk_overlap=self.settings.chunk_overlap,
            separators=["\n\n", "\n", ". ", "; ", " ", ""],
            length_function=len,
        )

    def chunk_page(
        self,
        page: LoadedPage,
        policy_id: str,
        document_id: str,
        start_index: int = 0,
        extra_metadata: Mapping[str, Any] | None = None,
    ) -> list[PolicyChunk]:
        """Chunk a page while preserving clause IDs and section headings."""
        chunks: list[PolicyChunk] = []
        chunk_index = start_index
        base_metadata = dict(extra_metadata or {})

        for clause_id, section, segment in self._segment_text(page.text):
            pieces = self._split(segment)
            for piece in pieces:
                content = _clean_text(piece)
                if not content:
                    continue
                metadata = {
                    **base_metadata,
                    "document_id": document_id,
                    "document_name": page.document_name,
                    "source_path": page.source_path,
                    "page_number": page.page_number,
                    "chunk_index": chunk_index,
                    "section": section,
                    "category": classify_clause(content),
                }
                chunk = PolicyChunk(
                    chunk_id=self._chunk_id(
                        policy_id, document_id, page.page_number, chunk_index, content
                    ),
                    policy_id=policy_id,
                    document_id=document_id,
                    document_name=page.document_name,
                    source_path=page.source_path,
                    page_number=page.page_number,
                    chunk_index=chunk_index,
                    clause_id=clause_id or _extract_clause_id(content),
                    section=section,
                    content=content,
                    category=classify_clause(content),
                    metadata=metadata,
                )
                chunks.append(chunk)
                chunk_index += 1
        return chunks

    def _segment_text(self, text: str) -> list[tuple[str | None, str | None, str]]:
        headings = list(_HEADING_RE.finditer(text))
        if not headings:
            return [(None, None, text)]

        segments: list[tuple[str | None, str | None, str]] = []
        first_start = headings[0].start()
        if first_start > 0 and text[:first_start].strip():
            segments.append((None, None, text[:first_start]))

        for index, match in enumerate(headings):
            start = match.start()
            end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
            segment = text[start:end].strip()
            if not segment:
                continue
            heading = match.group("line")
            clause_id = _extract_clause_id(heading)
            section = heading.lstrip("#").strip()
            segments.append((clause_id, section, segment))
        return segments

    def _split(self, text: str) -> list[str]:
        if self._splitter is not None:
            try:
                return list(self._splitter.split_text(text))
            except Exception as exc:  # pragma: no cover - defensive
                logger.warning("LangChain splitter failed, using fallback: %s", exc)
        return _simple_chunk(
            text, self.settings.chunk_size, self.settings.chunk_overlap
        )

    @staticmethod
    def _chunk_id(
        policy_id: str,
        document_id: str,
        page_number: int | None,
        chunk_index: int,
        content: str,
    ) -> str:
        raw = f"{policy_id}|{document_id}|{page_number}|{chunk_index}|{content[:256]}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _simple_chunk(text: str, size: int, overlap: int) -> list[str]:
    """Deterministic fallback chunker used when LangChain is unavailable."""
    if size <= 0 or len(text) <= size:
        return [text]

    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    units: list[str] = []
    for paragraph in paragraphs:
        if len(paragraph) <= size:
            units.append(paragraph)
        else:
            units.extend(
                paragraph[i : i + size]
                for i in range(0, len(paragraph), max(size - overlap, 1))
            )

    chunks: list[str] = []
    current = ""
    for unit in units:
        candidate = f"{current}\n\n{unit}".strip() if current else unit
        if len(candidate) <= size:
            current = candidate
            continue
        if current:
            chunks.append(current)
        current = unit
    if current:
        chunks.append(current)

    if overlap <= 0 or len(chunks) < 2:
        return chunks

    overlapped = [chunks[0]]
    for previous, current_chunk in zip(chunks, chunks[1:]):
        prefix = previous[-overlap:] if overlap < len(previous) else previous
        overlapped.append(f"{prefix}\n{current_chunk}".strip())
    return overlapped


class HashingEmbeddingService:
    """Deterministic offline embedding fallback.

    This is not a replacement for Sentence Transformers. It only exists so the
    RAG pipeline can be exercised in environments where the model cannot be
    downloaded. Production deployments should use Sentence Transformers.
    """

    def __init__(self, dimensions: int = 384) -> None:
        self.dimensions = dimensions

    def encode(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        tokens = re.findall(r"[a-z0-9]+", text.lower())
        features = list(tokens)
        features.extend(
            "".join(tokens[i : i + 3])
            for i in range(max(len(tokens) - 2, 0))
            if len(tokens[i : i + 3]) == 3
        )
        for feature in features:
            digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
            value = int.from_bytes(digest, "big")
            index = value % self.dimensions
            sign = 1.0 if (value >> 63) & 1 else -1.0
            vector[index] += sign
        norm = math.sqrt(sum(value * value for value in vector))
        if norm:
            vector = [value / norm for value in vector]
        return vector


class EmbeddingService:
    """Generate embeddings with Sentence Transformers.

    The model is loaded lazily on first use. If Sentence Transformers is not
    installed and ``allow_hashing_fallback`` is true, a deterministic hashing
    embedder is used and a warning is logged.
    """

    def __init__(
        self,
        model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
        dimensions: int | None = None,
        backend: str = "sentence-transformers",
        device: str | None = None,
        allow_hashing_fallback: bool = True,
        batch_size: int = 32,
    ) -> None:
        self.model_name = model_name
        self.device = device
        self.batch_size = batch_size
        self._backend = backend.lower().replace("_", "-")
        self._dimensions = dimensions
        self._model: Any = None
        self._hashing: HashingEmbeddingService | None = None
        self._allow_hashing_fallback = allow_hashing_fallback

    @property
    def backend(self) -> str:
        """Backend actually in use (resolved after the first embedding)."""
        return self._backend

    @property
    def dimensions(self) -> int:
        """Embedding dimension, loading the model when necessary."""
        if self._dimensions is not None:
            return self._dimensions
        self._ensure_model()
        if self._hashing is not None:
            self._dimensions = self._hashing.dimensions
        elif self._model is not None:
            dimension = self._model.get_sentence_embedding_dimension()
            self._dimensions = int(dimension)
        if self._dimensions is None:
            raise EmbeddingError("Could not determine embedding dimensions.")
        return self._dimensions

    def _ensure_model(self) -> None:
        if self._model is not None or self._hashing is not None:
            return
        if self._backend == "hashing":
            self._hashing = HashingEmbeddingService(self._dimensions or 384)
            return
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            if not self._allow_hashing_fallback:
                raise EmbeddingError(
                    "Sentence Transformers is not installed. Install it with: "
                    "pip install sentence-transformers"
                ) from exc
            logger.warning(
                "sentence-transformers is unavailable; using deterministic hashing "
                "embeddings. Retrieval quality will be reduced."
            )
            self._backend = "hashing"
            self._hashing = HashingEmbeddingService(self._dimensions or 384)
            return

        try:
            self._model = SentenceTransformer(self.model_name, device=self.device)
        except Exception as exc:
            if not self._allow_hashing_fallback:
                raise EmbeddingError(
                    f"Could not load embedding model {self.model_name!r}: {exc}"
                ) from exc
            logger.warning(
                "Could not load Sentence Transformers model %r (%s); using "
                "deterministic hashing embeddings.",
                self.model_name,
                exc,
            )
            self._backend = "hashing"
            self._hashing = HashingEmbeddingService(self._dimensions or 384)

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed a batch of texts, returning one vector per input."""
        if not texts:
            return []
        vectors = [self._embed_batch(list(texts[i : i + self.batch_size]))
                   for i in range(0, len(texts), self.batch_size)]
        return [vector for batch in vectors for vector in batch]

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query string."""
        vectors = self._embed_batch([text])
        if not vectors:
            raise EmbeddingError("Failed to embed query.")
        return vectors[0]

    def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        self._ensure_model()
        if self._hashing is not None:
            vectors = self._hashing.encode(texts)
        else:
            try:
                encoded = self._model.encode(
                    texts,
                    batch_size=self.batch_size,
                    normalize_embeddings=True,
                    show_progress_bar=False,
                    convert_to_numpy=True,
                )
                vectors = encoded.tolist()
                if texts and vectors and isinstance(vectors[0], float):
                    vectors = [vectors]
            except Exception as exc:
                raise EmbeddingError(f"Embedding generation failed: {exc}") from exc

        dimension = self._dimensions
        if dimension is not None:
            for vector in vectors:
                if len(vector) != dimension:
                    raise EmbeddingError(
                        "Embedding dimension mismatch: configured "
                        f"{dimension}, received {len(vector)}. Set "
                        "RAG_EMBEDDING_DIMENSIONS to match the model."
                    )
        return vectors


def build_embedding_service(settings: RAGSettings | None = None) -> EmbeddingService:
    """Create an embedding service from settings."""
    settings = settings or RAGSettings.from_env()
    return EmbeddingService(
        model_name=settings.embedding_model,
        dimensions=settings.embedding_dimensions,
        backend=settings.embedding_backend,
        device=settings.embedding_device,
        allow_hashing_fallback=settings.allow_hashing_fallback,
    )


_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "but", "by",
    "can", "could", "did", "do", "does", "for", "from", "had", "has", "have",
    "he", "her", "here", "him", "his", "how", "i", "if", "in", "into", "is",
    "it", "its", "may", "me", "might", "must", "my", "no", "not", "of", "on",
    "or", "our", "shall", "she", "should", "so", "than", "that", "the", "their",
    "them", "then", "there", "these", "they", "this", "those", "to", "under",
    "up", "us", "was", "we", "were", "what", "when", "where", "which", "who",
    "why", "will", "with", "would", "you", "your",
}


def lexical_terms(text: str, *, remove_stopwords: bool = True) -> list[str]:
    """Tokenize text for lexical retrieval.

    Tokens are lower-case alphanumeric words. Stopwords and one-character tokens
    are removed unless ``remove_stopwords`` is false.
    """
    terms = _TOKEN_RE.findall(text.lower())
    if remove_stopwords:
        terms = [
            term for term in terms if len(term) > 1 and term not in _STOPWORDS
        ]
    return terms


def _lexical_query(text: str) -> str:
    terms = _unique_preserving_order(lexical_terms(text))[:64]
    return " | ".join(terms)


def _unique_preserving_order(values: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _bm25_scores(
    query_terms: Sequence[str],
    documents: Sequence[Sequence[str]],
    *,
    k1: float = 1.5,
    b: float = 0.75,
) -> list[float]:
    """Compute BM25 scores for tokenized documents."""
    if not query_terms or not documents:
        return [0.0 for _ in documents]

    doc_count = len(documents)
    doc_lengths = [len(document) for document in documents]
    average_length = sum(doc_lengths) / doc_count if doc_count else 0.0
    if average_length <= 0:
        return [0.0 for _ in documents]

    document_frequencies = {
        term: sum(1 for document in documents if term in document)
        for term in query_terms
    }
    scores: list[float] = []
    for document, length in zip(documents, doc_lengths):
        score = 0.0
        for term in query_terms:
            frequency = document.count(term)
            if not frequency:
                continue
            document_frequency = document_frequencies[term]
            inverse_document_frequency = math.log(
                1.0 + (doc_count - document_frequency + 0.5)
                / (document_frequency + 0.5)
            )
            denominator = frequency + k1 * (
                1.0 - b + b * (length / average_length)
            )
            score += (
                inverse_document_frequency
                * (frequency * (k1 + 1.0))
                / denominator
            )
        scores.append(score)
    return scores


def _vector_literal(vector: Sequence[float]) -> str:
    return "[" + ",".join(f"{float(value):.10g}" for value in vector) + "]"


def _row_to_retrieved(
    row: Mapping[str, Any], retrieval_method: str = "semantic"
) -> RetrievedClause:
    metadata = row.get("metadata") or {}
    if isinstance(metadata, str):
        try:
            metadata = json.loads(metadata)
        except json.JSONDecodeError:
            metadata = {}
    score = float(row.get("similarity_score") or 0.0)
    return RetrievedClause(
        chunk_id=row["id"],
        policy_id=row["policy_id"],
        document_id=row["document_id"],
        document_name=row["document_name"],
        source_path=row.get("source_path"),
        page_number=row.get("page_number"),
        clause_id=row.get("clause_id"),
        section=row.get("section"),
        content=row["content"],
        category=row.get("category") or metadata.get("category") or "general",
        similarity_score=score,
        semantic_score=score if retrieval_method == "semantic" else None,
        lexical_score=score if retrieval_method == "lexical" else None,
        retrieval_method=retrieval_method,
        metadata=dict(metadata),
    )


class BaseVectorStore(ABC):
    """Interface implemented by the PostgreSQL and SQLite vector stores."""

    @abstractmethod
    def ensure_schema(self) -> None:
        """Create the extension/table/indexes if they do not exist."""

    @abstractmethod
    def replace_document(
        self, policy_id: str, document_id: str, chunks: Sequence[PolicyChunk]
    ) -> int:
        """Replace all chunks for a document and return the number stored."""

    @abstractmethod
    def search(
        self,
        policy_id: str,
        query_embedding: Sequence[float],
        limit: int = 8,
        min_similarity: float = 0.0,
    ) -> list[RetrievedClause]:
        """Return the most similar chunks for a policy."""

    def search_lexical(
        self,
        policy_id: str,
        query: str,
        limit: int = 8,
        min_score: float = 0.0,
    ) -> list[RetrievedClause]:
        """Return chunks matching query keywords (BM25/full-text search).

        Stores that do not support lexical retrieval can leave this default
        implementation; hybrid retrieval will then fall back to semantic search.
        """
        raise NotImplementedError(
            "This vector store does not implement lexical retrieval."
        )

    @abstractmethod
    def count(self, policy_id: str | None = None) -> int:
        """Count indexed chunks, optionally scoped to one policy."""

    @abstractmethod
    def list_documents(self, policy_id: str | None = None) -> list[dict[str, Any]]:
        """List indexed documents and their chunk counts."""


class PgVectorStore(BaseVectorStore):
    """PostgreSQL + pgvector vector store."""

    def __init__(self, settings: RAGSettings, dimensions: int) -> None:
        self.settings = settings
        self.dimensions = dimensions
        self.dsn = normalise_database_url(settings.database_url)
        self.table = f'"{settings.db_schema}"."{settings.table_name}"'

    def _connect(self) -> Any:
        try:
            import psycopg
        except ImportError as exc:
            raise VectorStoreError(
                "PostgreSQL storage requires 'psycopg'. Install it with: "
                "pip install 'psycopg[binary]'"
            ) from exc

        try:
            return psycopg.connect(
                self.dsn,
                autocommit=True,
                connect_timeout=self.settings.postgres_connect_timeout,
            )
        except Exception as exc:
            raise VectorStoreError(
                f"Could not connect to PostgreSQL: {exc}. Set DATABASE_URL or "
                "RAG_DATABASE_URL to a PostgreSQL + pgvector database."
            ) from exc

    def ensure_schema(self) -> None:
        vector_type = f"vector({self.dimensions})"
        index_prefix = self.settings.table_name
        language = self.settings.lexical_language
        try:
            with self._connect() as connection:
                try:
                    connection.execute("CREATE EXTENSION IF NOT EXISTS vector")
                except Exception as exc:
                    raise VectorStoreError(
                        "The pgvector extension is required. Install it and run "
                        "'CREATE EXTENSION vector;' in the target database."
                    ) from exc

                connection.execute(
                    f"""
                    CREATE TABLE IF NOT EXISTS {self.table} (
                        id TEXT PRIMARY KEY,
                        policy_id TEXT NOT NULL,
                        document_id TEXT NOT NULL,
                        document_name TEXT NOT NULL,
                        source_path TEXT,
                        page_number INTEGER,
                        chunk_index INTEGER NOT NULL,
                        clause_id TEXT,
                        section TEXT,
                        content TEXT NOT NULL,
                        category TEXT NOT NULL DEFAULT 'general',
                        metadata JSONB NOT NULL DEFAULT '{{}}'::jsonb,
                        embedding {vector_type} NOT NULL,
                        embedding_model TEXT,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
                    )
                    """
                )
                connection.execute(
                    f"CREATE INDEX IF NOT EXISTS {index_prefix}_policy_idx "
                    f"ON {self.table} (policy_id)"
                )
                try:
                    connection.execute(
                        f"CREATE INDEX IF NOT EXISTS {index_prefix}_embedding_idx "
                        f"ON {self.table} USING hnsw (embedding vector_cosine_ops)"
                    )
                except Exception as exc:  # pragma: no cover - pgvector version dependent
                    logger.warning(
                        "Could not create pgvector HNSW index (search will still "
                        "work without it): %s",
                        exc,
                    )
                try:
                    connection.execute(
                        f"CREATE INDEX IF NOT EXISTS {index_prefix}_content_fts_idx "
                        f"ON {self.table} USING GIN "
                        f"(to_tsvector('{language}', content))"
                    )
                except Exception as exc:
                    logger.warning(
                        "Could not create PostgreSQL full-text index (lexical "
                        "search will still work without it): %s",
                        exc,
                    )

                try:
                    row = connection.execute(
                        f"SELECT vector_dims(embedding) FROM {self.table} LIMIT 1"
                    ).fetchone()
                except Exception:
                    row = None
                if row and int(row[0]) != self.dimensions:
                    raise VectorStoreError(
                        "Stored embedding dimension "
                        f"({row[0]}) does not match the configured embedding model "
                        f"({self.dimensions}). Re-index with the same model or set "
                        "RAG_EMBEDDING_DIMENSIONS."
                    )
        except VectorStoreError:
            raise
        except Exception as exc:
            raise VectorStoreError(f"Could not prepare pgvector schema: {exc}") from exc

    def replace_document(
        self, policy_id: str, document_id: str, chunks: Sequence[PolicyChunk]
    ) -> int:
        rows = [self._chunk_row(chunk) for chunk in chunks]
        try:
            with self._connect() as connection:
                with connection.transaction():
                    connection.execute(
                        f"DELETE FROM {self.table} "
                        "WHERE policy_id = %s AND document_id = %s",
                        (policy_id, document_id),
                    )
                    if rows:
                        with connection.cursor() as cursor:
                            cursor.executemany(
                                f"""
                                INSERT INTO {self.table} (
                                    id, policy_id, document_id, document_name,
                                    source_path, page_number, chunk_index, clause_id,
                                    section, content, category, metadata, embedding,
                                    embedding_model
                                ) VALUES (
                                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                                    %s::jsonb, %s::vector, %s
                                )
                                ON CONFLICT (id) DO UPDATE SET
                                    policy_id = EXCLUDED.policy_id,
                                    document_id = EXCLUDED.document_id,
                                    document_name = EXCLUDED.document_name,
                                    source_path = EXCLUDED.source_path,
                                    page_number = EXCLUDED.page_number,
                                    chunk_index = EXCLUDED.chunk_index,
                                    clause_id = EXCLUDED.clause_id,
                                    section = EXCLUDED.section,
                                    content = EXCLUDED.content,
                                    category = EXCLUDED.category,
                                    metadata = EXCLUDED.metadata,
                                    embedding = EXCLUDED.embedding,
                                    embedding_model = EXCLUDED.embedding_model,
                                    updated_at = now()
                                """,
                                rows,
                            )
        except VectorStoreError:
            raise
        except Exception as exc:
            raise VectorStoreError(f"Could not store policy chunks: {exc}") from exc
        return len(rows)

    def _chunk_row(self, chunk: PolicyChunk) -> tuple[Any, ...]:
        if chunk.embedding is None:
            raise VectorStoreError(f"Chunk {chunk.chunk_id} has no embedding.")
        return (
            chunk.chunk_id,
            chunk.policy_id,
            chunk.document_id,
            chunk.document_name,
            chunk.source_path,
            chunk.page_number,
            chunk.chunk_index,
            chunk.clause_id,
            chunk.section,
            chunk.content,
            chunk.category,
            json.dumps(chunk.metadata, default=str),
            _vector_literal(chunk.embedding),
            self.settings.embedding_model,
        )

    def search(
        self,
        policy_id: str,
        query_embedding: Sequence[float],
        limit: int = 8,
        min_similarity: float = 0.0,
    ) -> list[RetrievedClause]:
        from psycopg.rows import dict_row

        query_vector = _vector_literal(query_embedding)
        try:
            with self._connect() as connection:
                with connection.cursor(row_factory=dict_row) as cursor:
                    cursor.execute(
                        f"""
                        SELECT
                            id, policy_id, document_id, document_name, source_path,
                            page_number, clause_id, section, content, category,
                            metadata,
                            1 - (embedding <=> %s::vector) AS similarity_score
                        FROM {self.table}
                        WHERE policy_id = %s
                        ORDER BY embedding <=> %s::vector
                        LIMIT %s
                        """,
                        (query_vector, policy_id, query_vector, max(limit, 1)),
                    )
                    rows = cursor.fetchall()
        except VectorStoreError:
            raise
        except Exception as exc:
            raise VectorStoreError(f"Vector search failed: {exc}") from exc

        return [
            _row_to_retrieved(row)
            for row in rows
            if float(row.get("similarity_score") or 0.0) >= min_similarity
        ]

    def search_lexical(
        self,
        policy_id: str,
        query: str,
        limit: int = 8,
        min_score: float = 0.0,
    ) -> list[RetrievedClause]:
        from psycopg.rows import dict_row

        ts_query = _lexical_query(query)
        if not ts_query:
            return []
        language = self.settings.lexical_language

        try:
            with self._connect() as connection:
                with connection.cursor(row_factory=dict_row) as cursor:
                    cursor.execute(
                        f"""
                        SELECT
                            id, policy_id, document_id, document_name, source_path,
                            page_number, clause_id, section, content, category,
                            metadata,
                            ts_rank_cd(
                                to_tsvector('{language}', content),
                                to_tsquery('{language}', %s)
                            ) AS similarity_score
                        FROM {self.table}
                        WHERE policy_id = %s
                          AND to_tsvector('{language}', content)
                              @@ to_tsquery('{language}', %s)
                        ORDER BY similarity_score DESC
                        LIMIT %s
                        """,
                        (ts_query, policy_id, ts_query, max(limit, 1)),
                    )
                    rows = cursor.fetchall()
        except VectorStoreError:
            raise
        except Exception as exc:
            raise VectorStoreError(f"Lexical search failed: {exc}") from exc

        return [
            _row_to_retrieved(row, retrieval_method="lexical")
            for row in rows
            if float(row.get("similarity_score") or 0.0) >= min_score
        ]

    def count(self, policy_id: str | None = None) -> int:
        try:
            with self._connect() as connection:
                if policy_id is None:
                    row = connection.execute(
                        f"SELECT COUNT(*) FROM {self.table}"
                    ).fetchone()
                else:
                    row = connection.execute(
                        f"SELECT COUNT(*) FROM {self.table} WHERE policy_id = %s",
                        (policy_id,),
                    ).fetchone()
        except VectorStoreError:
            raise
        except Exception as exc:
            raise VectorStoreError(f"Could not count policy chunks: {exc}") from exc
        return int(row[0]) if row else 0

    def list_documents(self, policy_id: str | None = None) -> list[dict[str, Any]]:
        query = (
            f"SELECT policy_id, document_id, document_name, COUNT(*) AS chunk_count "
            f"FROM {self.table}"
        )
        params: tuple[Any, ...] = ()
        if policy_id is not None:
            query += " WHERE policy_id = %s"
            params = (policy_id,)
        query += " GROUP BY policy_id, document_id, document_name ORDER BY policy_id"
        try:
            with self._connect() as connection:
                rows = connection.execute(query, params).fetchall()
        except VectorStoreError:
            raise
        except Exception as exc:
            raise VectorStoreError(f"Could not list indexed documents: {exc}") from exc
        return [
            {
                "policy_id": row[0],
                "document_id": row[1],
                "document_name": row[2],
                "chunk_count": int(row[3]),
            }
            for row in rows
        ]


def _sqlite_path_from_url(url: str) -> str:
    if url.startswith("sqlite:///"):
        value = url[len("sqlite:///") :]
        return value or ":memory:"
    if url.startswith("sqlite://"):
        value = url[len("sqlite://") :]
        return value or ":memory:"
    return url


class SQLiteVectorStore(BaseVectorStore):
    """Development fallback using SQLite and Python-side cosine similarity."""

    def __init__(self, settings: RAGSettings) -> None:
        path = settings.sqlite_path or _sqlite_path_from_url(settings.database_url)
        if path.startswith("postgresql"):
            path = "rag_vectors.db"
        self.path = path
        self.settings = settings
        self.table = settings.table_name
        self._memory_connection: sqlite3.Connection | None = None

    def _connect(self) -> sqlite3.Connection:
        if self.path == ":memory:":
            if self._memory_connection is None:
                self._memory_connection = sqlite3.connect(
                    ":memory:", check_same_thread=False
                )
                self._memory_connection.row_factory = sqlite3.Row
            return self._memory_connection
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        """Yield a SQLite connection, committing or rolling back and closing."""
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            if connection is not self._memory_connection:
                connection.close()

    def ensure_schema(self) -> None:
        try:
            with self._connection() as connection:
                connection.execute(
                    f"""
                    CREATE TABLE IF NOT EXISTS {self.table} (
                        id TEXT PRIMARY KEY,
                        policy_id TEXT NOT NULL,
                        document_id TEXT NOT NULL,
                        document_name TEXT NOT NULL,
                        source_path TEXT,
                        page_number INTEGER,
                        chunk_index INTEGER NOT NULL,
                        clause_id TEXT,
                        section TEXT,
                        content TEXT NOT NULL,
                        category TEXT NOT NULL DEFAULT 'general',
                        metadata TEXT NOT NULL DEFAULT '{{}}',
                        embedding TEXT NOT NULL,
                        embedding_model TEXT
                    )
                    """
                )
                connection.execute(
                    f"CREATE INDEX IF NOT EXISTS {self.table}_policy_idx "
                    f"ON {self.table} (policy_id)"
                )
        except sqlite3.Error as exc:
            raise VectorStoreError(f"Could not prepare SQLite schema: {exc}") from exc

    def replace_document(
        self, policy_id: str, document_id: str, chunks: Sequence[PolicyChunk]
    ) -> int:
        rows = []
        for chunk in chunks:
            if chunk.embedding is None:
                raise VectorStoreError(f"Chunk {chunk.chunk_id} has no embedding.")
            rows.append(
                (
                    chunk.chunk_id,
                    chunk.policy_id,
                    chunk.document_id,
                    chunk.document_name,
                    chunk.source_path,
                    chunk.page_number,
                    chunk.chunk_index,
                    chunk.clause_id,
                    chunk.section,
                    chunk.content,
                    chunk.category,
                    json.dumps(chunk.metadata, default=str),
                    json.dumps(chunk.embedding),
                    self.settings.embedding_model,
                )
            )
        try:
            with self._connection() as connection:
                connection.execute(
                    f"DELETE FROM {self.table} "
                    "WHERE policy_id = ? AND document_id = ?",
                    (policy_id, document_id),
                )
                if rows:
                    connection.executemany(
                        f"""
                        INSERT OR REPLACE INTO {self.table} (
                            id, policy_id, document_id, document_name, source_path,
                            page_number, chunk_index, clause_id, section, content,
                            category, metadata, embedding, embedding_model
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        rows,
                    )
                connection.commit()
        except sqlite3.Error as exc:
            raise VectorStoreError(f"Could not store policy chunks: {exc}") from exc
        return len(rows)

    def search(
        self,
        policy_id: str,
        query_embedding: Sequence[float],
        limit: int = 8,
        min_similarity: float = 0.0,
    ) -> list[RetrievedClause]:
        query = [float(value) for value in query_embedding]
        query_norm = math.sqrt(sum(value * value for value in query))
        try:
            with self._connection() as connection:
                rows = connection.execute(
                    f"SELECT * FROM {self.table} WHERE policy_id = ?",
                    (policy_id,),
                ).fetchall()
        except sqlite3.Error as exc:
            raise VectorStoreError(f"Vector search failed: {exc}") from exc

        matches: list[tuple[float, sqlite3.Row]] = []
        for row in rows:
            vector = json.loads(row["embedding"])
            norm = math.sqrt(sum(value * value for value in vector))
            if not norm or not query_norm:
                score = 0.0
            else:
                score = sum(a * b for a, b in zip(query, vector)) / (
                    query_norm * norm
                )
            if score >= min_similarity:
                matches.append((score, row))

        matches.sort(key=lambda item: item[0], reverse=True)
        results: list[RetrievedClause] = []
        for score, row in matches[: max(limit, 1)]:
            data = dict(row)
            data["similarity_score"] = score
            results.append(_row_to_retrieved(data))
        return results

    def search_lexical(
        self,
        policy_id: str,
        query: str,
        limit: int = 8,
        min_score: float = 0.0,
    ) -> list[RetrievedClause]:
        query_terms = _unique_preserving_order(lexical_terms(query))
        if not query_terms:
            return []

        try:
            with self._connection() as connection:
                rows = connection.execute(
                    f"SELECT * FROM {self.table} WHERE policy_id = ?",
                    (policy_id,),
                ).fetchall()
        except sqlite3.Error as exc:
            raise VectorStoreError(f"Lexical search failed: {exc}") from exc

        documents = [lexical_terms(row["content"]) for row in rows]
        scores = _bm25_scores(query_terms, documents)
        matches = [
            (score, row)
            for score, row in zip(scores, rows)
            if score >= min_score and score > 0.0
        ]
        matches.sort(key=lambda item: item[0], reverse=True)

        results: list[RetrievedClause] = []
        for score, row in matches[: max(limit, 1)]:
            data = dict(row)
            data["similarity_score"] = score
            results.append(_row_to_retrieved(data, retrieval_method="lexical"))
        return results

    def count(self, policy_id: str | None = None) -> int:
        try:
            with self._connection() as connection:
                if policy_id is None:
                    row = connection.execute(
                        f"SELECT COUNT(*) FROM {self.table}"
                    ).fetchone()
                else:
                    row = connection.execute(
                        f"SELECT COUNT(*) FROM {self.table} WHERE policy_id = ?",
                        (policy_id,),
                    ).fetchone()
        except sqlite3.Error as exc:
            raise VectorStoreError(f"Could not count policy chunks: {exc}") from exc
        return int(row[0]) if row else 0

    def list_documents(self, policy_id: str | None = None) -> list[dict[str, Any]]:
        query = (
            f"SELECT policy_id, document_id, document_name, COUNT(*) AS chunk_count "
            f"FROM {self.table}"
        )
        params: tuple[Any, ...] = ()
        if policy_id is not None:
            query += " WHERE policy_id = ?"
            params = (policy_id,)
        query += " GROUP BY policy_id, document_id, document_name ORDER BY policy_id"
        try:
            with self._connection() as connection:
                rows = connection.execute(query, params).fetchall()
        except sqlite3.Error as exc:
            raise VectorStoreError(f"Could not list indexed documents: {exc}") from exc
        return [
            {
                "policy_id": row["policy_id"],
                "document_id": row["document_id"],
                "document_name": row["document_name"],
                "chunk_count": int(row["chunk_count"]),
            }
            for row in rows
        ]


def build_vector_store(
    settings: RAGSettings, dimensions: int
) -> BaseVectorStore:
    """Select the PostgreSQL or SQLite store according to settings."""
    backend = settings.vector_store.lower()
    if backend == "auto":
        backend = (
            "sqlite"
            if normalise_database_url(settings.database_url).startswith("sqlite")
            else "pgvector"
        )
    if backend == "sqlite":
        return SQLiteVectorStore(settings)
    return PgVectorStore(settings, dimensions=dimensions)


class PolicyIndexer:
    """Index policy documents into the configured vector store."""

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
        self.loader = DocumentLoader()
        self.chunker = TextChunker(self.settings)
        self._schema_ready = False

    def _ensure_schema(self) -> None:
        if not self._schema_ready:
            self.store.ensure_schema()
            self._schema_ready = True

    def index_file(
        self,
        path: str | Path,
        policy_id: str,
        document_id: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> IndexResult:
        """Load, chunk, embed and store one policy document.

        Args:
            path: Path to a PDF, TXT or Markdown policy document.
            policy_id: Identifier of the insurance policy.
            document_id: Optional stable document identifier. Derived from the
                policy and file path when omitted.
            metadata: Optional metadata copied to every chunk.

        Returns:
            A summary describing the indexed document.
        """
        if not policy_id or not str(policy_id).strip():
            raise ValueError("policy_id is required")
        policy_id = str(policy_id).strip()
        file_path = Path(path)
        pages = self.loader.load(file_path)
        resolved = str(file_path.resolve())
        document_id = document_id or hashlib.sha256(
            f"{policy_id}|{resolved}".encode("utf-8")
        ).hexdigest()[:24]
        return self._index_pages(
            pages=pages,
            policy_id=policy_id,
            document_id=document_id,
            document_name=file_path.name,
            source_path=resolved,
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
        if not policy_id or not str(policy_id).strip():
            raise ValueError("policy_id is required")
        content = _clean_text(text)
        if not content:
            raise DocumentLoadError("Policy text is empty.")
        policy_id = str(policy_id).strip()
        document_id = document_id or hashlib.sha256(
            f"{policy_id}|{document_name}|{content[:512]}".encode("utf-8")
        ).hexdigest()[:24]
        page = LoadedPage(
            text=content,
            page_number=1,
            source_path=document_name,
            document_name=document_name,
        )
        return self._index_pages(
            pages=[page],
            policy_id=policy_id,
            document_id=document_id,
            document_name=document_name,
            source_path=document_name,
            metadata=metadata,
        )

    def index_directory(
        self,
        directory: str | Path,
        policy_id: str,
        metadata: Mapping[str, Any] | None = None,
    ) -> IndexBatchResult:
        """Index every supported policy document in a directory."""
        directory_path = Path(directory)
        if not directory_path.is_dir():
            raise DocumentLoadError(f"Policy directory not found: {directory_path}")

        batch = IndexBatchResult()
        for file_path in sorted(directory_path.iterdir()):
            if not file_path.is_file() or file_path.suffix.lower() not in (
                SUPPORTED_EXTENSIONS
            ):
                continue
            try:
                batch.results.append(
                    self.index_file(
                        file_path, policy_id=policy_id, metadata=metadata
                    )
                )
            except RAGError as exc:
                logger.error("Failed to index %s: %s", file_path, exc)
                batch.errors.append(
                    {"file": str(file_path), "error": str(exc)}
                )
        return batch

    def delete_document(self, policy_id: str, document_id: str) -> None:
        """Remove a document from the index by replacing it with no chunks."""
        self._ensure_schema()
        self.store.replace_document(policy_id, document_id, [])
        logger.info(
            "Deleted indexed document %s for policy %s", document_id, policy_id
        )

    def count(self, policy_id: str | None = None) -> int:
        """Count indexed chunks for a policy or across all policies."""
        self._ensure_schema()
        return self.store.count(policy_id)

    def list_documents(self, policy_id: str | None = None) -> list[dict[str, Any]]:
        """List indexed documents and their chunk counts."""
        self._ensure_schema()
        return self.store.list_documents(policy_id)

    def _index_pages(
        self,
        pages: Sequence[LoadedPage],
        policy_id: str,
        document_id: str,
        document_name: str,
        source_path: str,
        metadata: Mapping[str, Any] | None,
    ) -> IndexResult:
        base_metadata = {
            "policy_id": policy_id,
            "document_id": document_id,
            "document_name": document_name,
            "source_path": source_path,
            **dict(metadata or {}),
        }

        chunks: list[PolicyChunk] = []
        for page in pages:
            chunks.extend(
                self.chunker.chunk_page(
                    page=page,
                    policy_id=policy_id,
                    document_id=document_id,
                    start_index=len(chunks),
                    extra_metadata=base_metadata,
                )
            )

        if not chunks:
            raise DocumentLoadError(
                f"Document {document_name!r} produced no text chunks."
            )

        embeddings = self.embedding_service.embed_documents(
            [chunk.content for chunk in chunks]
        )
        if len(embeddings) != len(chunks):
            raise EmbeddingError(
                "Embedding count does not match chunk count: "
                f"{len(embeddings)} != {len(chunks)}"
            )
        for chunk, embedding in zip(chunks, embeddings):
            chunk.embedding = embedding

        self._ensure_schema()
        stored = self.store.replace_document(policy_id, document_id, chunks)
        logger.info(
            "Indexed %s chunks from %s for policy %s",
            stored,
            document_name,
            policy_id,
        )
        return IndexResult(
            policy_id=policy_id,
            document_id=document_id,
            document_name=document_name,
            source_path=source_path,
            pages=len(pages),
            chunks_indexed=stored,
        )


__all__ = [
    "RAGError",
    "DocumentLoadError",
    "EmbeddingError",
    "VectorStoreError",
    "RAGSettings",
    "LoadedPage",
    "PolicyChunk",
    "RetrievedClause",
    "IndexResult",
    "IndexBatchResult",
    "DocumentLoader",
    "TextChunker",
    "EmbeddingService",
    "HashingEmbeddingService",
    "BaseVectorStore",
    "PgVectorStore",
    "SQLiteVectorStore",
    "PolicyIndexer",
    "build_embedding_service",
    "build_vector_store",
    "classify_clause",
    "lexical_terms",
    "normalise_database_url",
    "load_environment_files",
]
