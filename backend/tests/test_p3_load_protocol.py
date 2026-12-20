"""Operational workload self-check uses hash embeddings and no native profiler dependency."""
def test_generated_load_protocol_is_reproducible_and_bounded(tmp_path, monkeypatch):
    from evals.experiments import phase3_load

    monkeypatch.setattr(phase3_load, "measured", lambda function: (
        function(), {"seconds": 0.0, "cpu_seconds": 0.0, "rss_baseline_bytes": 0,
                     "rss_peak_sampled_bytes": 0, "rss_after_bytes": 0, "ingestion": {}}))
    report = phase3_load.run(tmp_path, sizes=(1,), repeats=1, document_counts=(1,), cycles=1)
    assert report["workload"] == {"sizes": [1], "repeats": 1, "document_counts": [1],
                                  "sustained_cycles": 1, "memory_sampling_seconds": .05}
    assert report["size_runs"][0]["selected"] > 0
    assert report["concurrent"]["selected"] > 0 and len(report["sustained"]) == 1
    assert report["configuration"]["embedder"] == "hash"
