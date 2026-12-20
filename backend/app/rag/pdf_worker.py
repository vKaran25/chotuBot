"""Private parser entry point. Parent applies OS limits before sending PDF bytes."""
import json
import sys
from dataclasses import asdict


def main():
    from app.rag.config import MAX_FILE_BYTES
    from app.rag.errors import DocumentError
    from app.rag.extract import _extract_pdf

    try:
        data = sys.stdin.buffer.read(MAX_FILE_BYTES + 1)
        if len(data) > MAX_FILE_BYTES:
            raise DocumentError(413, "file_too_large", "The file is larger than 10 MB.")
        extracted = _extract_pdf(data)
        result = {"extracted": asdict(extracted)}
    except MemoryError:
        result = {"error": {"status": 413, "code": "pdf_resource_limit", "message": "The PDF parser exceeded its memory budget."}}
    except DocumentError as exc:
        result = {"error": {"status": exc.status_code, "code": exc.code, "message": exc.message}}
    except Exception:
        result = {"error": {"status": 503, "code": "pdf_parser_unavailable", "message": "The isolated PDF parser failed."}}
    sys.stdout.buffer.write(json.dumps(result, ensure_ascii=False).encode("utf-8"))


if __name__ == "__main__":
    main()
