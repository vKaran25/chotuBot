"""Phase 2 RAG settings and fixed parameters (owner-approved, ADR 0003).

Kept separate from `app.config.Settings` so the Phase 1 settings object is unchanged.
"""
from __future__ import annotations

from pathlib import Path
import hashlib
import json
import os
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.config import REPO_ROOT, Settings

INDEX_VERSION = "v1"
CHUNK_SIZE = 1000  # characters
CHUNK_OVERLAP = 150  # characters
TOP_K = 5
EMBED_MODEL = "BAAI/bge-small-en-v1.5"  # 384-d, English, via fastembed (ONNX, CPU)
EMBED_DIM = 384
# Uncalibrated placeholder cutoffs (cosine similarity). Phase 3 evaluations calibrate these.
FASTEMBED_MIN_SCORE = 0.60
HASH_MIN_SCORE = 0.20  # test-only embedder; above single-word hash collisions
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_UPLOAD_REQUEST_BYTES = MAX_FILE_BYTES + 512 * 1024  # multipart framing headroom
MAX_FILENAME_CHARS = 200
MAX_PDF_PAGES = 300
MAX_EXTRACTED_CHARACTERS = 2_000_000
MAX_DOCUMENT_CHUNKS = 5_000
PDF_PARSER_SECONDS = 30
PDF_PARSER_MEMORY_BYTES = 512 * 1024 * 1024
UPLOAD_PATH = "/api/documents"


class RagSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=None if os.getenv("CHOTU_DISABLE_DOTENV") == "1" else str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8", extra="ignore", populate_by_name=True
    )

    # Where uploaded originals and FAISS indexes live. Default: next to the SQLite file, "<db stem>.rag/".
    rag_dir: Path | None = Field(default=None, validation_alias="CHOTU_RAG_DIR")
    # "fastembed" = real local model (default). "hash" = deterministic word-hashing embedder for tests only.
    embedder: Literal["fastembed", "hash"] = Field(default="fastembed", validation_alias="CHOTU_EMBEDDER")
    models_cache_dir: Path = Field(default=Path("data/models"), validation_alias="CHOTU_MODELS_CACHE")
    chunker: Literal["legacy", "structured"] = Field(default="structured", validation_alias="CHOTU_CHUNKER")
    chunk_tokens: int = Field(default=256, ge=64, le=480, validation_alias="CHOTU_CHUNK_TOKENS")
    overlap_tokens: int = Field(default=32, ge=0, validation_alias="CHOTU_OVERLAP_TOKENS")
    retrieval_strategy: Literal["dense", "lexical", "hybrid", "hybrid_rerank"] = Field(
        default="hybrid_rerank", validation_alias="CHOTU_RETRIEVAL_STRATEGY")
    candidate_k: int = Field(default=20, ge=5, le=100, validation_alias="CHOTU_CANDIDATE_K")
    fusion: Literal["rrf", "weighted"] = Field(default="rrf", validation_alias="CHOTU_FUSION")
    rrf_constant: int = Field(default=60, ge=1, validation_alias="CHOTU_RRF_CONSTANT")
    dense_weight: float = Field(default=0.5, ge=0, le=1, validation_alias="CHOTU_DENSE_WEIGHT")
    reranker_model: Literal["Xenova/ms-marco-MiniLM-L-6-v2", "Xenova/ms-marco-MiniLM-L-12-v2"] = Field(
        default="Xenova/ms-marco-MiniLM-L-6-v2", validation_alias="CHOTU_RERANKER_MODEL")
    rerank_timeout: float = Field(default=30, gt=0, le=300, validation_alias="CHOTU_RERANK_TIMEOUT")
    rerank_min_score: float = Field(default=0.0, validation_alias="CHOTU_RERANK_MIN_SCORE")
    # Unset follows the strategy: "windows" for hybrid_rerank, "cutoff" otherwise.
    # Set CHOTU_SUPPORT_POLICY=cutoff explicitly to roll the window policy back.
    support_policy: Literal["cutoff", "windows"] | None = Field(
        default=None, validation_alias="CHOTU_SUPPORT_POLICY")
    bge_query_instruction: bool = Field(default=False, validation_alias="CHOTU_BGE_QUERY_INSTRUCTION")

    @model_validator(mode="after")
    def valid_overlap(self):
        if self.overlap_tokens >= self.chunk_tokens // 2:
            raise ValueError("overlap_tokens must be less than half of chunk_tokens")
        if self.support_policy is None:
            self.support_policy = "windows" if self.retrieval_strategy == "hybrid_rerank" else "cutoff"
        elif self.support_policy == "windows" and self.retrieval_strategy != "hybrid_rerank":
            raise ValueError("window support requires hybrid_rerank")
        return self

    def index_version(self, tokenizer_id: str = "") -> str:
        if self.chunker == "legacy":
            return INDEX_VERSION
        config = {"chunker": "structured-v3", "tokens": self.chunk_tokens, "overlap": self.overlap_tokens,
                  "tokenizer": tokenizer_id, "context_tokens": 32, "pages": "separate", "dedup": "identity",
                  "lexical": "fts5-unicode61-underscore-v1"}
        return "v2-" + hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()[:16]

    def root(self, settings: Settings) -> Path:
        if self.rag_dir is not None:
            return settings.resolve(self.rag_dir)
        db = settings.resolve(settings.db_path)
        return db.parent / f"{db.stem}.rag"

    def models_dir(self, settings: Settings) -> Path:
        return settings.resolve(self.models_cache_dir)
