"""Disposable development counterexamples for a text-only PDF heading heuristic."""


def compare_heading_heuristic() -> dict:
    # These labels describe generated fixture roles, not acceptance benchmark annotations.
    fixtures = [
        ("section_title", "AVL Trees", True),
        ("code_label", "RETURN VALUE", False),
        ("repeated_header", "CONFIDENTIAL", False),
        ("table_header", "KEY VALUE", False),
        ("ordinary_sentence", "AVL deletion restores balance.", False),
    ]
    rows = []
    for role, first_line, heading in fixtures:
        candidate = (len(first_line) <= 80 and not first_line.endswith(".")
                     and all(word[0].isupper() for word in first_line.split()))
        rows.append({"fixture_role": role, "expected_heading": heading, "candidate_heading": candidate})
    return {"cases": rows, "false_assignments": sum(row["candidate_heading"] and not row["expected_heading"]
                                                   for row in rows),
            "decision": "retain page-local source text; do not infer PDF headings from text casing",
            "limitations": "Synthetic counterexamples only; no typography/layout classifier or quality superiority claim."}
