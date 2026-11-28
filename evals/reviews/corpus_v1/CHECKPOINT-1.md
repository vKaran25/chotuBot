# CHECKPOINT 1 - Public documents verified

All ten specified documents downloaded successfully. Original bytes were preserved.
No app code or existing fixture/dataset was changed; no evaluations or scores were run.

| ID | Filename | Bytes | Words | Pages | Full SHA-256 |
|---|---|---:|---:|---:|---|
| PUB-01 | pep-0008.txt | 50,796 | 7,153 | - | `6028935c6cb2c674d5f4d512c7ba6ce2923713b1c47ce1a78adc690db817fc5d` |
| PUB-02 | google-python-style-guide.md | 117,441 | 15,138 | - | `45ad9731b1142f97ce010942c1ae21f0d921b77b1d17a867e12a4b4fabfb4419` |
| PUB-03 | openapi-3.1.0.md | 131,397 | 15,816 | - | `3b84a5436c2ec7949aebc43d8eb09c658109e5172a5e7889f694a2c6d475e517` |
| PUB-04 | rfc-9457.txt | 34,106 | 4,442 | - | `f2b3db92fb0bf3489cb3841a0da0c0d88dff40797b64d40b6123085183886c7b` |
| PUB-05 | pagerduty-incident-commander.md | 25,709 | 4,255 | - | `cc80e3a8bd6095c835a989077630eafee9ea898a9aa3927c22c71adc5e2c19b3` |
| PUB-06 | pagerduty-severity-levels.md | 6,361 | 743 | - | `29718a49ed5a4ae01c4f33cc252335451558eab6e2f54b24dec25c285d7a176c` |
| PUB-07 | asvs-5.0.0-v6-authentication.md | 22,549 | 3,142 | - | `e1e0aaa15e48f7941560176d28eeb11ad3b9b4f9d323437c0e950b3a16cd2b23` |
| PUB-08 | asvs-4.0.3-v2-authentication.md | 30,539 | 4,817 | - | `ea47056e8e8fc0df9780814a0be23d378eb5f00bc9ab89c7811fce12cd2c0744` |
| PUB-09 | nist-sp-800-218-ssdf-1.1.pdf | 739,891 | 14,272 | 36 | `617746e553a9e2da49bfbd4eef0dfc3094758a39b869314e4173ac36605cde22` |
| PUB-10 | langgraph-graph-api.md | 32,947 | 3,810 | - | `2b0196139202405300ad11bec064bc1116ca6614d3fb7faab1c446fcd3dbe20e` |

## Findings

- Counts use Python whitespace splitting, including source markup; PDF words use the app-extracted text.
- OpenAPI: 15,816 words versus approximate 15,814; ASVS 4.0.3: 4,817 versus 4,688; LangGraph: 3,810 versus 3,809. None exceeds the agreed 20% stop threshold.
- ASVS 4.0.3's pinned license is CC BY-SA 3.0, not 4.0. Its notice and full official legal text are retained.
- PEP 8 expressly dedicates the document to the public domain.
- LangGraph's MDX snippet imports are absent from the standalone file. They were not fetched and cannot supply answers.
- The NIST PDF has 36 physical pages with text on every page. Physical PDF page numbers, not printed page labels, will anchor evidence.
- Detailed source, version, publisher, and license attribution is in `evals/fixtures/public/ATTRIBUTION.md`.
- Verification used chotuBot's actual `app.rag.extract.validate_and_extract` with pypdf 7.2.0. Exact environment versions are in `toolchain.json`.

## NIST extracted characters per physical PDF page

| Page | Characters | Page | Characters | Page | Characters |
|---:|---:|---:|---:|---:|---:|
| 1 | 325 | 13 | 3,185 | 25 | 4,377 |
| 2 | 826 | 14 | 5,785 | 26 | 2,553 |
| 3 | 3,045 | 15 | 4,210 | 27 | 3,944 |
| 4 | 2,384 | 16 | 5,767 | 28 | 239 |
| 5 | 3,167 | 17 | 5,129 | 29 | 2,467 |
| 6 | 1,554 | 18 | 4,692 | 30 | 2,621 |
| 7 | 980 | 19 | 3,281 | 31 | 2,351 |
| 8 | 2,376 | 20 | 4,687 | 32 | 1,064 |
| 9 | 1,148 | 21 | 5,539 | 33 | 1,999 |
| 10 | 3,479 | 22 | 3,982 | 34 | 1,643 |
| 11 | 3,066 | 23 | 5,689 | 35 | 218 |
| 12 | 3,727 | 24 | 4,556 | 36 | 1,585 |

No scores were computed. These are file-integrity and extraction checks only.
The corpus is NOT frozen yet; synthetic review and the owner's freeze commit/tag are still pending.
