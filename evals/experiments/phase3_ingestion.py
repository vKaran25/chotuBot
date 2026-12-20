"""Generated ingestion work only; no database, owner inputs, generation or network."""
from __future__ import annotations

import argparse
import json
import os
import platform
from io import BytesIO
from pathlib import Path
from time import perf_counter
import tracemalloc

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.rag.config import MAX_FILE_BYTES
from app.rag.extract import validate_and_extract
from app.rag.structured import WordTokenizer, structured_chunks


def generated_pdf(pages: int) -> bytes:
    if not 1 <= pages <= 300:
        raise ValueError("synthetic workload must contain 1–300 pages")
    writer = PdfWriter()
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    for number in range(1, pages + 1):
        page = writer.add_blank_page(width=612, height=792)
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
        })
        # Fixed, visible 48-line pages; no compressed-stream or layout-complexity claim.
        lines = [f"Page {number} line {line}: AVL deletion restores balance using tree rotations."
                 for line in range(1, 49)]
        stream = DecodedStreamObject()
        stream.set_data(("BT /F1 10 Tf 36 750 Td " + " 0 -14 Td ".join(
            f"({text}) Tj" for text in lines) + " ET").encode("ascii"))
        page.replace_contents(stream)
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def measure(data: bytes, tokenizer) -> dict:
    started = perf_counter()
    extracted = validate_and_extract("generated.pdf", data, structure_aware=True)
    extracted_at = perf_counter()
    chunks = structured_chunks("generated", extracted, tokenizer, "profile-structured-v3", 256, 32)
    finished = perf_counter()
    return {
        "input_bytes": len(data), "pages": extracted.page_count,
        "characters": sum(len(section.text) for section in extracted.sections), "chunks": len(chunks),
        "extraction_seconds": extracted_at - started, "chunking_seconds": finished - extracted_at,
        "total_seconds": finished - started,
    }


def profile(tokenizer, *, sizes=(1, 10, 40, 100, 300), repetitions=3) -> dict:
    if not 1 <= repetitions <= 10:
        raise ValueError("repetitions must be between 1 and 10")
    rows = []
    for pages in sizes:
        data = generated_pdf(pages)
        if len(data) > MAX_FILE_BYTES:
            raise ValueError("generated fixture exceeds the approved input bound")
        runs = [measure(data, tokenizer) for _ in range(repetitions)]
        # Separate run: tracing overhead must not contaminate the timing samples.
        tracemalloc.start()
        try:
            measure(data, tokenizer)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        rows.append({"pages": pages, "runs": runs, "python_peak_allocated_bytes": peak})
    return {
        "platform": platform.platform(), "python": platform.python_version(),
        "processor": platform.processor(), "logical_cpus": os.cpu_count(),
        "tokenizer": tokenizer.identity, "repetitions": repetitions, "workloads": rows,
        "timing_boundary": "extraction plus structured chunking; tokenizer preloaded",
        "limitations": [
            "No embedding, file/database write, FAISS rebuild, concurrency or generation measurements.",
            "Python traced allocations exclude native model/tokenizer memory and are not process RSS.",
            "Generated uncompressed text PDFs do not characterize malformed or compressed-stream resource use.",
            "Three timing samples cannot establish a reliable p95 or a safe hard timeout.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cached-tokenizer", action="store_true")
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    tokenizer = WordTokenizer()
    setup = perf_counter()
    if args.cached_tokenizer:
        if os.environ.get("HF_HUB_OFFLINE") != "1":
            parser.error("--cached-tokenizer requires HF_HUB_OFFLINE=1")
        from app.config import REPO_ROOT
        from app.rag.embeddings import FastEmbedEmbedder
        tokenizer = FastEmbedEmbedder(REPO_ROOT / ".p3-work/models").tokenizer()
    setup_seconds = perf_counter() - setup
    report = profile(tokenizer, repetitions=args.repetitions)
    report["tokenizer_setup_seconds"] = setup_seconds
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Saved synthetic ingestion profile: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
