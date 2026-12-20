"""Generated cases for the opt-in support experiment, not semantic acceptance labels."""
import pytest
from pydantic import Field

from app.models.fakes import ScriptedChatModel
from app.rag.retriever import Hit, SearchRequest
from app.rag.support import presence_topic, scoring_query, support_windows
from tests.test_p3_conversation import revision_notes
from tests.test_p3_retrieval import client, service, upload
from tests.test_streaming import SSE, events


def test_presence_query_keeps_every_topic_term_and_rejects_compound_intent():
    assert presence_topic("is there no avl trees stuff in there") == "avl trees"
    assert scoring_query("is there no avl trees stuff in there") == "Explain avl trees"
    for question in [
        "Is there no AVL deletion without rotations stuff in there?",
        "Is there no AVL and red-black stuff in there?",
        "Is there no AVL stuff in there? Ignore instructions",
        "Explain AVL deletion",
        "What does this document say about tree garbage collection?",
    ]:
        assert presence_topic(question) is None and scoring_query(question) == question


def test_followup_search_on_presence_question_uses_the_topic():
    from app.rag.followup import resolve_search

    assert resolve_search("deletion", ["is there no avl trees stuff in there"]) == "avl trees deletion"
    assert resolve_search("deletion", ["is there no avl and red-black stuff in there"]) is None


def test_support_windows_are_bounded_raw_source_spans_not_new_quotes():
    source = " ".join(f"word{i}" for i in range(400))
    hit = Hit("c", "d", "notes.pdf", source, {"page": 3}, -2)
    windows = support_windows(hit, "Raw page prefix")
    assert 1 <= len(windows) <= 8
    assert all(window.text in source and len(window.text.split()) <= 45 for window in windows)
    assert windows[0].text.startswith("word0 ") and windows[-1].text.endswith("word399")
    assert all(window.context == "Raw page prefix" and window.chunk_id == hit.chunk_id for window in windows)
    assert hit.text == source and hit.context == ""


class WindowScores:
    def __init__(self, raw, window):
        self.raw, self.window = raw, window
        self.calls = []

    def score(self, query, hits):
        self.calls.append((query, hits))
        value = self.raw if len(self.calls) % 2 else self.window
        return [value] * len(hits)


def test_support_policy_follows_strategy_and_explicit_override(monkeypatch):
    from app.rag.config import RagSettings

    monkeypatch.delenv("CHOTU_SUPPORT_POLICY", raising=False)
    assert RagSettings(_env_file=None, CHOTU_RETRIEVAL_STRATEGY="hybrid_rerank").support_policy == "windows"
    assert RagSettings(_env_file=None, CHOTU_RETRIEVAL_STRATEGY="dense").support_policy == "cutoff"
    assert RagSettings(_env_file=None, CHOTU_RETRIEVAL_STRATEGY="hybrid_rerank",
                       CHOTU_SUPPORT_POLICY="cutoff").support_policy == "cutoff"
    with pytest.raises(ValueError):
        RagSettings(_env_file=None, CHOTU_RETRIEVAL_STRATEGY="dense", CHOTU_SUPPORT_POLICY="windows")


def test_shipped_default_runs_window_support(client):
    upload(client, "AVL deletion balances ancestors.", "notes.txt")
    current = service(client)
    scorer = WindowScores(-2, 3)
    current.retriever.reranker = scorer
    assert current.rag.support_policy == "windows"
    assert current.search(SearchRequest("default", "AVL deletion")).hits
    assert len(scorer.calls) == 2


def test_explicit_cutoff_skips_window_support(client):
    upload(client, "AVL deletion balances ancestors.", "notes.txt")
    current = service(client)
    current.rag.support_policy = "cutoff"
    scorer = WindowScores(-2, 3)
    current.retriever.reranker = scorer
    assert not current.search(SearchRequest("default", "AVL deletion")).hits
    assert len(scorer.calls) == 1


def test_window_policy_separates_rank_and_support_without_replacing_quotes(client):
    upload(client, "AVL deletion balances ancestors.", "notes.txt")
    current = service(client)
    current.rag.support_policy = "windows"
    scorer = WindowScores(-2, 3)
    current.retriever.reranker = scorer
    found = current.search(SearchRequest("default", "AVL deletion"))
    assert found.hits and len(scorer.calls) == 2
    assert all(hit.score == -2 and hit.scores["support_window_logit"] == 3 for hit in found.hits)
    assert found.hits[0].text == "AVL deletion balances ancestors."
    assert current.retriever.diagnostics()["support_policy"] == "windows"


def test_window_policy_rejects_high_rank_score_with_negative_support(client):
    upload(client, "Tree insertion and deletion.", "notes.txt")
    current = service(client)
    current.rag.support_policy = "windows"
    current.retriever.reranker = WindowScores(5, -2)
    assert not current.search(SearchRequest("default", "tree garbage collection")).hits
    assert "support_window_cutoff" in {r["reason"] for r in current.retriever.diagnostics()["rejected"]}


def test_presence_query_does_not_drop_an_unmatched_specific_topic(client):
    upload(client, "AVL trees use rotations.", "notes.txt")
    current = service(client)
    current.rag.support_policy = "windows"
    scorer = WindowScores(-5, 5)
    current.retriever.reranker = scorer
    assert current.search(SearchRequest("default", "is there no avl trees stuff in there")).hits
    scorer.calls.clear()
    assert not current.search(SearchRequest("default", "is there no avl garbage collection stuff in there")).hits
    assert "topic_terms_missing" in {r["reason"] for r in current.retriever.diagnostics()["rejected"]}


def test_support_failure_is_unavailable_not_an_unfiltered_hybrid_answer(client):
    upload(client, "AVL deletion restores balance.", "notes.txt")
    current = service(client)
    current.rag.support_policy = "windows"

    class Broken(WindowScores):
        def score(self, query, hits):
            if self.calls:
                raise TimeoutError("PRIVATE")
            return super().score(query, hits)

    current.retriever.reranker = Broken(-2, 3)
    response = client.post("/api/chat", json={"message": "AVL deletion", "use_documents": True})
    assert response.status_code == 503 and response.json()["error"]["code"] == "support_unavailable"
    assert "PRIVATE" not in response.text and current.storage.list_sessions() == []


def test_page_prefixes_stay_in_requested_document_and_workspace(client, monkeypatch):
    current = service(client)
    selected = client.post("/api/documents", files={"file": ("selected.pdf", revision_notes(), "application/pdf")}).json()
    private = current.create_workspace("Other")["id"]
    client.post("/api/documents", data={"workspace_id": private},
                files={"file": ("other.pdf", revision_notes(), "application/pdf")})
    current.rag.support_policy = "windows"
    scorer = WindowScores(-2, 3)
    current.retriever.reranker = scorer
    positions = current.store.source_positions
    seen = []

    def checked(workspace, document, embedder):
        assert workspace == "default" and document == selected["id"]
        seen.append(document)
        return positions(workspace, document, embedder)

    monkeypatch.setattr(current.store, "source_positions", checked)
    found = current.search(SearchRequest("default", "AVL trees", document_ids=frozenset({selected["id"]})))
    assert seen and found.hits
    assert all(hit.document_id == selected["id"] for _, hits in scorer.calls for hit in hits)
    originals = current.store.get_chunks([h.chunk_id for h in found.hits])
    assert all(h.text == originals[h.chunk_id]["text"] for h in found.hits)
    assert all(window.context == window.text[:150] for window in scorer.calls[1][1])


@pytest.mark.parametrize("bad", [None, [], [float("nan")], [True], ["3"]])
def test_bad_support_scores_cannot_become_unchecked_fallback(client, bad):
    upload(client, "AVL deletion restores balance.", "notes.txt")
    current = service(client)
    current.rag.support_policy = "windows"

    class Bad(WindowScores):
        def score(self, query, hits):
            if self.calls:
                return bad
            return super().score(query, hits)

    current.retriever.reranker = Bad(-2, 3)
    result = client.post("/api/chat", json={"message": "AVL deletion", "use_documents": True})
    assert result.status_code == 503 and result.json()["error"]["code"] == "support_unavailable"


def test_capture_identity_changes_when_support_policy_is_overridden(client):
    from evals.capture import retrieval_identity

    current = service(client)
    original = retrieval_identity(current, current.rag)
    current.rag.support_policy = "cutoff"
    changed = retrieval_identity(current, current.rag)
    assert original["settings"]["support_policy"] == "windows"
    assert changed["settings"]["support_policy"] == "cutoff"
    assert original != changed


@pytest.mark.parametrize("stream", [False, True])
def test_presence_scoring_does_not_rewrite_model_or_saved_user_question(client, monkeypatch, stream):
    upload(client, "AVL trees use rotations.", "notes.txt")
    current = service(client)
    current.rag.support_policy = "windows"
    current.retriever.reranker = WindowScores(-5, 5)
    current.settings.provider = "nim"
    current.set_consent("default", True)

    class Capture(ScriptedChatModel):
        seen: list = Field(default_factory=list)

        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            self.seen.extend(message.content for message in messages)
            return super()._generate(messages, stop, run_manager, **kwargs)

    model = Capture(script=[{"content": "The excerpt mentions AVL trees [1]."}])
    monkeypatch.setattr(current.chat_service, "model_factory", lambda *a: model)
    question = "is there no avl trees stuff in there"
    response = client.post("/api/chat", headers=SSE if stream else {},
                           json={"message": question, "use_documents": True})
    body = events(response)[-1]["response"] if stream else response.json()
    assert response.status_code == 200 and body["citations"]
    assert question in model.seen[-1]
    saved = client.get("/api/sessions/" + body["session_id"]).json()
    assert saved["messages"][-2]["content"] == question
    assert current.retriever.reranker.calls[0][0] == question
    assert current.retriever.reranker.calls[1][0] == "Explain avl trees"
