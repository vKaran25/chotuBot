"""Citation cleanup must not rewrite program syntax, math, links or literal lists."""
import pytest

from app.models.fakes import ScriptedChatModel
from app.rag.answer import sanitize_citations
from tests.test_p3_retrieval import client, service, upload
from tests.test_streaming import SSE, events


LITERALS = [
    "arr[0] = matrix[1][2]",
    "values = [1, 2, 9]",
    "`array[9]` and ``matrix[1][2]``",
    "$x[0] + y[1]$ and $$M[1][2]$$",
    r"\[x[0] + y[1]\] and \(z[9]\)",
    "[1](https://example.test/reference)",
    "![1](https://example.test/image.png)",
    "[1][reference]\n\n[reference]: https://example.test/",
    r"\[1\] escaped",
    "[1] first literal item\n[2] second literal item",
    "The interval [0, 1] is closed.",
    "```python\narr[0] = matrix[1][2]\nvalues = [1, 2]\n```",
    "~~~~python\narr[0]\n```\nmatrix[1][2]\n~~~~",
    "    values = [1, 2]\n    result[9]",
]


@pytest.mark.parametrize("literal", LITERALS)
def test_numeric_literals_are_not_citations(literal):
    cleaned, used = sanitize_citations(literal + "\n\nA supported fact [1]. An invalid citation [999].", 2)
    assert cleaned.startswith(literal)
    assert used == [1] and "[999]" not in cleaned


@pytest.mark.parametrize("stream", [False, True])
def test_final_stream_stored_answer_and_sources_preserve_literals(client, monkeypatch, stream):
    current = service(client)
    upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    current.settings.provider = "nim"
    current.set_consent("default", True)
    source = "```python\narr[0] = matrix[1][2]\n```\n\nUse `array[9]` and $x[0]$ [1]. Bad citation [999]."
    monkeypatch.setattr(current.chat_service, "model_factory",
                        lambda *args: ScriptedChatModel(script=[{"content": source}]))
    response = client.post("/api/chat", headers=SSE if stream else {}, json={
        "message": "ERR_AUTH_42", "use_documents": True})
    result = events(response)[-1]["response"] if stream else response.json()
    content = result["message"]["content"]
    assert "arr[0] = matrix[1][2]" in content and "`array[9]`" in content and "$x[0]$" in content
    assert "[999]" not in content and len(result["citations"]) == 1
    assert client.get(f"/api/sessions/{result['session_id']}").json()["messages"][-1]["content"] == content
    assert client.get(f"/api/requests/{response.headers['x-request-id']}").json()["message"]["content"] == content
