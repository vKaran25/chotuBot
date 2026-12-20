"""Opt-in relevance checks over source windows; not proof of semantic support."""
from dataclasses import replace
import math
import re

from app.rag.rerank import RerankerMalformedOutput
from app.rag.retriever import Hit

WINDOW_WORDS = 45
MAX_WINDOWS = 8
PAGE_PREFIX_CHARACTERS = 150


def presence_topic(query: str) -> str | None:
    """Recognize only a standalone topic-presence question, never rewrite factual constraints."""
    text = " ".join(query.split()).strip(" .?!")
    match = re.fullmatch(
        r"(?:is|are) there (?:no|any) ([\w -]+?) (?:stuff|material|information|content)"
        r" (?:in|inside) (?:there|this (?:pdf|file|document)|these (?:files|documents))", text, re.I)
    if not match:
        return None
    topic = match[1].strip()
    terms = re.findall(r"\w+", topic.casefold())
    constraints = {"no", "not", "never", "without", "except", "unless", "and", "or", "vs", "versus",
                   "but", "instead", "before", "after", "why", "how", "which", "what", "when", "where",
                   "only", "less", "more", "with"}
    return topic if 1 <= len(terms) <= 8 and len(topic) <= 80 and not constraints.intersection(terms) else None


def scoring_query(query: str) -> str:
    topic = presence_topic(query)
    return f"Explain {topic}" if topic is not None else query


def _terms(text: str) -> set[str]:
    return {word.casefold().removesuffix("s") for word in re.findall(r"\w+", text)}


def support_windows(hit: Hit, prefix: str = "") -> list[Hit]:
    words = list(re.finditer(r"\S+", hit.text))
    if not words:
        return []
    last = max(0, len(words) - WINDOW_WORDS)
    starts = sorted({*range(0, last + 1, 25), last})
    if len(starts) > MAX_WINDOWS:
        starts = [starts[round(i * (len(starts) - 1) / (MAX_WINDOWS - 1))] for i in range(MAX_WINDOWS)]
    return [replace(hit, text=hit.text[words[start].start():words[min(start + WINDOW_WORDS, len(words)) - 1].end()],
                    context=prefix[:PAGE_PREFIX_CHARACTERS]) for start in starts]


def score_support(query, hits, store, workspace_id, embedder_name, reranker):
    # Prefixes are verbatim page text, not inferred headings. They affect scoring
    # only; delivery and citation snapshots retain the entire original chunk.
    first = {}
    wanted = {(hit.document_id, hit.location["page"]) for hit in hits if "page" in hit.location}
    for document_id in {document for document, _ in wanted}:
        for row in store.source_positions(workspace_id, document_id, embedder_name):
            page = row["location"].get("page")
            if (document_id, page) in wanted:
                first.setdefault((document_id, page), row["id"])
    rows = store.get_chunks(list(first.values()))
    prefixes = {}
    for key, cid in first.items():
        row = rows.get(cid)
        if (row is not None and row["workspace_id"] == workspace_id and row["document_id"] == key[0]
                and row["index_version"] == store.index_version and row["embedder"] == embedder_name):
            prefixes[key] = "\n".join(row["text"].splitlines()[:3])[:PAGE_PREFIX_CHARACTERS]
    topic = presence_topic(query)
    required = _terms(topic) if topic is not None else set()
    windows, owners = [], []
    missing = set()
    for hit in hits:
        prefix = prefixes.get((hit.document_id, hit.location.get("page")), hit.context)
        if required and not required <= _terms(f"{prefix}\n{hit.text}"):
            missing.add(hit.chunk_id)
            continue
        for window in support_windows(hit, prefix):
            windows.append(window)
            owners.append(hit.chunk_id)
    scores = list(reranker.score(scoring_query(query), windows)) if windows else []
    if len(scores) != len(windows) or any(
            isinstance(score, (bool, str)) or not isinstance(score, (int, float)) or not math.isfinite(score)
            for score in scores):
        raise RerankerMalformedOutput("invalid support window scores")
    best = {}
    for cid, score in zip(owners, scores):
        best[cid] = max(best.get(cid, score), score)
    return best, missing, len(windows)
