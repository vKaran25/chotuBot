"""Compatibility status is not a benchmark pass and cannot touch protected files."""
def test_status_does_not_import_judge_or_read_datasets(monkeypatch):
    import builtins
    from evals.adapters import compatibility

    original_import = builtins.__import__

    def guarded(name, *args, **kwargs):
        if name.split(".")[0] in {"deepeval", "langsmith", "openai"}:
            raise AssertionError("compatibility status must not import a judge/client")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded)
    result = compatibility.status()
    assert result["protected_inputs"] == "NOT OPENED" and result["provider_calls"] == 0
    assert result["semantic_evaluation"]["status"] == "BLOCKED"
    assert all(value["source_present"] and value["execution"] == "NOT RUN"
               for value in result["entry_points"].values())
