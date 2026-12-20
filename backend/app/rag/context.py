"""Deterministic bounded context allocation. No provider-assisted interpretation."""
from __future__ import annotations

from dataclasses import dataclass
import re

from app.rag.config import TOP_K
from app.rag.retriever import Hit, SearchRequest


@dataclass(frozen=True)
class Selection:
    hits: tuple[Hit, ...] = ()
    notice: str = ""
    clarification: str | None = None


def _load(service, ids: list[str]) -> tuple[Hit, ...]:
    rows = service.store.get_chunks(ids[:TOP_K])
    return tuple(Hit(row["id"], row["document_id"], row["filename"], row["text"], row["location"], 0.0,
                     row.get("context", ""))
                 for cid in ids[:TOP_K] if (row := rows.get(cid)) is not None)


def _positions(service, ws: str, document_id: str) -> list[dict]:
    return service.store.source_positions(ws, document_id, service.embedder.name)


def _sample(positions: list[dict], slots: int) -> list[str]:
    if len(positions) <= slots:
        return [row["id"] for row in positions]
    if slots == 1:
        return [positions[0]["id"]]
    return [positions[round(i * (len(positions) - 1) / (slots - 1))]["id"] for i in range(slots)]


def _neighbors(service, ws: str, hits: tuple[Hit, ...]) -> tuple[Hit, ...]:
    ids = list(dict.fromkeys(hit.chunk_id for hit in hits))[:TOP_K]
    positions = {hit.document_id: _positions(service, ws, hit.document_id) for hit in hits}
    for hit in hits:
        rows = positions[hit.document_id]
        index = next((i for i, row in enumerate(rows) if row["id"] == hit.chunk_id), None)
        if index is None:
            continue
        for neighbor in (index - 1, index + 1):
            if 0 <= neighbor < len(rows) and rows[neighbor]["id"] not in ids and len(ids) < TOP_K:
                ids.append(rows[neighbor]["id"])
    return _load(service, ids)


def is_overview(message: str) -> bool:
    text = " ".join(message.casefold().split()).strip(" .?!")
    return bool(re.fullmatch(
        r"(?:please )?(?:(?:give me |provide )?(?:a |an )?(?:brief |short |general )?(?:summary|overview)"
        r"(?: of (?:this|these|the|my|all)(?: uploaded)? (?:files?|documents?|pdfs?))?"
        r"|summari[sz]e (?:this|these|the|my|all)(?: uploaded)? (?:files?|documents?|pdfs?)"
        r"|what (?:is|are) (?:in |inside )?(?:this |these |the |my )?(?:files?|documents?|pdfs?)(?: about)?"
        r"|what do you see (?:in|inside) (?:this|these|the|my) (?:files?|documents?|pdfs?)"
        r"|what (?:does|do) (?:this|these|the|my) (?:files?|documents?|pdfs?) (?:contain|cover|describe))", text))


def select_context(service, ws: str, message: str, query: str) -> Selection | None:
    documents = service.store.list_documents(ws)
    named = [doc for doc in documents if re.search(
        rf"(?<!\w){re.escape(doc['filename'])}(?!\w)", message, re.IGNORECASE)]
    text = " ".join(message.casefold().split())
    adjacent = bool(re.search(r"\b(?:adjacent|neighboring|neighbouring|surrounding) (?:pages?|passages?|context)\b", text))
    page_match = re.search(r"\bpages?\s+(\d+)(?:\s*[-–]\s*(\d+))?\b", text)
    if page_match:
        if (len(re.findall(r"\bpages?\s+\d+", text)) > 1
                or re.match(r"\s*(?:,|and)\s*\d+", text[page_match.end():])):
            return Selection(clarification="Please request one page or a single contiguous page range at a time.")
        pdfs = [doc for doc in (named or documents) if doc["file_type"] == "pdf"]
        if len(pdfs) != 1:
            return Selection(clarification="Which PDF should I use? Please include its exact filename.")
        doc = pdfs[0]
        first, last = int(page_match[1]), int(page_match[2] or page_match[1])
        if first < 1 or last < first or last > (doc["page_count"] or 0):
            return Selection(clarification=f"That page range is outside this PDF's {doc['page_count']} pages.")
        positions = [row for row in _positions(service, ws, doc["id"])
                     if first <= row["location"].get("page", 0) <= last]
        present = {row["location"]["page"] for row in positions}
        missing = sorted(set(range(first, last + 1)) - present)
        if missing:
            coverage = service.store.public(doc)["extraction"]
            failed = set()
            if coverage:
                failed = {page for a, b in coverage["failed_page_ranges"] for page in range(a, b + 1)}
            reason = "extraction failed" if any(page in failed for page in missing) else "no indexed text is available"
            return Selection(clarification=f"I cannot examine all requested pages: {reason} "
                                           f"on page(s) {', '.join(map(str, missing))}.")
        ids = _sample(positions, TOP_K - 2 if adjacent else TOP_K)
        page_selected = len(ids)
        if adjacent:
            surrounding = [row for row in _positions(service, ws, doc["id"])
                           if row["location"].get("page") in {first - 1, last + 1}]
            ids.extend(_sample(surrounding, min(2, TOP_K - len(ids))))
        notice = (f"Partial page coverage: examining {page_selected} of {len(positions)} indexed passages "
                  f"from pages {first}–{last}." if page_selected < len(positions) else "")
        if adjacent:
            notice = (notice + " " if notice else "") + "Requested adjacent context is included as separate cited passages."
        return Selection(_load(service, ids), notice)

    comparing = bool(re.search(r"\bcompar(?:e|ison)|\bdifferences? between\b", text))
    if comparing:
        if not named:
            topics = re.fullmatch(r"(?:please )?compare (.+?) (?:and|with|versus|vs\.?) (.+?)[.!?]?", query,
                                  re.IGNORECASE)
            if topics:
                hits = []
                for topic in topics.groups():
                    evidence = service.search(SearchRequest(ws, topic, TOP_K // 2))
                    if not evidence.hits:
                        return Selection(clarification="I cannot complete this comparison: one requested topic has no "
                                                       "accepted evidence. Please narrow the comparison.")
                    hits.extend(hit for hit in evidence.hits if hit.chunk_id not in {h.chunk_id for h in hits})
                return Selection(tuple(hits), "Comparison uses independently retrieved evidence for each topic; "
                                              "it is not a complete review of the files.")
        if len(named) != 2 or named[0]["filename"].casefold() == named[1]["filename"].casefold():
            return Selection(clarification="Which two files should I compare? Please include two distinct exact filenames "
                                           "and the topic to compare.")
        topic = query
        for doc in named:
            topic = re.sub(re.escape(doc["filename"]), "", topic, flags=re.IGNORECASE)
        topic = re.sub(r"\b(?:compare|comparison|differences?|between|and|versus|vs|with|on|of|the|files?)\b",
                       " ", topic, flags=re.IGNORECASE).strip(" .?!,:\"' ")
        sides = []
        if not topic:
            return Selection(clarification="Which topic should I compare across those two files?")
        for doc in named:
            evidence = service.search(SearchRequest(ws, topic, TOP_K // 2, frozenset({doc["id"]})))
            if not evidence.hits:
                return Selection(clarification="I cannot complete this comparison: one requested file has no accepted "
                                               "evidence for that topic. Try a narrower topic or check both files.")
            sides.extend(evidence.hits)
        return Selection(tuple(sides), "Comparison uses separately retrieved passages from each requested file; "
                                      "it is not a complete review of either file.")

    # Filename-only/global summaries use an evenly spaced source sample, including the end.
    summary = is_overview(message)
    if named and re.fullmatch(r"\s*(?:please\s+)?summari[sz]e\s+.+[.!?]?\s*", message, re.IGNORECASE):
        remainder = message
        for doc in named:
            remainder = re.sub(re.escape(doc["filename"]), "", remainder, flags=re.IGNORECASE)
        summary = bool(re.fullmatch(r"\s*(?:please\s+)?summari[sz]e(?:\s|[\"'.,!?]|\band\b)*",
                                    remainder, re.IGNORECASE))
    if summary:
        scoped = named or documents
        if not scoped:
            return Selection(clarification="There are no indexed files to summarize in this workspace.")
        total = sum(doc["chunk_count"] for doc in scoped)
        selected_docs = scoped[:TOP_K]
        ids = []
        for index, doc in enumerate(selected_docs):
            slots = TOP_K // len(selected_docs) + (index < TOP_K % len(selected_docs))
            ids.extend(_sample(_positions(service, ws, doc["id"]), slots))
        notice = (f"Partial summary: examining {len(ids)} of {total} indexed passages across "
                  f"{len(selected_docs)} of {len(scoped)} files. This is a source sample, not a full-document review."
                  if len(ids) < total or len(selected_docs) < len(scoped) else
                  "Summary covers the indexed text only; PDF extraction may omit unreadable or image-only content.")
        return Selection(_load(service, ids), notice)

    if re.search(r"\b(?:missing|gaps?|not covered|checklist)\b", text):
        topics = re.findall(r"^\s*(?:[-*]|\d+[.)])\s+(.+?)\s*$", message, re.MULTILINE)
        if not topics or len(topics) > TOP_K or len(named) != 1:
            return Selection(clarification="Please provide one exact filename and an explicit reference checklist "
                                           "of up to five bullet points. Retrieved passages cannot establish absence.")
        hits, statuses = [], []
        for number, topic in enumerate(topics, 1):
            found = service.search(SearchRequest(ws, topic, 1, frozenset({named[0]["id"]}))).hits
            statuses.append(f"item {number}: " + ("candidate passage located" if found else "unconfirmed"))
            hits.extend(hit for hit in found if hit.chunk_id not in {h.chunk_id for h in hits})
        notice = ("Checklist search: " + "; ".join(statuses)
                  + ". Candidate passages still require support checking; unconfirmed does not mean absent from the file.")
        return Selection(tuple(hits), notice) if hits else Selection(clarification=notice)

    if len(named) > 1:
        return Selection(clarification="Please choose one exact filename, or ask to compare two files on a topic.")
    if named:
        if sum(doc["filename"].casefold() == named[0]["filename"].casefold() for doc in documents) > 1:
            return Selection(clarification="Several files have that filename. Rename the source or use an unambiguous file.")
        evidence = service.search(SearchRequest(ws, query, 2 if adjacent else TOP_K, frozenset({named[0]["id"]})))
        return Selection(_neighbors(service, ws, evidence.hits), "Requested neighboring passages are separate sources."
                         ) if adjacent else Selection(evidence.hits)
    if adjacent:
        evidence = service.search(SearchRequest(ws, query, 2))
        return Selection(_neighbors(service, ws, evidence.hits), "Requested neighboring passages are separate sources.")
    return None
