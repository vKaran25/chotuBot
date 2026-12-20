"""File validation and text extraction for text PDFs, Markdown and TXT (P2-REQ-2, P2-REQ-3). No OCR."""
from __future__ import annotations

import io
import logging
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import PurePosixPath, PureWindowsPath
from typing import Any

from app.rag.config import MAX_EXTRACTED_CHARACTERS, MAX_FILE_BYTES, MAX_FILENAME_CHARS, MAX_PDF_PAGES
from app.rag.errors import DocumentError

ALLOWED_TYPES = {".pdf": "pdf", ".md": "md", ".txt": "txt"}
EXTENSIONS = {v: k for k, v in ALLOWED_TYPES.items()}
_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*?)[ \t]*#*[ \t]*$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")

logging.getLogger("pypdf").setLevel(logging.ERROR)  # malformed-PDF chatter is reported as an API error instead


@dataclass(frozen=True)
class Section:
    """A part of a document that chunks never cross: one PDF page, one Markdown section, or a whole TXT file."""

    key: str  # stable within a document: "p3", "s0", "all"
    text: str
    base_line: int  # 1-based line of text[0] in the document; 0 when lines are meaningless (PDF)
    location: dict[str, Any] = field(default_factory=dict)  # {"page": n} or {"heading": "A > B"} or {}


@dataclass(frozen=True)
class Extracted:
    file_type: str
    sections: list[Section]
    page_count: int | None
    no_text_pages: tuple[int, ...] = ()
    failed_pages: tuple[int, ...] = ()

    def coverage(self) -> dict[str, Any] | None:
        """Text-layer coverage, never a claim of visual or semantic completeness."""
        if self.file_type != "pdf":
            return None
        return {
            "total_pages": self.page_count,
            "text_pages": len(self.sections),
            "no_text_page_ranges": _page_ranges(self.no_text_pages),
            "failed_page_ranges": _page_ranges(self.failed_pages),
            "warnings": (["no_text_pages"] if self.no_text_pages else [])
                        + (["page_extraction_failed"] if self.failed_pages else []),
            "limitations": "Text extraction cannot confirm completeness or layout; OCR is not supported.",
        }


def _page_ranges(pages: tuple[int, ...]) -> list[list[int]]:
    ranges: list[list[int]] = []
    for page in pages:
        if ranges and page == ranges[-1][1] + 1:
            ranges[-1][1] = page
        else:
            ranges.append([page, page])
    return ranges


def clean_filename(name: str | None) -> str:
    """Base name only (both / and \\ separators), control characters removed, trimmed, length-capped."""
    raw = name or ""
    base = PureWindowsPath(PurePosixPath(raw.replace("\\", "/")).name).name
    base = "".join(ch for ch in base if unicodedata.category(ch)[0] != "C").strip()
    if len(base) > MAX_FILENAME_CHARS:
        stem, dot, ext = base.rpartition(".")
        base = (stem[: MAX_FILENAME_CHARS - len(ext) - 1] + dot + ext) if dot and len(ext) <= 10 else base[:MAX_FILENAME_CHARS]
    return base


def file_type_for(filename: str) -> str:
    suffix = PurePosixPath(filename).suffix.lower()
    if suffix not in ALLOWED_TYPES:
        raise DocumentError(415, "unsupported_file_type", "Only .pdf, .md and .txt files are supported.")
    return ALLOWED_TYPES[suffix]


def _unsupported(msg: str) -> DocumentError:
    return DocumentError(415, "unsupported_file_type", msg)


def _decode_text(data: bytes) -> str:
    if b"\x00" in data:
        raise _unsupported("The file is not a UTF-8 text file.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise _unsupported("The file is not a UTF-8 text file.") from None
    return text.replace("\r\n", "\n").replace("\r", "\n")


def validate_and_extract(filename: str, data: bytes, *, structure_aware: bool = False) -> Extracted:
    """Check extension, size and content, then extract text with locations. Raises DocumentError."""
    file_type = file_type_for(filename)
    if len(data) > MAX_FILE_BYTES:
        raise DocumentError(413, "file_too_large", "The file is larger than 10 MB.")
    if not data:
        raise DocumentError(422, "empty_file", "The file is empty.")
    if file_type == "pdf":
        if not data.startswith(b"%PDF-"):
            raise _unsupported("The file does not look like a PDF.")
        from app.rag.pdf_process import extract_pdf
        return extract_pdf(data)
    if data.lstrip().startswith(b"%PDF-"):
        raise _unsupported("The file looks like a PDF, not a text file.")
    text = _decode_text(data)
    _check_characters(len(text))
    if not text.strip():
        raise DocumentError(422, "empty_file", "The file contains no text.")
    if file_type == "md":
        return Extracted("md", _markdown_sections(text, strict_fences=structure_aware), None)
    return Extracted("txt", [Section("all", text, 1, {})], None)


def _check_characters(count: int) -> None:
    if count > MAX_EXTRACTED_CHARACTERS:
        raise DocumentError(413, "document_limit_exceeded",
                            f"The document exceeds {MAX_EXTRACTED_CHARACTERS:,} extracted characters.")


def _extract_pdf(data: bytes) -> Extracted:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            try:
                ok = reader.decrypt("")
            except Exception:
                ok = 0
            if not ok:
                raise DocumentError(422, "unreadable_pdf", "The PDF is password-protected.")
        sections = []
        no_text_pages = []
        failed_pages = []
        pages = reader.pages
        page_count = len(pages)
        if page_count > MAX_PDF_PAGES:
            raise DocumentError(413, "document_limit_exceeded",
                                f"The PDF exceeds {MAX_PDF_PAGES} pages.")
        characters = 0
        for i in range(1, page_count + 1):
            try:
                text = (pages[i - 1].extract_text() or "").replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
            except MemoryError:
                raise
            except Exception:
                # Do not include parser messages: they may contain source text.
                failed_pages.append(i)
                continue
            characters += len(text)
            _check_characters(characters)
            if text.strip():
                sections.append(Section(f"p{i}", text, 0, {"page": i}))
            else:
                no_text_pages.append(i)
    except DocumentError:
        raise
    except MemoryError:
        raise
    except Exception:
        raise DocumentError(422, "unreadable_pdf", "The PDF could not be read.") from None
    if not sections:
        if failed_pages:
            raise DocumentError(422, "unreadable_pdf", "No readable text could be extracted from the PDF.")
        raise DocumentError(422, "no_extractable_text", "The PDF has no text layer (scanned PDFs are not supported).")
    return Extracted("pdf", sections, page_count, tuple(no_text_pages), tuple(failed_pages))


def _markdown_sections(text: str, *, strict_fences: bool = False) -> list[Section]:
    """Split at ATX headings outside fenced code blocks; each section carries its heading path."""
    lines = text.split("\n")
    starts: list[tuple[int, str | None]] = [(0, None)]  # (line index, heading path)
    stack: list[tuple[int, str]] = []
    in_fence = False
    fence = ""
    for i, line in enumerate(lines):
        marker = _FENCE.match(line)
        if marker:
            value = marker.group(1)
            if not strict_fences:
                in_fence = not in_fence
            elif not in_fence:
                in_fence, fence = True, value
            elif value[0] == fence[0] and len(value) >= len(fence) and not line[marker.end():].strip():
                in_fence = False
            continue
        if in_fence:
            continue
        m = _HEADING.match(line)
        if m:
            level, title = len(m.group(1)), m.group(2).strip()
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, title))
            starts.append((i, " > ".join(t for _, t in stack)))
    sections = []
    for n, (start, heading) in enumerate(starts):
        end = starts[n + 1][0] if n + 1 < len(starts) else len(lines)
        body = "\n".join(lines[start:end])
        if body.strip():
            sections.append(Section(f"s{len(sections)}", body, start + 1, {"heading": heading}))
    return sections
