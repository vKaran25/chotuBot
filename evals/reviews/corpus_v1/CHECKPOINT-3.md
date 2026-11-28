# CHECKPOINT 3 - Manifest ready for owner confirmation

This is a prepared corpus snapshot, NOT a completed freeze. No commit or tag has been created.
The owner accepted the synthetic documents with the message `approve go on`.
That acceptance does not approve any questions. No questions have been drafted yet.

## Manifest

`A:\golds\evals\fixtures\MANIFEST.json`

Manifest SHA-256: `793a38b73af6827be5669bc4efd34b6ba53944f8975471eef02130ca1d792445`

The JSON contains source URLs, pinned references, retrieval dates, publishers,
licenses/notices, attribution paths, complete hashes, and retrieval eligibility.

| ID | Class | Filename | Bytes | Words | PDF pages | Retrieval | License / notice | Full SHA-256 |
|---|---|---|---:|---:|---:|---|---|---|
| PUB-01 | public | pep-0008.txt | 50,796 | 7153 | n/a | yes | Public domain | `6028935c6cb2c674d5f4d512c7ba6ce2923713b1c47ce1a78adc690db817fc5d` |
| PUB-02 | public | google-python-style-guide.md | 117,441 | 15138 | n/a | yes | CC BY 3.0 | `45ad9731b1142f97ce010942c1ae21f0d921b77b1d17a867e12a4b4fabfb4419` |
| PUB-03 | public | openapi-3.1.0.md | 131,397 | 15816 | n/a | yes | Apache-2.0 | `3b84a5436c2ec7949aebc43d8eb09c658109e5172a5e7889f694a2c6d475e517` |
| PUB-04 | public | rfc-9457.txt | 34,106 | 4442 | n/a | yes | IETF Trust notice | `f2b3db92fb0bf3489cb3841a0da0c0d88dff40797b64d40b6123085183886c7b` |
| PUB-05 | public | pagerduty-incident-commander.md | 25,709 | 4255 | n/a | yes | Apache-2.0 | `cc80e3a8bd6095c835a989077630eafee9ea898a9aa3927c22c71adc5e2c19b3` |
| PUB-06 | public | pagerduty-severity-levels.md | 6,361 | 743 | n/a | yes | Apache-2.0 | `29718a49ed5a4ae01c4f33cc252335451558eab6e2f54b24dec25c285d7a176c` |
| PUB-07 | public | asvs-5.0.0-v6-authentication.md | 22,549 | 3142 | n/a | yes | CC BY-SA 4.0 | `e1e0aaa15e48f7941560176d28eeb11ad3b9b4f9d323437c0e950b3a16cd2b23` |
| PUB-08 | public | asvs-4.0.3-v2-authentication.md | 30,539 | 4817 | n/a | yes | CC BY-SA 3.0 | `ea47056e8e8fc0df9780814a0be23d378eb5f00bc9ab89c7811fce12cd2c0744` |
| PUB-09 | public | nist-sp-800-218-ssdf-1.1.pdf | 739,891 | 14272 | 36 | yes | NIST notice | `617746e553a9e2da49bfbd4eef0dfc3094758a39b869314e4173ac36605cde22` |
| PUB-10 | public | langgraph-graph-api.md | 32,947 | 3810 | n/a | yes | MIT | `2b0196139202405300ad11bec064bc1116ca6614d3fb7faab1c446fcd3dbe20e` |
| SYN-01 | synthetic | qa-policy-defect-codes.md | 8,111 | 1253 | n/a | yes | Unassigned; no license inferred | `4ef3b860b5428947fcc644dedc0e2599d5d5faea49074be76654731a129c6075` |
| SYN-02-V1.2 | synthetic | meridian-spec-v1.2.md | 9,428 | 1405 | n/a | yes | Unassigned; no license inferred | `cb4dd2dd62522392fa2682efc64ee7e87e37720247c3ba3af6107bde068a263d` |
| SYN-02-V2.0 | synthetic | meridian-spec-v2.0.md | 9,923 | 1456 | n/a | yes | Unassigned; no license inferred | `7aa48d1d2167b7aa041a3120623d1bc5d282a86b264e28c52afe971dc557e902` |
| SYN-03 | synthetic | atlas-api-reference.pdf | 25,583 | 3227 | 9 | yes | Unassigned; no license inferred | `033249da015f51de09b20e7570998c3efb8905d79c84dcd0d9c2486bfaa0fb0d` |
| SYN-04 | synthetic | helios-architecture-guide.md | 39,821 | 5847 | n/a | yes | Unassigned; no license inferred | `bec4dbee2c09ea2460038c1cc4bbec985095eb8aa072319bf93751e56441cd38` |
| SYN-05 | synthetic | incident-report-014.txt | 16,237 | 2401 | n/a | yes | Unassigned; no license inferred | `2f900cd7024b0e5778f85487142023e15c925ab696db946bbaf84defd5e41f87` |
| SYN-06 | synthetic | project-notes-lookalikes.md | 9,643 | 1499 | n/a | yes | Unassigned; no license inferred | `13211dadccd5b63c14cd6b7dab4e5d633f4308a5b181728b23b4629859a45959` |
| EXIST-01 | existing | orion-field-notes.md | 488 | 88 | n/a | yes | Unassigned; no license inferred | `1805aa858953f25f1dd67c357bb1ff4243b5c5d1b5fd3b811e35ee6c1c4fa42b` |
| NEG-01 | negative | unsupported-format.docx | 1,802 | 26 | n/a | no | Unassigned; no license inferred | `d79aeaaed17f6a9e16c11ecdfa950139ca25fc150372f99004d9f92928138960` |
| NEG-02 | negative | scanned-image-only.pdf | 295,677 | 0 | 1 | no | Unassigned; no license inferred | `90d37a1e35c0102b8abccf268d0fb6589a1c4f030031b7c415cbc3fceba00aa6` |
| NEG-03 | negative | malformed.pdf | 66 | n/a | n/a | no | Unassigned; no license inferred | `625c2eda3098daa0ee0c9886195c056f50bef44a6eea3c4813ac0f29e2b9f6c2` |

## What was checked

- All 18 retrieval files were reopened and passed the app's actual extraction/validation function.
- Every registered byte size, word/page count, and SHA-256 was rechecked.
- DOCX: ZIP CRC, required content types, XML, internal relationships, title style, and document text were checked.
- DOCX: app rejection was 415 `unsupported_file_type`; this is expected for a structurally valid unsupported format.
- DOCX visual rendering is not available in this environment. The owner should open it locally before freeze confirmation.
- Scanned PDF: a real Atlas page was rasterized at 150 dpi and embedded as one image, with zero text-painting operators.
- Scanned PDF: pypdf extracted zero characters; app rejection was 422 `no_extractable_text`.
- Malformed PDF: deliberately truncated after a PDF header; app rejection was 422 `unreadable_pdf`.
- Orion's full original hash and protected tracked app/dataset/Phase 2 files remain unchanged.
- The manifest explicitly excludes all three negative fixtures and all supporting files from retrieval.
- Sixteen local preparation checks passed; these check files and extraction, not model quality.
- No embedding, retrieval, model evaluation, scoring, app upload, commit, tag, or push was performed.

## Boundaries and findings

- Searchable knowledge consists of 10 public documents, 7 synthetic documents, and Orion only.
- There are 3 negative fixtures and 15 hash-pinned supporting files; do not ingest folders recursively.
- ASVS 4.0.3 is CC BY-SA 3.0 at its pinned revision; ASVS 5.0.0 is CC BY-SA 4.0.
- Newly authored fixtures and Orion have no declared redistribution license. Null records that fact; it is not a license grant.
- Some document word counts include source markup; PDF counts use app-extracted text.
- The frozen corpus and the eventual human-reviewed question set are separate versioned artifacts.

## Owner confirmation before freezing

1. Open the manifest and review the 18-source knowledge boundary and the exclusions.
2. Open `A:\golds\evals\fixtures\negative\unsupported-format.docx` in a local Word-compatible viewer.
   Confirm it opens without a repair prompt and displays the fictional-label paragraph.
3. Optionally open the scanned PDF and confirm that visible page text is not selectable as text.
4. Confirm you understand that changing registered fixtures or the manifest after the freeze requires a new corpus version.

Reply `Checkpoint 3 confirmed; DOCX opens correctly; I understand the version rule`,
or describe any issue. Only after that confirmation will the exact commit/tag commands be provided.

The planned tag is `corpus-v1-frozen`. Do not create it before this checkpoint is confirmed.
