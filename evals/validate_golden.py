"""Offline golden-dataset validation. Does not answer questions or score retrieval."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import hashlib
import html
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATASET = ROOT / "evals/datasets/golden_v1.jsonl"
sys.path.insert(0, str(ROOT / "backend"))
from app.rag.extract import validate_and_extract


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def source_location(doc_id: str, text: str, offset: int) -> str:
    """Resolve the existing corpus's RST, RFC, numbered TXT, Markdown and HTML locators."""
    end = text.find("\n", offset)
    lines = text[:end if end >= 0 else len(text)].splitlines()
    stack: list[tuple[int, str]] = []
    fence = False
    for i, line in enumerate(lines):
        if doc_id == "PUB-01":
            mark = line.strip()
            if i and len(mark) >= 3 and len(set(mark)) == 1 and mark[0] in "=-~" and lines[i - 1].strip():
                level, title = {"=": 1, "-": 2, "~": 3}[mark[0]], lines[i - 1].strip()
            else:
                continue
        elif doc_id == "PUB-04":
            match = re.match(r"^(\d+(?:\.\d+)*\.)\s+(.+)$", line)
            if not match:
                continue
            level, title = len(match[1].rstrip(".").split(".")), f"{match[1]} {match[2]}"
        elif doc_id == "SYN-05":
            if line.startswith("INCIDENT REPORT 014:"):
                level, title = 1, line
            elif re.match(r"^\d+[A-Z]?\.\s+[A-Z][A-Z -]+$", line):
                level, title = 2, line
            else:
                continue
        else:
            if re.match(r"^ {0,3}(```|~~~)", line):
                fence = not fence
                continue
            match = re.match(r"^ {0,3}(#{1,6})\s+(.*?)[ \t]*#*[ \t]*$", line)
            if fence or not match:
                continue
            level = len(match[1])
            title = html.unescape(re.sub(r"<[^>]*>", "", match[2])).strip()
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, title))
    if stack:
        return " > ".join(title for _, title in stack)
    before = "\n".join(lines)
    if doc_id == "PUB-06":
        rows = list(re.finditer(r'<td class="sev-(\d)">SEV-\1</td>', before))
        if rows:
            return f'Document body (unheaded) > HTML severity table > SEV-{rows[-1][1]}'
        labels = list(re.finditer(r'^!!! (?:tip|question) "([^"]+)"', before, re.M))
        if labels:
            return f'Document body (unheaded) > admonition "{labels[-1][1]}"'
    return "Document body (unheaded)"


def evidence_position(corpus: dict, evidence: dict) -> tuple[dict, int]:
    doc_id, quote = evidence["doc_id"], evidence["quote"]
    require(doc_id in corpus, f"Evidence uses excluded or unknown source: {doc_id}")
    require(isinstance(quote, str) and bool(quote.strip()), f"Empty quote: {doc_id}")
    require(len(quote.split()) < 40, f"Quote exceeds the under-40-word limit: {doc_id}")
    for unit in corpus[doc_id]["units"]:
        offset = unit["text"].find(quote)
        while offset >= 0:
            location = f"PDF page {unit['page']}" if unit["page"] is not None else source_location(doc_id, unit["text"], offset)
            if location == evidence["section_path_or_page"]:
                return unit, offset
            offset = unit["text"].find(quote, offset + 1)
    raise ValueError(f"Quote missing at cited section/page: {doc_id} / {evidence['section_path_or_page']}")


def statistics(cases: list[dict]) -> dict:
    participation: Counter = Counter()
    for case in cases:
        ids = {e["doc_id"] for e in case["evidence"]} if case["answerable"] else set(case["absence_check"]["target_doc_ids"])
        participation.update(ids)
    return {
        "questions": len(cases),
        "answerable": sum(c["answerable"] for c in cases),
        "unanswerable": sum(not c["answerable"] for c in cases),
        "approved": sum(c["status"] == "approved" for c in cases),
        "verbatim_evidence_quotes": sum(len(c["evidence"]) for c in cases),
        "difficulty": dict(Counter(c["difficulty"] for c in cases)),
        "question_types": dict(Counter(c["question_type"] for c in cases)),
        "document_participation_including_unanswerable_targets": dict(sorted(participation.items())),
    }


def validate_cases(cases: list[dict], corpus: dict) -> dict:
    require(bool(cases), "Dataset is empty")
    ids, questions = set(), set()
    for case in cases:
        qid = case["id"]
        require(isinstance(qid, str) and bool(re.fullmatch(r"RAG-\d{3}", qid)), "Invalid question ID")
        require(qid not in ids, f"Duplicate ID: {qid}")
        ids.add(qid)
        for key in ("question", "expected_answer", "question_type", "difficulty"):
            require(isinstance(case[key], str) and bool(case[key].strip()), f"{qid}: empty {key}")
        normalized = " ".join(case["question"].casefold().split())
        require(normalized not in questions, f"Duplicate question: {qid}")
        questions.add(normalized)
        require(case["status"] == "approved", f"{qid}: question is not approved")
        require(type(case["answerable"]) is bool, f"{qid}: answerable must be boolean")
        require(case["difficulty"] in ("easy", "medium", "hard"), f"{qid}: invalid difficulty")
        require(isinstance(case["atomic_claims"], list) and isinstance(case["evidence"], list), f"{qid}: claims/evidence must be lists")
        if case["answerable"]:
            require(bool(case["atomic_claims"]) and bool(case["evidence"]), f"{qid}: missing oracle")
            require(all(isinstance(c, str) and c.strip() for c in case["atomic_claims"]), f"{qid}: empty claim")
            require("absence_check" not in case, f"{qid}: answerable case has an absence label")
            doc_ids = {e["doc_id"] for e in case["evidence"]}
            if case["question_type"] == "cross_document":
                require(len(doc_ids) >= 2, f"{qid}: cross-document case has only one source")
            if case["question_type"] == "cross_section_same_document":
                require(len(doc_ids) == 1 and len({e["section_path_or_page"] for e in case["evidence"]}) >= 2, f"{qid}: missing distinct sections")
            citations = case["evidence"]
        else:
            require(not case["atomic_claims"] and not case["evidence"], f"{qid}: abstention item has positive claims/evidence")
            check = case["absence_check"]
            require(set(check["searched_doc_ids"]) == set(corpus), f"{qid}: incomplete absence-search scope")
            require(bool(check["search_terms"]), f"{qid}: missing absence-search terms")
            require(bool(check["target_doc_ids"]) and set(check["target_doc_ids"]) <= set(corpus), f"{qid}: invalid absence target")
            require(bool(check["related_source_checks"]), f"{qid}: missing abstention context")
            citations = check["related_source_checks"]
        for evidence in citations:
            evidence_position(corpus, evidence)
    return statistics(cases)


def checked_file(root: Path, relative: str, expected_hash: str) -> Path:
    path = (root / relative).resolve()
    require(path.is_relative_to(root.resolve()), f"Path leaves repository: {relative}")
    require(path.is_file(), f"Missing file: {relative}")
    require(sha256(path.read_bytes()) == expected_hash, f"SHA-256 mismatch: {relative}")
    return path


def validate(dataset: Path = DEFAULT_DATASET, root: Path = ROOT) -> dict:
    dataset = dataset.resolve()
    meta = json.loads(dataset.with_suffix(".meta.json").read_text(encoding="utf-8"))
    require(meta["status"] == "approved", "Dataset is not approved")
    require((root / meta["question_file"]).resolve() == dataset, "Metadata names a different dataset")
    checked_file(root, meta["question_file"], meta["question_file_sha256"])
    approval = meta["approval"]
    require(bool(approval["reviewed_by"].strip()) and bool(approval["statement"].strip()), "Missing human approval provenance")
    date.fromisoformat(approval["reviewed_at"])
    manifest_path = checked_file(root, meta["manifest_file"], meta["manifest_sha256"])
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for row in manifest["documents"] + manifest["supporting_files"]:
        path = checked_file(root, row["path"], row["sha256"])
        require(path.stat().st_size == row["bytes"], f"Size mismatch: {row['path']}")
    corpus = {}
    for row in manifest["documents"]:
        if not row["counts_for_retrieval"]:
            continue
        path = root / row["path"]
        if path.suffix == ".pdf":
            extracted = validate_and_extract(path.name, path.read_bytes())
            units = [{"page": s.location["page"], "text": s.text} for s in extracted.sections]
        else:
            units = [{"page": None, "text": path.read_bytes().decode("utf-8-sig")}]
        corpus[row["doc_id"]] = {"path": row["path"], "units": units}
    data = dataset.read_text(encoding="utf-8")
    cases = [json.loads(line) for line in data.splitlines() if line.strip()]
    stats = validate_cases(cases, corpus)
    require(stats == meta["statistics"], "Dataset statistics differ from metadata")
    checked_file(root, meta["readable_file"], meta["readable_sha256"])
    readable = (root / meta["readable_file"]).read_text(encoding="utf-8")
    for case in cases:
        require(f"## {case['id']}\n" in readable and case["question"] in readable and case["expected_answer"] in readable, f"Readable copy differs: {case['id']}")
    for artifact in meta["supporting_artifacts"]:
        checked_file(root, artifact["path"], artifact["sha256"])
    require(approval["question_ids"] == [c["id"] for c in cases], "Approval scope differs from the dataset IDs")
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", nargs="?", type=Path, default=DEFAULT_DATASET)
    args = parser.parse_args()
    try:
        stats = validate(args.dataset)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(f"INVALID: {exc}", file=sys.stderr)
        raise SystemExit(1)
    print(f"VALID: {stats['approved']} approved questions, {stats['verbatim_evidence_quotes']} exact answer quotes; corpus hashes and source locations match.")
    print("Offline artifact validation only; no application evaluation or retrieval scoring.")
