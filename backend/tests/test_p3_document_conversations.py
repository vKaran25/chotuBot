"""Everyday document workflows on synthetic text; inspect prompts, never call a provider."""
import pytest

from app.rag.answer import NO_EVIDENCE_REPLY
from app.rag.context import _named_scope
from tests.test_p3_context import add_pdf
from tests.test_p3_retrieval import client, service, upload
from tests.test_rag_api import RecordingModel
from tests.test_streaming import SSE, events


def ask(client, question, stream=False, sid=None):
    response = client.post("/api/chat", headers=SSE if stream else {}, json={
        "message": question, "use_documents": True, "session_id": sid})
    assert response.status_code == 200, response.text
    return events(response)[-1]["response"] if stream else response.json()


def record(client, monkeypatch, content="Mira uses Python [1]."):
    current = service(client)
    current.settings.provider = "nim"
    model = RecordingModel(script=[{"content": content}])
    monkeypatch.setattr(current.chat_service, "model_factory", lambda *a: model)
    monkeypatch.setattr(current.retriever, "retrieve", lambda *a, **kw: [])
    return model


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("question", [
    "can you read and tell about thsi resume",
    "can you read and tell about this resume",
    "summarize this CV", "review my resume", "thoughts?", "explain this", "summarize this",
    "what do you think of my resume", "how can I improve this resume",
    "what are the gaps in my resume?",
])
def test_short_review_delivers_complete_indexed_source(client, monkeypatch, stream, question):
    text = "\n\n".join(f"# Section {i}\nMira uses Python and SQL. " + "engineering experience " * 16
                       for i in range(8))
    text = "# Start\nSYNTHETIC_CV_START\n" + text + "\n\n# End\nSYNTHETIC_CV_END"
    doc = upload(client, text, "resume.md")
    assert doc["chunk_count"] > 5
    model = record(client, monkeypatch)
    body = ask(client, question, stream)
    assert len(model.seen) == 1
    prompt = str(model.seen[0][-1].content)
    assert "SYNTHETIC_CV_START" in prompt and "SYNTHETIC_CV_END" in prompt
    current = service(client)
    positions = current.store.source_positions("default", doc["id"], current.embedder.name)
    rows = current.store.get_chunks([p["id"] for p in positions])
    assert len(rows) == doc["chunk_count"] and all(row["text"] in prompt for row in rows.values())
    assert body["citations"] and {c["document_id"] for c in body["citations"]} == {doc["id"]}
    assert not body["tool_activity"]
    saved = client.get(f"/api/sessions/{body['session_id']}").json()
    assert saved["messages"][-2]["content"] == question


@pytest.mark.parametrize("separator", ["-", "–", "to", "through"])
def test_page_range_preserves_every_requested_page(client, separator):
    add_pdf(client)
    turn = service(client)._turn(f"Explain pages 2 {separator} 4", None, "default")
    assert {h.location["page"] for h in turn.hits} == {2, 3, 4}


@pytest.mark.parametrize("question", ["Explain page 2 of missing.pdf", "Summarize missing.pdf"])
def test_missing_filename_never_substitutes_an_available_file(client, monkeypatch, question):
    add_pdf(client)
    monkeypatch.setattr(service(client).chat_service, "model_factory", lambda *a: pytest.fail("local only"))
    body = ask(client, question)
    assert "missing.pdf" in body["message"]["content"] and not body["citations"]


def test_singular_summary_does_not_mix_two_files(client, monkeypatch):
    upload(client, "FIRST_FILE_MARKER", "first.txt")
    upload(client, "SECOND_FILE_MARKER", "second.txt")
    monkeypatch.setattr(service(client).chat_service, "model_factory", lambda *a: pytest.fail("clarify locally"))
    body = ask(client, "Summarize this file")
    assert not body["citations"] and "which" in body["message"]["content"].casefold()


def test_filename_matching_respects_whole_names_and_quotes():
    documents = [{"filename": "resume.txt"}, {"filename": "my resume.txt"}]
    named, error = _named_scope(documents, 'Review "my resume.txt"')
    assert error is None and named == [documents[1]]
    named, error = _named_scope(documents, 'Review "missing resume.txt"')
    assert not named and "missing resume.txt" in error


def test_frozen_legacy_turn_preserves_original_generation_instructions():
    from app.rag.answer import DocumentTurn
    from app.rag.retriever import Hit

    turn = DocumentTurn([Hit("c", "d", "sample.txt", "Sample evidence.", {}, 1)], "demo", "Question")
    assert "not that the entire file lacks it" in turn.model_input("Question")
    turn.allow_tools = True  # DocumentService's existing legacy+dense dispatch contract.
    prompt = turn.model_input("Question")
    assert "say plainly that the files do not cover it" in prompt
    assert "constructive suggestions" not in prompt


@pytest.mark.parametrize("wording", ["pages 2 until 4", "pages 2 up to 4", "pages 2/4", "pages 2 to"])
def test_unsupported_page_ranges_do_not_silently_read_one_page(client, wording):
    add_pdf(client)
    turn = service(client)._turn("Explain " + wording, None, "default")
    assert not turn.hits and "contiguous" in turn.reply


def test_named_short_review_excludes_other_documents(client, monkeypatch):
    doc = upload(client, "SYNTHETIC_CV_START Mira uses Python SYNTHETIC_CV_END", "my resume.txt")
    upload(client, "UNRELATED_DOCUMENT_MARKER", "other.txt")
    model = record(client, monkeypatch)
    body = ask(client, 'Review "my resume.txt"')
    prompt = str(model.seen[0][-1].content)
    assert "SYNTHETIC_CV_END" in prompt and "UNRELATED_DOCUMENT_MARKER" not in prompt
    assert {c["document_id"] for c in body["citations"]} == {doc["id"]}


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("question", ["What salary does this CV mention?", "What tuition fee is listed in this file?",
                                     "Summarize quantum_xylophone_secret in manual.txt"])
def test_topic_constraints_never_become_whole_file_reviews(client, monkeypatch, stream, question):
    upload(client, "Mira uses Python.", "manual.txt")
    current = service(client)
    current.settings.provider = "nim"
    monkeypatch.setattr(current.retriever, "retrieve", lambda *a, **kw: [])
    monkeypatch.setattr(current.chat_service, "model_factory", lambda *a: pytest.fail("unsupported file fact"))
    body = ask(client, question, stream)
    assert body["message"]["content"] == NO_EVIDENCE_REPLY and not body["citations"]


@pytest.mark.parametrize("stream", [False, True])
def test_both_files_comparison_resolves_names_but_still_requires_a_topic(client, stream):
    left = upload(client, "The retry limit is 8 attempts.", "left.txt")
    right = upload(client, "The retry limit is 12 attempts.", "right.txt")
    body = ask(client, "Compare both files on the retry limit", stream)
    assert {c["document_id"] for c in body["citations"]} == {left["id"], right["id"]}
    body = ask(client, "Compare both", stream)
    assert "Which topic" in body["message"]["content"] and not body["citations"]


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("question", ["make it shorter", "explain that more simply",
                                     "rewrite that professionally", "put that in bullet points"])
def test_answer_transformations_use_authorized_history_without_new_retrieval(client, monkeypatch, stream, question):
    current = service(client)
    sid = current.storage.save_exchange(None, "Explain this idea", "PREVIOUS_ANSWER_MARKER", [], "prior")
    model = record(client, monkeypatch, "Shortened answer [1].")
    monkeypatch.setattr(current.retriever, "retrieve", lambda *a, **kw: pytest.fail("not a new fact search"))
    body = ask(client, question, stream, sid)
    assert len(model.seen) == 1 and "PREVIOUS_ANSWER_MARKER" in str(model.seen[0])
    assert not body["citations"] and "[1]" not in body["message"]["content"]


def test_transformation_without_a_previous_answer_clarifies_locally(client, monkeypatch):
    monkeypatch.setattr(service(client).chat_service, "model_factory", lambda *a: pytest.fail("no antecedent"))
    body = ask(client, "make it shorter")
    assert not body["citations"] and "previous answer" in body["message"]["content"]


def test_whole_review_checks_the_actual_formatted_budget_boundary(client, monkeypatch):
    from app.agent.graph import system_prompt
    from app.agent import budget

    doc = upload(client, "\n\n".join(f"# Heading {i}\nUnique section {i}. " * 8 for i in range(12)), "resume.md")
    current = service(client)
    complete = current._turn("review my resume", None, "default")
    assert len(complete.hits) == doc["chunk_count"] > 5
    exact = complete.input_characters(system_prompt(False))
    monkeypatch.setattr(budget, "DOCUMENT_INPUT_CHARACTERS", exact)
    assert len(current._turn("review my resume", None, "default").hits) == doc["chunk_count"]
    monkeypatch.setattr(budget, "DOCUMENT_INPUT_CHARACTERS", exact - 1)
    partial = current._turn("review my resume", None, "default")
    assert len(partial.hits) <= 5 and "Partial summary" in partial.notice


@pytest.mark.parametrize("stream", [False, True])
def test_resume_conversation_retains_history_then_refuses_unsupported_fact(client, monkeypatch, stream):
    current = service(client)
    hello = ask(client, "hi", stream)
    sid = hello["session_id"]
    upload(client, "SYNTHETIC_CV_START Mira uses Python and SQL. SYNTHETIC_CV_END", "resume.txt")
    model = record(client, monkeypatch, "Mira uses Python [1].")
    review = ask(client, "can you read and tell about thsi resume", stream, sid)
    assert review["citations"] and len(model.seen) == 1
    advice_model = RecordingModel(script=[{"content": "Advice: quantify your results [1]."}])
    monkeypatch.setattr(current.chat_service, "model_factory", lambda *a: advice_model)
    ask(client, "what should I improve?", stream, sid)
    assert "SYNTHETIC_CV_START" in str(advice_model.seen[0][-1].content)
    short_model = RecordingModel(script=[{"content": "Quantify results [1]."}])
    monkeypatch.setattr(current.chat_service, "model_factory", lambda *a: short_model)
    shorter = ask(client, "make it shorter", stream, sid)
    assert "quantify your results" in str(short_model.seen[0])
    assert not shorter["citations"]
    general_model = RecordingModel(script=[{"content": "Global warming is a rise in temperature."}])
    monkeypatch.setattr(current.chat_service, "model_factory", lambda *a: general_model)
    general = ask(client, "in general, what is global warming?", stream, sid)
    assert not general["citations"] and "SYNTHETIC_CV_START" not in str(general_model.seen[0][-1].content)
    refused = ask(client, "What salary does this CV mention?", stream, sid)
    assert refused["message"]["content"] == NO_EVIDENCE_REPLY and len(general_model.seen) == 1
    current.set_consent("default", False)
    response = client.post("/api/chat", json={
        "message": "make it shorter", "session_id": sid, "use_documents": True})
    assert response.status_code == 409 and len(general_model.seen) == 1
