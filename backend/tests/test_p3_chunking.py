"""Synthetic implementation fixtures only: no golden dataset or private files."""
import pytest

from app.rag.chunking import chunk_document
from app.rag.config import RagSettings
from app.rag.extract import Extracted, Section, validate_and_extract
from app.rag.structured import ModelTokenizer, WordTokenizer, structured_chunks, token_windows


@pytest.mark.parametrize("source,expected", [
    ("a" * 1001, [(0, 1000), (1000, 1001)]),
    ("word " * 201, [(0, 999), (850, 1004)]),
    ("abc " * 170 + "\n\n" + "xyz " * 130, [(0, 679), (532, 1201)]),
    ("a" * 605 + ". " + "b" * 650, [(0, 606), (607, 1257)]),
])
def test_p3_t15_frozen_legacy_defaults(source, expected):
    doc = validate_and_extract("sample.txt", source.encode())
    chunks = chunk_document("baseline", doc)
    assert chunks == chunk_document("baseline", doc, size=1000, overlap=150)
    assert [(c.start, c.end) for c in chunks] == expected
    assert chunks[0].id == "b9f1fb2ef3ec3b01eb8da0f29245e674"
    if "\n\n" in source:
        assert chunks[1].id == "2cc31af152a316d60bfb15583eeb7b96"
        assert chunks[1].location == {"line_start": 1, "line_end": 3}


def edge_documents():
    heading = " ".join(["balance"] * 48)
    code = "```python\n# literal comment\nif arr[0] <= matrix[1][2]:\n    return π * r**2\n```"
    formula = "T(n) = 2T(n/2) + Θ(n); ∑ᵢ xᵢ² ≤ 42."
    markdown = (f"# Trees\n## {heading}\n\n" + "rotation " * 210 + "\n\n" + code +
                "\n\n- café\n- नमस्ते\n- 東京\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n" + formula)
    yield validate_and_extract("edges.md", markdown.encode(), structure_aware=True)
    yield validate_and_extract("edges.txt", ("  e\u0301 🌳\r\n" + "x" * 2300 + "\r\n" +
                                             (formula + "\n") * 36 + "END").encode())
    yield Extracted("pdf", [
        Section("p1", "Repeated title\n" + "rotation " * 290 + "continued", 0, {"page": 1}),
        Section("p3", "Repeated title\non another page", 0, {"page": 3}),
    ], 3)


def check_source_invariants(doc, tokenizer=None):
    def split():
        if tokenizer is None:
            return chunk_document("edges", doc)
        return structured_chunks("edges", doc, tokenizer, "synthetic-v2")

    chunks = split()
    assert chunks == split()
    assert len({c.id for c in chunks}) == len(chunks)
    assert [c.ordinal for c in chunks] == list(range(len(chunks)))
    for section in doc.sections:
        source = section.text
        end = 0
        for chunk in (c for c in chunks if c.section_key == section.key):
            assert not source[end:chunk.start].strip()
            assert 0 <= chunk.start < chunk.end <= len(source)
            assert source[chunk.start:chunk.end] == chunk.text and chunk.text.strip()
            if tokenizer is None:
                assert len(chunk.text) <= 1000 and end - chunk.start <= 150
            else:
                assert chunk.end > end, "a structured chunk must contribute new source text"
                assert len(tokenizer.spans(chunk.embedding_text)) <= 256
                assert len(tokenizer.spans(chunk.context)) <= 32
                assert len(tokenizer.spans(source[chunk.start:end])) <= 32
            if doc.file_type == "pdf":
                assert chunk.location == section.location
            else:
                for key, offset in (("line_start", chunk.start), ("line_end", chunk.end - 1)):
                    assert chunk.location[key] == section.base_line + source[:offset].count("\n")
                if doc.file_type == "md":
                    assert chunk.location["heading"] == section.location["heading"]
                    if tokenizer:
                        assert chunk.context and chunk.location["heading"].startswith(chunk.context)
            end = max(end, chunk.end)
        assert not source[end:].strip()
    if tokenizer and doc.file_type == "md":
        assert any("```python\n# literal comment" in c.text and "return π * r**2\n```" in c.text
                   for c in chunks)
        assert any("| a | b |\n|---|---|\n| 1 | 2 |" in c.text for c in chunks)


@pytest.mark.parametrize("doc", list(edge_documents()), ids=["markdown", "text", "pdf"])
def test_p3_d01_legacy_and_structured_source_invariants(doc):
    check_source_invariants(doc)
    check_source_invariants(doc, WordTokenizer())


@pytest.mark.parametrize("overlap", [0, 8, 32])
def test_p3_d01_balance_one_token_tail(overlap):
    text = " ".join(["tree"] * 257)
    tok = WordTokenizer()
    spans = token_windows(text, tok, 256, overlap)
    lengths = [len(tok.spans(text[a:b])) for a, b in spans]
    assert len(lengths) == 2 and abs(lengths[0] - lengths[1]) <= 1
    assert sum(lengths) == 257 + overlap


def test_p3_d04_overlap_cannot_repeat_a_prior_block_endpoint():
    text = "heading " * 48 + "\n\n" + "body " * 300
    tokenizer = WordTokenizer()
    spans = token_windows(text, tokenizer, 224, 32)
    assert spans[0] == (0, len(("heading " * 48).rstrip()))
    assert all(end > previous_end for (_, previous_end), (_, end) in zip(spans, spans[1:]))
    assert all(len(tokenizer.spans(text[start:end])) <= 224 for start, end in spans)
    covered = set()
    for start, end in spans:
        covered.update(range(start, end))
    assert all(index in covered for index, char in enumerate(text) if not char.isspace())


def test_P3_REQ04_token_limits_overlap_and_complete_coverage():
    tokenizer = WordTokenizer()
    text = "\n\n".join(" ".join(f"word{i}_{j}" for j in range(45)) + "." for i in range(12))
    spans = token_windows(text, tokenizer, 64, 8)
    assert len(spans) > 2 and spans[0][0] == 0 and spans[-1][1] == len(text)
    assert all(len(tokenizer.spans(text[s:e])) <= 64 for s, e in spans)
    covered = set()
    for s, e in spans:
        covered.update(range(s, e))
    assert all(i in covered for i, char in enumerate(text) if not char.isspace())
    assert all(c <= b for (a, b), (c, d) in zip(spans, spans[1:]))


def test_P3_REQ04_code_lists_tables_and_context_are_preserved():
    content = "# API\n\nIntro.\n\n```python\n# Not a heading\nprint('hello')\n```\n\n| Key | Value |\n| --- | --- |\n| A | 3 |\n\n- one\n- two\n"
    doc = validate_and_extract("sample.md", content.encode())
    chunks = structured_chunks("d", doc, WordTokenizer(), "v2-test", 128, 8)
    assert len(chunks) == 1
    assert "```python\n# Not a heading\nprint('hello')\n```" in chunks[0].text
    assert chunks[0].context == "API"
    assert chunks[0].text in content
    assert len(WordTokenizer().spans(chunks[0].embedding_text)) <= 128


def test_P3_REQ05_locations_ids_and_configuration_identity():
    doc = validate_and_extract("sample.md", ("# API\n" + "body sentence.\n" * 100).encode())
    tok = WordTokenizer()
    a = structured_chunks("d", doc, tok, "v2-test", 64, 8)
    assert a == structured_chunks("d", doc, tok, "v2-test", 64, 8)
    assert {c.id for c in a}.isdisjoint(c.id for c in structured_chunks("d", doc, tok, "v2-other", 64, 8))
    for chunk in a:
        section = next(s for s in doc.sections if s.key == chunk.section_key)
        assert section.text[chunk.start:chunk.end] == chunk.text
        assert chunk.location["line_start"] <= chunk.location["line_end"]
    settings = RagSettings(_env_file=None, CHOTU_CHUNKER="structured")
    assert settings.index_version("t1") != settings.index_version("t2")
    assert settings.model_copy(update={"chunk_tokens": 128}).index_version("t1") != settings.index_version("t1")


def test_P3_REQ04_pdf_continuations_keep_page_sources_and_duplicate_evidence():
    doc = Extracted("pdf", [Section("p1", "Repeat header\ncontinued passage begins", 0, {"page": 1}),
                            Section("p2", "Repeat header\npassage ends here", 0, {"page": 2})], 2)
    chunks = structured_chunks("d", doc, WordTokenizer(), "v2-test", 64, 8)
    assert [c.location["page"] for c in chunks] == [1, 2]
    assert all("Repeat header" in c.text for c in chunks)


def test_p3_d04_text_only_pdf_heading_guess_is_not_promoted():
    from evals.experiments.phase3_headings import compare_heading_heuristic

    report = compare_heading_heuristic()
    assert report["false_assignments"] == 3
    doc = Extracted("pdf", [Section("p1", "CONFIDENTIAL\nRETURN VALUE\nAVL deletion uses rotations.", 0, {"page": 1}),
                             Section("p2", "CONFIDENTIAL\nKEY VALUE\ncontinued evidence", 0, {"page": 2})], 2)
    chunks = structured_chunks("development", doc, WordTokenizer(), "pdf-unchanged")
    assert [chunk.location for chunk in chunks] == [{"page": 1}, {"page": 2}]
    assert all(chunk.context == "" for chunk in chunks)
    assert all(chunk.text == section.text for chunk, section in zip(chunks, doc.sections))


def test_P3_REQ04_model_tokenizer_is_cloned_and_not_silently_truncated():
    from tokenizers import Tokenizer
    from tokenizers.models import WordLevel
    from tokenizers.pre_tokenizers import Whitespace
    raw = Tokenizer(WordLevel({"[UNK]": 0, "word": 1}, unk_token="[UNK]"))
    raw.pre_tokenizer = Whitespace()
    raw.enable_truncation(4)
    tok = ModelTokenizer(raw)
    assert len(raw.encode("word " * 20).ids) == 4
    assert len(tok.spans("word " * 20)) == 20
    assert all(len(tok.spans(("word " * 20)[s:e])) <= 8 for s, e in token_windows("word " * 20, tok, 8, 2))


def test_P3_REQ04_fences_with_other_markers_or_shorter_delimiters_do_not_create_sections():
    text = "# API\n````python\n~~~\n# This is code\n```\n# Still code\n````\n## Real section\nBody"
    doc = validate_and_extract("synthetic.md", text.encode(), structure_aware=True)
    assert [s.location["heading"] for s in doc.sections] == ["API", "API > Real section"]
    assert "# Still code" in doc.sections[0].text


@pytest.mark.parametrize("size,overlap", [(0, 0), (8, -1), (8, 8)])
def test_P3_REQ04_invalid_chunk_settings(size, overlap):
    with pytest.raises(ValueError):
        token_windows("test", WordTokenizer(), size, overlap)
