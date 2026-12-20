"""Report entry-point readiness without opening goldens, traces, credentials or judge clients."""
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENTRY_POINTS = {
    "phase1": ("evals.evaluators.run", "evals/evaluators/run.py"),
    "phase2": ("evals.run_rag", "evals/run_rag.py"),
    "capture": ("evals.capture", "evals/capture.py"),
}


def status() -> dict:
    try:
        judge = version("deepeval")
    except PackageNotFoundError:
        judge = None
    return {
        "entry_points": {name: {"command": f"python -m {module}",
                                "source_present": (ROOT / path).is_file(), "execution": "NOT RUN"}
                         for name, (module, path) in ENTRY_POINTS.items()},
        "semantic_evaluation": {"status": "BLOCKED", "deepeval_version": judge,
                                "reason": "Requires isolated compatible dependencies, approved references, "
                                          "calibration, protected-data authorization and separate cloud/spend approval."},
        "protected_inputs": "NOT OPENED", "provider_calls": 0,
    }


if __name__ == "__main__":
    print(json.dumps(status(), indent=2))
