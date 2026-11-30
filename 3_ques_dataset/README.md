# Original PDFs for the 30 added questions

Place both original PDFs directly in this folder:

- The **30-page** *Building Effective AI Agents* guide.
- The **38-page combined OSTEP extract** containing chapters 4, 7 and 8.

Original filenames are fine: `evals/run_rag.py` identifies each PDF by its page
count. If there is more than one matching PDF, specify `--agents-pdf` and
`--ostep-pdf` explicitly instead.

These files are ignored by Git until redistribution permissions are established.
This README does not contain or recreate either original PDF.

See [evaluation instructions](../evals/README.md). A live run must be explicitly
started with `--live`; it is sequential, waits for slow replies, and backs off
when the provider reports rate limiting.
