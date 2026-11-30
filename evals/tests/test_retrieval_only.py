"""Deterministic reference-matching arithmetic; no models or network."""
import pytest

from evals.retrieval_eval import matches, normal, public_report, score_case, summary


def hit(text="required fact", source="DOC", page=2):
    return {"source_id": source, "text": text, "location": {"page": page}, "score": 0.8}


def evidence(quote="required fact", source="DOC", page=2):
    return {"doc_id": source, "quote": quote, "page": page}


def score(hits, quotes, *, answerable=True, generation_status="completed"):
    return score_case({"id": "fixture", "answerable": answerable},
                      {"status": generation_status,
                       "trace": {"ranked_hits": hits, "retrieval_seconds": 0.01,
                                 "score_type": "cosine_similarity"}},
                      quotes, "fixture_only")


def test_fixed_denominator_and_deduplicated_quote_recall():
    row = score([hit(), hit()], [evidence(), evidence(), evidence("another fact")])
    assert row["reference_match_precision_at_5"] == 2 / 5
    assert row["reference_quote_recall_at_5"] == 1 / 2
    assert row["expected_quotes"] == 2


def test_correct_source_and_physical_page_required():
    assert matches(hit(), evidence())
    assert not matches(hit(source="WRONG-VERSION"), evidence())
    assert not matches(hit(page=3), evidence())


def test_text_source_requires_correct_line_range():
    quote = {"doc_id": "DOC", "quote": "required fact", "page": None, "line_start": 10, "line_end": 11}
    chunk = {**hit(), "location": {"line_start": 8, "line_end": 12}}
    assert matches(chunk, quote)
    assert not matches({**chunk, "location": {"line_start": 80, "line_end": 90}}, quote)


def test_normalization_handles_pdf_ligatures_not_missing_words():
    assert normal("ﬁrst\n scheduled") == "first scheduled"
    assert not matches(hit(text="required"), evidence())


def test_no_answer_and_missing_evidence_are_not_zero():
    assert score([hit()], [], answerable=False)["reference_quote_recall_at_5"] is None
    row = score([hit()], [])
    assert row["status"] == "missing_evidence" and row["reference_match_precision_at_5"] is None
    assert summary([row])["scored"] == 0


def test_generation_errors_do_not_exclude_retrieval():
    row = score([hit()], [evidence()], generation_status="error")
    assert row["status"] == "scored"
    assert row["reference_quote_recall_at_5"] == 1
    assert row["generation_status_ignored"] == "error"


def test_empty_retrieval_is_zero_for_known_positive_evidence():
    row = score([], [evidence()])
    assert row["reference_match_precision_at_5"] == row["reference_quote_recall_at_5"] == 0


def test_rejects_more_than_five_hits():
    with pytest.raises(ValueError, match="five"):
        score([hit()] * 6, [evidence()])


def test_public_copy_drops_verbatim_quotes_but_keeps_counts():
    report = {"summary": {"scored": 1},
              "results": [{"id": "RAG-001", "evidence": [{"quote": "verbatim text"}],
                           "matched_chunks": 1, "reference_quote_recall_at_5": 0.5}]}
    public = public_report(report)
    assert "evidence" not in public["results"][0]
    assert public["results"][0]["matched_chunks"] == 1
    assert public["summary"] == {"scored": 1}
