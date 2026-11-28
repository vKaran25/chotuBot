# Public-document attribution

These documents were downloaded on 2026-11-28 UTC for a local chotuBot
evaluation corpus. The downloaded document bytes are unmodified. The SHA-256
digests and HTTP receipts are recorded in
`evals/reviews/corpus_v1/public_inventory.json`.

Only the ten explicitly registered documents are retrieval inputs. This file,
license files, and extraction reports are supporting material, not knowledge
sources for questions. Redistribution remains subject to each source's own
terms; this collection does not relicense its contents.

| ID | Title | Publisher / attribution | Pinned reference or publication | License / notice | Local license text |
|---|---|---|---|---|---|
| PUB-01 | PEP 8 — Style Guide for Python Code | Python PEPs; authors Guido van Rossum, Barry Warsaw, Alyssa Coghlan | `c245830396106da832e7761e2a57cfec2265946e` | Public-domain dedication in the document's Copyright section | `../licenses/PUB-01-public-domain-notice.txt` |
| PUB-02 | Google Python Style Guide | Google / google/styleguide contributors | `8bdadbb0732b387aaa26f553dd9033484d1a2071` | CC BY 3.0 Unported | `../licenses/PUB-02-LICENSE.txt` |
| PUB-03 | OpenAPI Specification, Version 3.1.0 | OpenAPI Initiative / OpenAPI Specification contributors | `42a9e3d4eddade52363a5c4fac852e80681c2fe5` | Apache-2.0 | `../licenses/PUB-03-LICENSE.txt` |
| PUB-04 | RFC 9457 — Problem Details for HTTP APIs | IETF; M. Nottingham, E. Wilde, S. Dalal; copyright 2023 IETF Trust and identified authors | RFC 9457, July 2023; obsoletes RFC 7807 | IETF Trust notice; code components have the Revised BSD terms stated in that notice | `../licenses/PUB-04-IETF-Trust-notice.txt` |
| PUB-05 | Incident Commander | PagerDuty, Inc.; copyright 2016 PagerDuty, Inc. | `464fc9d3e47e19e9d8da17cec1a41dc09624e95a` | Apache-2.0 | `../licenses/PUB-05-06-LICENSE.txt` |
| PUB-06 | Severity Levels | PagerDuty, Inc.; copyright 2016 PagerDuty, Inc. | `464fc9d3e47e19e9d8da17cec1a41dc09624e95a` | Apache-2.0 | `../licenses/PUB-05-06-LICENSE.txt` |
| PUB-07 | ASVS 5.0.0 — V6 Authentication | OWASP Application Security Verification Standard project and contributors | `5cf9b032440be53ce345ab3c130fda46ba1ce7a2` | CC BY-SA 4.0 International | `../licenses/PUB-07-LICENSE.md` |
| PUB-08 | ASVS 4.0.3 — V2 Authentication | OWASP Application Security Verification Standard project and contributors | `d31389d213b320cc2ef0cb1c30792cc80104d8ff` | CC BY-SA 3.0 Unported, as specified by this pinned revision's LICENSE.md; not CC BY-SA 4.0 | `../licenses/PUB-08-LICENSE.md` and `../licenses/CC-BY-SA-3.0-legalcode.txt` |
| PUB-09 | Secure Software Development Framework (SSDF) Version 1.1: Recommendations for Mitigating the Risk of Software Vulnerabilities | National Institute of Standards and Technology; Murugiah Souppaya, Karen Scarfone, Donna Dodson | NIST SP 800-218, February 2022; DOI `10.6028/NIST.SP.800-218` | Publication states it is not subject to copyright in the United States; NIST attribution appreciated. Preserve its authority and non-endorsement notices. | `../licenses/PUB-09-NIST-notice.txt` |
| PUB-10 | Graph API overview | LangChain; copyright 2025 LangChain | `ba020fb8603ab6480628cad12ef7605a36f89f21` | MIT | `../licenses/PUB-10-LICENSE.txt` |

## Exact download URLs

- PUB-01: https://raw.githubusercontent.com/python/peps/c245830396106da832e7761e2a57cfec2265946e/peps/pep-0008.rst
- PUB-02: https://raw.githubusercontent.com/google/styleguide/8bdadbb0732b387aaa26f553dd9033484d1a2071/pyguide.md
- PUB-03: https://raw.githubusercontent.com/OAI/OpenAPI-Specification/42a9e3d4eddade52363a5c4fac852e80681c2fe5/versions/3.1.0.md
- PUB-04: https://www.rfc-editor.org/rfc/rfc9457.txt
- PUB-05: https://raw.githubusercontent.com/PagerDuty/incident-response-docs/464fc9d3e47e19e9d8da17cec1a41dc09624e95a/docs/training/incident_commander.md
- PUB-06: https://raw.githubusercontent.com/PagerDuty/incident-response-docs/464fc9d3e47e19e9d8da17cec1a41dc09624e95a/docs/before/severity_levels.md
- PUB-07: https://raw.githubusercontent.com/OWASP/ASVS/5cf9b032440be53ce345ab3c130fda46ba1ce7a2/5.0/en/0x15-V6-Authentication.md
- PUB-08: https://raw.githubusercontent.com/OWASP/ASVS/d31389d213b320cc2ef0cb1c30792cc80104d8ff/4.0/en/0x11-V2-Authentication.md
- PUB-09: https://nvlpubs.nist.gov/nistpubs/specialpublications/nist.sp.800-218.pdf
- PUB-10: https://raw.githubusercontent.com/langchain-ai/docs/ba020fb8603ab6480628cad12ef7605a36f89f21/src/oss/langgraph/graph-api.mdx

## Format and completeness notes

- PUB-01 is the original reStructuredText source saved as the requested `.txt`;
  it is not a rendered or cleaned version.
- PUB-10 is the original MDX source saved as the requested `.md`. Its imported
  code snippets, linked pages, and images were not downloaded. Questions must
  not assume those missing files are present.
- PUB-06 contains a raw HTML table inside Markdown. The table source is
  preserved, not converted.
- For RFC and NIST URLs, the version/publication identifiers identify the
  intended editions; the recorded SHA-256 digest pins the actual downloaded
  bytes. Their URLs are not commit-addressed.
- The official CC BY-SA 3.0 legal-code HTML was also retained alongside its
  plain-text version. The pinned ASVS 4.0.3 license notice links that license.
