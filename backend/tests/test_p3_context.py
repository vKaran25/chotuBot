"""Bounded context paths on generated content; no provider or protected documents."""
import pytest

from app.rag.answer import NO_EVIDENCE_REPLY
from tests.test_p3_conversation import revision_notes
from tests.test_p3_retrieval import client, service, upload
from tests.test_streaming import SSE, events


def add_pdf(client, name="notes.pdf"):
    response = client.post("/api/documents", files={"file": (name, revision_notes(), "application/pdf")})
    assert response.status_code == 201
    return response.json()


def ask(client, message, stream=False):
    response = client.post("/api/chat", headers=SSE if stream else {}, json={
        "message": message, "use_documents": True})
    assert response.status_code == 200, response.text
    return events(response)[-1]["response"] if stream else response.json()


@pytest.mark.parametrize("stream", [False, True])
def test_direct_page_keeps_actual_page_and_reopened_citations(client, stream):
    add_pdf(client)
    result = ask(client, "Explain page 17 of notes.pdf", stream)
    assert result["citations"] and {citation["location"]["page"] for citation in result["citations"]} == {17}
    assert "AVL" in result["message"]["content"]
    stored = client.get(f"/api/sessions/{result['session_id']}").json()
    assert stored["messages"][-1]["content"] == result["message"]["content"]
    assert client.get(f"/api/citations/{result['citations'][0]['id']}").json()["location"] == {"page": 17}


@pytest.mark.parametrize("question,fragment", [
    ("Explain page 0", "outside"), ("Explain page 41", "outside"), ("Explain pages 20-17", "outside"),
    ("Explain page 9", "no indexed text"), ("Explain pages 8-10", "no indexed text"),
    ("Explain pages 17 and 38", "one page"), ("Compare page 17 and page 38", "one page"),
])
def test_invalid_or_unextractable_page_is_local_clarification(client, monkeypatch, question, fragment):
    add_pdf(client)
    monkeypatch.setattr(service(client).chat_service, "model_factory", lambda *a: pytest.fail("no provider"))
    result = ask(client, question)
    assert fragment in result["message"]["content"] and result["citations"] == []


def test_page_request_clarifies_multiple_pdfs(client):
    add_pdf(client)
    # Different bytes so this is not a duplicate.
    client.post("/api/documents", files={"file": ("other.pdf", revision_notes() + b"\n", "application/pdf")})
    result = ask(client, "Explain page 17")
    assert "Which PDF" in result["message"]["content"] and not result["citations"]


def test_page_request_never_reads_another_workspace(client):
    other = service(client).create_workspace("Other")["id"]
    result = client.post("/api/documents", data={"workspace_id": other},
                         files={"file": ("private.pdf", revision_notes(), "application/pdf")})
    assert result.status_code == 201
    result = ask(client, "Explain page 17 of private.pdf")
    assert "Which PDF" in result["message"]["content"] and not result["citations"]


def test_requested_page_neighbors_keep_distinct_original_pages(client):
    add_pdf(client)
    turn = service(client)._turn("Explain page 17 of notes.pdf with adjacent pages", None, "default")
    assert len(turn.hits) <= 5 and {hit.location["page"] for hit in turn.hits} == {16, 17, 18}
    assert all(hit.location["page"] == int(service(client).store.get_chunks([hit.chunk_id])[hit.chunk_id]["location"]["page"])
               for hit in turn.hits)
    assert "separate cited passages" in turn.notice


def test_neighboring_passages_never_cross_document_scope(client):
    first = upload(client, "\n\n".join(f"AVL rotation paragraph {i}. " * 12 for i in range(12)), "left.txt")
    upload(client, "AVL rotation PRIVATE_NEIGHBOR", "other.txt")
    turn = service(client)._turn("Explain AVL rotations with surrounding context in left.txt", None, "default")
    assert turn.hits and len(turn.hits) <= 5
    assert all(hit.document_id == first["id"] and "PRIVATE_NEIGHBOR" not in hit.text for hit in turn.hits)


@pytest.mark.parametrize("stream", [False, True])
def test_comparison_collects_both_requested_files(client, stream):
    left = upload(client, "AVL deletion restores balance using single rotations.", "left.txt")
    right = upload(client, "AVL deletion restores balance using double rotations.", "right.txt")
    upload(client, "AVL deletion unrelated report", "third.txt")
    result = ask(client, "Compare left.txt and right.txt on AVL deletion", stream)
    assert {citation["document_id"] for citation in result["citations"]} == {left["id"], right["id"]}
    assert "not a complete review" in result["message"]["content"]


def test_conflicting_comparison_passages_keep_file_attribution(client):
    left = upload(client, "The configured retry limit is 8 attempts.", "left.txt")
    right = upload(client, "The configured retry limit is 12 attempts.", "right.txt")
    turn = service(client)._turn("Compare left.txt and right.txt on the retry limit", None, "default")
    evidence = {hit.document_id: hit.text for hit in turn.hits}
    assert "8 attempts" in evidence[left["id"]] and "12 attempts" in evidence[right["id"]]
    assert len(turn.hits) <= 5


@pytest.mark.parametrize("question,fragment", [
    ("Compare AVL and red-black trees", "cannot complete"),
    ("Compare left.txt and right.txt", "Which topic"),
    ("Compare left.txt and right.txt on quantum_xylophone_secret", "cannot complete"),
])
def test_incomplete_comparison_is_not_presented_as_complete(client, question, fragment):
    upload(client, "AVL deletion uses rotations", "left.txt")
    upload(client, "Connection resets the local switch", "right.txt")
    result = ask(client, question)
    assert fragment in result["message"]["content"] and not result["citations"]


def test_summary_samples_the_end_and_discloses_coverage(client):
    # The original 40 tiny passages now fit direct reading; use a genuinely over-budget source.
    response = client.post("/api/documents", files={
        "file": ("notes.pdf", revision_notes(repetitions=25), "application/pdf")})
    assert response.status_code == 201
    turn = service(client)._turn("Summarize notes.pdf", None, "default")
    assert len(turn.hits) <= 5 and turn.hits[-1].location["page"] == 40
    assert "Partial summary" in turn.notice and "not a full-document review" in turn.model_input("Summarize notes.pdf")
    result = ask(client, "Summarize notes.pdf")
    assert result["message"]["content"].startswith("Partial summary")


def test_topic_specific_summary_cannot_fall_back_to_unrelated_openings(client):
    upload(client, "The switch resets the local connection.", "manual.txt")
    result = ask(client, "Summarize quantum_xylophone_secret in manual.txt")
    assert result["message"]["content"] == NO_EVIDENCE_REPLY and not result["citations"]
    assert service(client)._overview_request("Summarize quantum_xylophone_secret") is False


def test_global_summary_discloses_omitted_files(client):
    for number in range(7):
        upload(client, f"Distinct content {number}", f"{number}.txt")
    turn = service(client)._turn("Summarize all files", None, "default")
    assert len(turn.hits) == 5 and "5 of 7 files" in turn.notice


def test_checklist_distinguishes_unconfirmed_from_absent(client):
    upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    result = ask(client, "Check missing topics in manual.txt against this checklist:\n- ERR_AUTH_42\n- quantum_xylophone_secret")
    assert "item 1: candidate passage located" in result["message"]["content"]
    assert "item 2: unconfirmed" in result["message"]["content"]
    assert "does not mean absent" in result["message"]["content"] and result["citations"]


def test_gap_question_without_reference_clarifies(client):
    upload(client, "AVL deletion uses rotations", "manual.txt")
    result = ask(client, "What topics are missing from manual.txt?")
    assert "explicit reference checklist" in result["message"]["content"] and not result["citations"]
