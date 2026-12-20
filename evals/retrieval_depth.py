"""Depth-qualified capture helpers; no datasets, providers, judges or external imports."""


def stage_at_depth(diagnostics: dict, stage: str, depth: int) -> dict:
    if depth < 1:
        raise ValueError("depth must be positive")
    value = diagnostics.get("candidate_stages", {}).get(stage)
    if not value or value.get("requested_depth", 0) < depth:
        return {"status": "unavailable", "reason": "stage_not_captured_at_requested_depth", "depth": depth}
    return {"status": "available", "depth": depth, "hits": value["hits"][:depth]}


def collect_extra_depth(retrieve, args, kwargs, depth: int = 10):
    """A separate local read after the response; never replaces generation's original top-five list."""
    if len(args) != 3 or depth < 1:
        raise ValueError("expected workspace, query, delivery limit and positive extra depth")
    return retrieve(args[0], args[1], depth, **kwargs)
