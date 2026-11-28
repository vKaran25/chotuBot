"""Build the fictional Atlas PDF, verify all synthetic sources, and index their facts.

This is fixture preparation, not a model/retrieval evaluation. It never starts the app.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
import sys
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[3]
REVIEW = Path(__file__).resolve().parent
SYN = ROOT / "evals/fixtures/synthetic"
LOCAL = ROOT / "evals/reviews/_local"
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"
os.environ["HF_HOME"] = str(LOCAL / "hf-cache")
os.environ["XDG_CACHE_HOME"] = str(LOCAL / "cache")
sys.path.insert(0, str(ROOT / "backend"))
from app.rag.extract import validate_and_extract
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import LongTable, PageBreak, Paragraph, Preformatted, SimpleDocTemplate, Spacer, TableStyle

BANNER = "FICTIONAL DOCUMENT - not real-world information"
PDF_SOURCE = SYN / "atlas-api-reference.source.md"
PDF_OUT = SYN / "atlas-api-reference.pdf"
DOCS = [
    ("SYN-01", "qa-policy-defect-codes.md", 1200),
    ("SYN-02-V1.2", "meridian-spec-v1.2.md", 1500),
    ("SYN-02-V2.0", "meridian-spec-v2.0.md", 1500),
    ("SYN-03", "atlas-api-reference.pdf", 3500),
    ("SYN-04", "helios-architecture-guide.md", 6000),
    ("SYN-05", "incident-report-014.txt", 2500),
    ("SYN-06", "project-notes-lookalikes.md", 1500),
]


def write_json(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def body(text: str) -> tuple[str, int]:
    lines = text.splitlines()
    assert lines[0] == "---" and "synthetic: true" in lines[:10], "Missing synthetic front matter"
    stop = lines.index("---", 1)
    content = "\n".join(lines[stop + 1:])
    assert content.startswith(BANNER), "Missing first-content fictional banner"
    return content, stop + 2


def blocks(text: str, first_line: int = 1):
    """Yield source blocks with heading paths; retain tables row-by-row and entire code blocks."""
    lines = text.splitlines()
    stack = []
    i = 0
    while i < len(lines):
        raw = lines[i]
        heading = re.match(r"^(#{1,5}) (.+)$", raw)
        plain_heading = re.match(r"^\d+[A-Z]?\.\s+[A-Z][A-Z -]+$", raw)
        plain_title = raw.startswith("INCIDENT REPORT 014:")
        if heading or plain_heading or plain_title:
            if heading:
                level, title = len(heading[1]), heading[2]
            else:
                level, title = (1 if plain_title else 2), raw
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, title))
            yield "heading", " > ".join(s[1] for s in stack), raw, first_line + i
            i += 1
            continue
        section = " > ".join(s[1] for s in stack) or "Document preamble"
        if not raw.strip() or raw.startswith("<!--") or raw == BANNER:
            i += 1
            continue
        if raw.startswith("```"):
            start = i
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                i += 1
            assert i < len(lines), "Unclosed code fence"
            yield "code", section, "\n".join(lines[start + 1:i]), first_line + start
            i += 1
            continue
        if raw.startswith("|"):
            if not re.fullmatch(r"[| :\-]+", raw):
                yield "table row", section, raw, first_line + i
            i += 1
            continue
        start = i
        i += 1
        while i < len(lines) and lines[i].strip() and not lines[i].startswith(("#", "|", "```", "<!--")):
            i += 1
        yield "prose", section, "\n".join(lines[start:i]), first_line + start


def inline(text: str) -> str:
    # Escape first: source data must never become executable markup.
    escaped = escape(" ".join(text.splitlines()))
    return re.sub(r"`([^`]+)`", r'<font name="Courier">\1</font>', escaped)


def build_pdf() -> None:
    text, _ = body(PDF_SOURCE.read_text(encoding="utf-8"))
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="AtlasBody", fontName="Helvetica", fontSize=10,
                              leading=14, spaceAfter=8, alignment=TA_LEFT))
    styles.add(ParagraphStyle(name="AtlasCell", fontName="Helvetica", fontSize=8.4,
                              leading=11, spaceAfter=0))
    styles.add(ParagraphStyle(name="AtlasCode", fontName="Courier", fontSize=8,
                              leading=11, leftIndent=7, spaceAfter=9))
    story = [Paragraph("synthetic: true", styles["AtlasBody"]),
             Paragraph(BANNER, styles["AtlasBody"])]
    lines = text.splitlines()
    i = 1  # Banner already placed as the first body content.
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if line == "<!-- pagebreak -->":
            story.append(PageBreak())
            i += 1
            continue
        if line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            style = styles["Title" if level == 1 else f"Heading{min(level - 1, 3)}"]
            story.append(Paragraph(inline(line[level:].strip()), style))
            i += 1
            continue
        if line.startswith("```"):
            i += 1
            code = []
            while i < len(lines) and not lines[i].startswith("```"):
                assert stringWidth(lines[i], "Courier", 8) <= 505, "Code line would overflow the PDF"
                code.append(lines[i])
                i += 1
            assert i < len(lines), "Unclosed code fence"
            story.append(Preformatted("\n".join(code), styles["AtlasCode"]))
            i += 1
            continue
        if line.startswith("|"):
            table = []
            while i < len(lines) and lines[i].startswith("|"):
                row = lines[i]
                if not re.fullmatch(r"[| :\-]+", row):
                    table.append([Paragraph(inline(cell.strip()), styles["AtlasCell"])
                                  for cell in row.strip("|").split("|")])
                i += 1
            columns = len(table[0])
            assert all(len(row) == columns for row in table)
            widths = {2: [225, 297], 3: [164, 65, 293], 4: [118, 76, 55, 273]}[columns]
            flow = LongTable(table, colWidths=widths, repeatRows=1, hAlign="LEFT")
            flow.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E9EEF3")),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#B4BEC7")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]))
            story.extend([flow, Spacer(1, 10)])
            continue
        paragraph = [line]
        i += 1
        while i < len(lines) and lines[i].strip() and not lines[i].startswith(("#", "|", "```", "<!--")):
            paragraph.append(lines[i])
            i += 1
        story.append(Paragraph(inline("\n".join(paragraph)), styles["AtlasBody"]))

    def page_marks(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#5D3841"))
        canvas.drawString(45, 772, BANNER)
        canvas.setFillColor(colors.HexColor("#444444"))
        canvas.drawString(45, 24, "Atlas Mosaic API | fictional fixture | synthetic: true")
        canvas.drawRightString(567, 24, f"Page {doc.page}")
        canvas.restoreState()

    def stable_canvas(*args, **kwargs):
        kwargs["invariant"] = 1
        return Canvas(*args, **kwargs)

    out = BytesIO()
    doc = SimpleDocTemplate(out, pagesize=letter, leftMargin=45, rightMargin=45,
                            topMargin=43, bottomMargin=43, title="Atlas Mosaic API reference",
                            author="Fictional chotuBot evaluation corpus",
                            subject="synthetic: true; FICTIONAL DOCUMENT - not real-world information")
    doc.build(story, onFirstPage=page_marks, onLaterPages=page_marks, canvasmaker=stable_canvas)
    data = out.getvalue()
    if PDF_OUT.exists():
        assert PDF_OUT.read_bytes() == data, "PDF already exists with different bytes; investigate rather than overwrite"
    else:
        with PDF_OUT.open("xb") as output:
            output.write(data)


def verify_and_index() -> None:
    inventory = []
    ledger = [
        "---", "synthetic: true", "counts_for_retrieval: false", "---", BANNER,
        "", "# Synthetic facts ledger", "",
        "This is supporting material, NOT a retrieval input or an independent answer source.",
        "Every authored prose block, table row, heading, and code example is indexed verbatim.",
        "An entry may contain several related facts; all its clauses belong to the named source.",
        "Narrative procedures are included so planted facts outside tables are not omitted.",
        "The Atlas authoring source is indexed by section, and the delivered PDF is also indexed",
        "in full by physical page. Golden evidence must cite the PDF, not its authoring source.",
        "Front matter is administrative metadata. Headings identify context; they are not evidence",
        "that an omitted value exists. Intentional gaps are explicitly retained in their source blocks.",
        "",
    ]
    ledger_count = 0
    for doc_id, name, target in DOCS:
        path = SYN / name
        data = path.read_bytes()
        extracted = validate_and_extract(name, data)
        if name.endswith(".pdf"):
            source = PDF_SOURCE
            text = "\n".join(section.text for section in extracted.sections)
            assert BANNER in text and "synthetic: true" in text
            assert len(extracted.sections) == extracted.page_count
            write_json(REVIEW / "atlas_extracted_pages.json", {
                "doc_id": doc_id, "source_sha256": digest(data),
                "pages": [{"page": s.location["page"], "text": s.text} for s in extracted.sections],
            })
        else:
            source = path
            text = data.decode("utf-8")
            body(text)
            assert f"doc_id: {doc_id}" in text
        words = len(text.split())
        assert abs(words - target) / target <= 0.10, f"{name}: {words} words, target approximately {target}"
        for collision in ("Orion", "Kestrel Lab", "Ladakh", "Rajasthan"):
            assert collision.casefold() not in text.casefold(), f"Existing-fixture name collision: {name}: {collision}"
        row = {"doc_id": doc_id, "filename": name, "path": path.relative_to(ROOT).as_posix(),
               "synthetic": True, "counts_for_retrieval": True, "bytes": len(data),
               "words": words, "approximate_target_words": target,
               "sha256": digest(data), "pages": extracted.page_count,
               "status": "awaiting_owner_synthetic_review"}
        if extracted.page_count:
            row["characters_per_page"] = [
                {"page": s.location["page"], "characters": len(s.text)} for s in extracted.sections
            ]
        inventory.append(row)
        content, line = body(source.read_text(encoding="utf-8"))
        for index, (kind, section, quote, source_line) in enumerate(blocks(content, line), 1):
            ledger_count += 1
            ledger += [
                f"## {doc_id}-F{index:03d}", "",
                f"- File: `{source.name}`",
                f"- Section: {section}",
                f"- Source line: {source_line}",
                f"- Entry type: {kind}",
            ]
            if name.endswith(".pdf"):
                ledger.append("- Delivered retrieval document: `atlas-api-reference.pdf`; see the page entries below.")
            ledger += ["", "~~~text", quote, "~~~", ""]
        if name.endswith(".pdf"):
            for s in extracted.sections:
                ledger_count += 1
                ledger += [
                    f'## {doc_id}-PAGE-{s.location["page"]:02d}', "",
                    "- File: `atlas-api-reference.pdf`",
                    f'- Section: physical PDF page {s.location["page"]}',
                    "- Entry type: complete extracted page; includes all facts on this page",
                    "", "~~~text", s.text, "~~~", "",
                ]

    helios = (SYN / "helios-architecture-guide.md").read_text(encoding="utf-8")
    heading_counts = Counter(len(m[1]) for m in re.finditer(r"^(#{1,6}) ", helios, re.M))
    assert set(heading_counts) == {1, 2, 3, 4, 5}, "Helios must use exactly five heading levels"
    hel = validate_and_extract("helios-architecture-guide.md", helios.encode("utf-8"))
    failures = [s for s in hel.sections if (s.location.get("heading") or "").endswith(" > Failure modes")]
    assert len(failures) == 7 and len({s.location["heading"] for s in failures}) == 7
    qa = (SYN / "qa-policy-defect-codes.md").read_text(encoding="utf-8")
    assert "DEF-0417" in qa and "DEF-0471" in qa and "DEF-0902" in qa
    assert not any("DEF-0902" in line for line in qa.splitlines() if line.startswith("|"))
    incident = (SYN / "incident-report-014.txt").read_text(encoding="utf-8")
    assert incident.index("5. TIMELINE") < incident.index("8. ROOT CAUSE") < incident.index("10. CORRECTIVE ACTION")
    for before, after in (("5. TIMELINE", "8. ROOT CAUSE"), ("8. ROOT CAUSE", "10. CORRECTIVE ACTION")):
        assert len(incident[incident.index(before):incident.index(after)].split()) >= 300
    assert "supersedes" in (SYN / "meridian-spec-v2.0.md").read_text(encoding="utf-8")
    (SYN / "_facts_ledger.md").write_text("\n".join(ledger) + "\n", encoding="utf-8", newline="\n")
    write_json(REVIEW / "synthetic_inventory.json", {
        "verified_at_utc": datetime.now(timezone.utc).isoformat(),
        "verification": "File integrity, structure, size, fictional labels, and actual app extraction only. No model evaluation.",
        "ledger_entries": ledger_count, "documents": inventory,
        "supporting_files_not_for_retrieval": [
            PDF_SOURCE.relative_to(ROOT).as_posix(),
            (SYN / "_facts_ledger.md").relative_to(ROOT).as_posix(),
        ],
    })
    for row in inventory:
        print(f'{row["doc_id"]} | {row["filename"]} | {row["words"]} words | {row["pages"] or "-"} pages | {row["sha256"]}')
    print("Ledger entries:", ledger_count)
    print("Helios heading-level counts:", dict(sorted(heading_counts.items())))
    print("Distinct component-specific Failure modes paths:", len(failures))


def render_pdf() -> None:
    import pymupdf
    out = LOCAL / "pdf-preview"
    out.mkdir(parents=True, exist_ok=True)
    with pymupdf.open(PDF_OUT) as document:
        for number, page in enumerate(document, 1):
            page.get_pixmap(dpi=110).save(out / f"atlas-page-{number:02d}.png")
        print(f"Rendered {len(document)} Atlas pages locally to {out}")


if __name__ == "__main__":
    assert inline("<x> & `y`") == '&lt;x&gt; &amp; <font name="Courier">y</font>'
    assert len(list(blocks("## A\n\nx\n\n| c |\n|---|\n| d |"))) == 4
    build_pdf()
    verify_and_index()
    render_pdf()
