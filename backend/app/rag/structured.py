"""Versioned token-aware chunking; source text is never replaced by contextual headings."""
from __future__ import annotations

import hashlib
import re
from bisect import bisect_left, bisect_right
from typing import Protocol

from app.rag.chunking import Chunk, chunk_id
from app.rag.config import MAX_DOCUMENT_CHUNKS
from app.rag.errors import DocumentError
from app.rag.extract import Extracted


class Tokenizer(Protocol):
    identity: str

    def spans(self, text: str) -> list[tuple[int, int]]: ...


class WordTokenizer:
    """Deterministic synthetic/hash-provider tokenizer; not a semantic model tokenizer."""
    identity = "test-words-v1"

    def spans(self, text: str) -> list[tuple[int, int]]:
        return [m.span() for m in re.finditer(r"\w+|[^\w\s]", text, re.UNICODE)]


class ModelTokenizer:
    def __init__(self, tokenizer):
        from tokenizers import Tokenizer as NativeTokenizer
        serialized = tokenizer.to_str()
        self.identity = hashlib.sha256(serialized.encode()).hexdigest()
        # Clone: disabling truncation/padding must not mutate FastEmbed's inference tokenizer.
        self.tokenizer = NativeTokenizer.from_str(serialized)
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()

    def spans(self, text: str) -> list[tuple[int, int]]:
        return self.tokenizer.encode(text, add_special_tokens=False).offsets


def _boundaries(text: str) -> tuple[list[int], list[int]]:
    """Prefer whole paragraphs/code/list/table blocks; split large blocks only when necessary."""
    blocks, soft = [], []
    offset = 0
    fence = None
    in_group = False
    for line in text.splitlines(keepends=True):
        end = offset + len(line)
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if marker:
            value = marker.group(1)
            if fence is None:
                if offset:
                    blocks.append(offset)
                fence = value
            elif value[0] == fence[0] and len(value) >= len(fence) and not line[marker.end():].strip():
                fence = None
                blocks.append(end)
        elif fence is None:
            grouped = bool(re.match(r"^\s*(?:[-*+]\s|\d+[.)]\s|\|)", line))
            if in_group and not grouped:
                blocks.append(offset)
            in_group = grouped
            if not line.strip():
                blocks.append(end)
            elif not grouped:
                soft.extend(offset + m.end() for m in re.finditer(r"[.!?](?=\s|$)", line))
                soft.append(end)
        offset = end
    return sorted(set([*blocks, len(text)])), sorted(set(soft))


def token_windows(text: str, tokenizer: Tokenizer, size: int, overlap: int) -> list[tuple[int, int]]:
    if size < 2 or overlap < 0 or overlap >= size // 2:
        raise ValueError("invalid token size/overlap")
    blocks, soft = _boundaries(text)
    all_tokens = tokenizer.spans(text)
    token_starts = [s for s, _ in all_tokens]
    spans = []
    start = 0
    last_nonspace = len(text.rstrip())
    while start < len(text):
        while start < len(text) and text[start].isspace():
            start += 1
        if start == len(text):
            break
        first = bisect_left(token_starts, start)
        remaining_tokens = len(all_tokens) - first
        if remaining_tokens <= size:
            end = len(text)
        else:
            limit = all_tokens[first + size - 1][1]
            floor = all_tokens[first + max(0, size // 2 - 1)][1]
            progress = spans[-1][1] if spans else start
            while progress < len(text) and text[progress].isspace():
                progress += 1
            # A fitting block boundary wins over a sentence boundary inside a code/table/list block.
            choices = blocks[bisect_right(blocks, max(start, progress)):bisect_right(blocks, limit)]
            if not choices:
                choices = soft[bisect_left(soft, max(floor, progress + 1)):bisect_right(soft, limit)]
            end = max(choices) if choices else limit
            # A small final tail is balanced rather than emitted as a near-empty chunk.
            remaining = len(all_tokens) - bisect_left(token_starts, end)
            if remaining and remaining < max(2, size // 8):
                end = all_tokens[first + max(1, (remaining_tokens + overlap) // 2) - 1][1]
        end = max(start + 1, end)
        while end > start and text[end - 1].isspace():
            end -= 1
        # Tokenization can change at a substring boundary. Enforce the actual emitted-token limit.
        while len(tokenizer.spans(text[start:end])) > size:
            end -= 1
        if end <= start:
            raise ValueError("tokenizer could not produce a bounded nonempty span")
        if spans and end <= spans[-1][1]:
            # Substring retokenization/tail balancing may consume the overlap budget.
            start = spans[-1][1]
            continue
        spans.append((start, end))
        if end >= last_nonspace:
            break
        emitted = tokenizer.spans(text[start:end])
        next_start = start + emitted[-overlap][0] if overlap and len(emitted) > overlap else end
        # Avoid beginning with half of a word or repeating a whole protected block.
        while next_start < end and next_start > 0 and text[next_start - 1].isalnum() and text[next_start].isalnum():
            next_start += 1
        start = next_start if next_start > start else end
    return spans


def structured_chunks(document_id: str, doc: Extracted, tokenizer: Tokenizer, version: str,
                      size: int = 256, overlap: int = 32) -> list[Chunk]:
    result = []
    for section in doc.sections:
        newlines = [m.start() for m in re.finditer("\n", section.text)]
        context = section.location.get("heading") or ""
        heading_tokens = tokenizer.spans(context)
        if len(heading_tokens) > 32:
            context = context[:heading_tokens[31][1]]
        budget = size - len(tokenizer.spans(context + "\n")) if context else size
        effective_overlap = min(overlap, max(0, budget // 2 - 1))
        for start, end in token_windows(section.text, tokenizer, budget, effective_overlap):
            if len(result) >= MAX_DOCUMENT_CHUNKS:
                raise DocumentError(413, "document_limit_exceeded",
                                    f"The document exceeds {MAX_DOCUMENT_CHUNKS:,} chunks.")
            text = section.text[start:end]
            # Count the combined embedding input, not independent token counts.
            while len(tokenizer.spans(f"{context}\n{text}" if context else text)) > size and context:
                context = context[:-1]
            if doc.file_type == "pdf":
                location = dict(section.location)
            else:
                location = {"line_start": section.base_line + bisect_left(newlines, start),
                            "line_end": section.base_line + bisect_left(newlines, max(start, end - 1))}
                if doc.file_type == "md":
                    location = {"heading": section.location.get("heading"), **location}
            result.append(Chunk(chunk_id(document_id, section.key, start, version), len(result), section.key,
                                start, end, text, location, context))
    return result
