"""Profile generated PDF parsing in a separate process, without models or owner inputs."""
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from time import perf_counter

from evals.experiments.phase3_ingestion import generated_pdf
from app.rag.pdf_process import python_command

CHILD = """
import json, sys
from time import perf_counter
from app.rag.extract import _extract_pdf
data = sys.stdin.buffer.read(10 * 1024 * 1024 + 1)
started = perf_counter()
doc = _extract_pdf(data)
print(json.dumps({"pages": doc.page_count, "characters": sum(len(s.text) for s in doc.sections),
                  "parser_seconds": perf_counter() - started}))
"""


def run():
    import psutil

    rows = []
    for pages in (1, 40, 300):
        data = generated_pdf(pages)
        for repeat in range(3):
            env = {**os.environ, "CHOTU_DISABLE_DOTENV": "1", "HF_HUB_OFFLINE": "1",
                   "NVIDIA_API_KEY": "", "LANGSMITH_API_KEY": ""}
            process = subprocess.Popen(python_command(CHILD), stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)
            child = psutil.Process(process.pid)
            samples = []
            stopped = threading.Event()

            def sample():
                while not stopped.wait(.005):
                    try:
                        info = child.memory_info()
                        samples.append((info.rss, getattr(info, "private", None)))
                    except psutil.NoSuchProcess:
                        break

            thread = threading.Thread(target=sample, daemon=True)
            thread.start()
            started = perf_counter()
            try:
                output, _ = process.communicate(data, timeout=30)
            except subprocess.TimeoutExpired:
                process.kill()
                process.communicate()
                raise RuntimeError("generated parser probe exceeded its research timeout") from None
            finally:
                stopped.set()
                thread.join()
            if process.returncode != 0:
                raise RuntimeError("generated parser probe failed")
            rows.append({"pages": pages, "repeat": repeat, **json.loads(output),
                         "process_seconds": perf_counter() - started,
                         "rss_peak_sampled_bytes": max((s[0] for s in samples), default=None),
                         "private_peak_sampled_bytes": max((s[1] for s in samples if s[1] is not None), default=None)})
    return {"scope": "generated-only parser child; imports/setup included in process duration; no embeddings",
            "sample_seconds": .005, "runs": rows,
            "limitations": "Sampled peaks and benign fixtures are not adversarial safety evidence."}


if __name__ == "__main__":
    destination = Path(".p3-work/phase3-dec20-parser.json")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(run(), indent=2), encoding="utf-8")
    print(f"Saved isolated parser profile: {destination}")
