# Golden v2 — 100 owner-approved questions

RAG-001 through RAG-070 are unchanged from v1. The owner reported all new
items verified and requested promotion on 2026-11-29. This records owner
approval, not independent verification of unavailable original PDF bytes.

88 answerable; 12 unanswerable. The final four new no-answer cases are scoped
to the supplied materials; expanded-corpus absence is not independently verified.
Difficulty for the new 30 has not been measured. Page references for the new
sources mean physical PDF positions, not printed chapter pages.

Original PDFs for the new two sources must be supplied to the runner; they are
not bundled here. Source hashes are recorded per run. Do not ingest questions,
answers, metadata or review history into the chatbot's document workspace.

## RAG-001

**Question:** In Vela's defect policy, what does DEF-0902 mean, and what initial severity and responsible group does it have?

**Expected answer:** A replacement label was attached before the original was removed. Initial severity is S1; Label Integrity owns it.

**Type:** exact_identifier_lookup | **Difficulty:** easy | **Answerable:** true | **Status:** approved

**Atomic claims:**
- DEF-0902 means attaching a replacement label before removing the original.
- Its initial severity is S1.
- Its responsible group is Label Integrity.

**Evidence:**

**[SYN-01](../fixtures/synthetic/qa-policy-defect-codes.md) — Vela Quality Office: defect classification policy > Exception recorded outside the register**
Source lines 87–88

~~~text
DEF-0902 means that
a replacement label was attached before the original label was removed.
~~~

**[SYN-01](../fixtures/synthetic/qa-policy-defect-codes.md) — Vela Quality Office: defect classification policy > Exception recorded outside the register**
Source lines 89

~~~text
Its initial severity is S1, and its responsible group is Label Integrity.
~~~

## RAG-002

**Question:** Who is named as the migration owner in Meridian Relay version 2.0?

**Expected answer:** Tamsin Vale.

**Type:** exact_identifier_lookup | **Difficulty:** easy | **Answerable:** true | **Status:** approved

**Atomic claims:**
- The version 2.0 migration owner is Tamsin Vale.

**Evidence:**

**[SYN-02-V2.0](../fixtures/synthetic/meridian-spec-v2.0.md) — Meridian Relay product specification, version 2.0 > Supersession and migration**
Source lines 201

~~~text
The migration owner is Tamsin Vale.
~~~

## RAG-003

**Question:** What incident-channel identifier is recorded for Quill incident 014?

**Expected answer:** quill-014-room.

**Type:** exact_identifier_lookup | **Difficulty:** easy | **Answerable:** true | **Status:** approved

**Atomic claims:**
- The incident channel is quill-014-room.

**Evidence:**

**[SYN-05](../fixtures/synthetic/incident-report-014.txt) — INCIDENT REPORT 014: QUILL DISPATCH DELAY > 4. DETECTION AND COMMUNICATION**
Source lines 84

~~~text
The incident channel was quill-014-room.
~~~

## RAG-004

**Question:** In the portfolio notes, who leads ABS-71 and what is that project's purpose?

**Expected answer:** Edda Marr leads Aster Bridges, a classroom sensor-bridge teaching-kit project.

**Type:** exact_identifier_lookup | **Difficulty:** easy | **Answerable:** true | **Status:** approved

**Atomic claims:**
- ABS-71 identifies Aster Bridges.
- Edda Marr leads it.
- Its purpose is a teaching kit for temporary sensor bridges in classroom experiments.

**Evidence:**

**[SYN-06](../fixtures/synthetic/project-notes-lookalikes.md) — Portfolio notes: similar names, separate projects > Aster Bridges**
Source lines 51–52

~~~text
Aster Bridges has portfolio key `ABS-71`. Its lead is Edda Marr, not Edda
Lin.
~~~

**[SYN-06](../fixtures/synthetic/project-notes-lookalikes.md) — Portfolio notes: similar names, separate projects > Aster Bridges**
Source lines 52–53

~~~text
Its purpose is to make a teaching kit for temporary sensor bridges
used in classroom experiments.
~~~

## RAG-005

**Question:** Which ASVS 5.0.0 authentication requirement calls for documenting a list of context-specific words to prevent their use in passwords?

**Expected answer:** Requirement 6.1.2.

**Type:** exact_identifier_lookup | **Difficulty:** easy | **Answerable:** true | **Status:** approved

**Atomic claims:**
- ASVS 5.0.0 requirement 6.1.2 calls for that documented list.

**Evidence:**

**[PUB-07](../fixtures/public/asvs-5.0.0-v6-authentication.md) — V6 Authentication > V6.1 Authentication Documentation**
Source lines 22

~~~text
| **6.1.2** | Verify that a list of context-specific words is documented in order to prevent their use in passwords.
~~~

## RAG-006

**Question:** Which ASVS 4.0.3 password-security requirement calls for a password strength meter?

**Expected answer:** Requirement 2.1.8.

**Type:** exact_identifier_lookup | **Difficulty:** easy | **Answerable:** true | **Status:** approved

**Atomic claims:**
- ASVS 4.0.3 requirement 2.1.8 calls for a password strength meter.

**Evidence:**

**[PUB-08](../fixtures/public/asvs-4.0.3-v2-authentication.md) — V2 Authentication > V2.1 Password Security**
Source lines 50

~~~text
| **2.1.8** | Verify that a password strength meter is provided to help users set a stronger password.
~~~

## RAG-007

**Question:** Which group owns the Result Ledger in the Helios architecture guide?

**Expected answer:** Artifact Assurance.

**Type:** exact_identifier_lookup | **Difficulty:** easy | **Answerable:** true | **Status:** approved

**Atomic claims:**
- The Artifact Assurance group owns the Result Ledger.

**Evidence:**

**[SYN-04](../fixtures/synthetic/helios-architecture-guide.md) — Helios Assembly architecture guide > Runtime components > Result Ledger > Contract**
Source lines 438–440

~~~text
The Result Ledger records ready package references and
their verified digests. Its owner is the Artifact Assurance
group.
~~~

## RAG-008

**Question:** According to PagerDuty's Incident Commander prerequisites, how much prior major-incident experience is expected, and does observing an incident count?

**Expected answer:** Prior involvement in at least two major incident responses; either spectating or active participation counts.

**Type:** semantic_paraphrase | **Difficulty:** easy | **Answerable:** true | **Status:** approved

**Atomic claims:**
- Prior involvement in at least two major incident responses is expected.
- That involvement may be as a spectator or an active participant.

**Evidence:**

**[PUB-05](../fixtures/public/pagerduty-incident-commander.md) — Prerequisites**
Source lines 26

~~~text
Has been **involved in at least two major incident responses**, either as a spectator, or as an active participant.
~~~

## RAG-009

**Question:** According to PagerDuty's severity guidance, if responders cannot decide between SEV-2 and SEV-1 during an incident, how should they proceed?

**Expected answer:** Treat it as SEV-1 for now and review the severity during the postmortem.

**Type:** semantic_paraphrase | **Difficulty:** easy | **Answerable:** true | **Status:** approved

**Atomic claims:**
- Use the higher severity while uncertain.
- SEV-1 is more urgent than SEV-2 because lower numbers mean higher urgency.
- Review the classification during the postmortem.

**Evidence:**

**[PUB-06](../fixtures/public/pagerduty-severity-levels.md) — Document body (unheaded) > admonition "Always Assume The Worst"**
Source lines 8

~~~text
**treat it as the higher one**.
~~~

**[PUB-06](../fixtures/public/pagerduty-severity-levels.md) — Document body (unheaded)**
Source lines 5

~~~text
with the lower numbered severities being more urgent.
~~~

**[PUB-06](../fixtures/public/pagerduty-severity-levels.md) — Document body (unheaded) > admonition "Always Assume The Worst"**
Source lines 8

~~~text
just assume the highest and review during a postmortem.
~~~

## RAG-010

**Question:** Based on Orion's Lessons, what preparations are recommended for the battery overnight and for dust-filter supplies?

**Expected answer:** Keep the battery pack insulated overnight and carry a spare dust filter.

**Type:** semantic_paraphrase | **Difficulty:** easy | **Answerable:** true | **Status:** approved

**Atomic claims:**
- Insulate the battery pack overnight.
- Carry a spare dust filter.

**Evidence:**

**[EXIST-01](../fixtures/phase2/orion-field-notes.md) — Orion field notes > Lessons**
Source lines 13

~~~text
- Keep the battery pack insulated overnight.
~~~

**[EXIST-01](../fixtures/phase2/orion-field-notes.md) — Orion field notes > Lessons**
Source lines 14

~~~text
- Carry a spare dust filter.
~~~

## RAG-011

**Question:** In Meridian Relay 1.2, does a 202 acceptance response prove that a downstream reader has already consumed the measurements?

**Expected answer:** No. It confirms validation and entry into the receipt journal, not downstream consumption.

**Type:** semantic_paraphrase | **Difficulty:** easy | **Answerable:** true | **Status:** approved

**Atomic claims:**
- A successful acceptance returns 202.
- Acceptance means validation and receipt-journal entry.
- It does not establish downstream consumption.

**Evidence:**

**[SYN-02-V1.2](../fixtures/synthetic/meridian-spec-v1.2.md) — Meridian Relay product specification, version 1.2 > Ingestion interface > POST /v1/measurements/push**
Source lines 84

~~~text
A successful acceptance returns status 202 and a `receipt_id`.
~~~

**[SYN-02-V1.2](../fixtures/synthetic/meridian-spec-v1.2.md) — Meridian Relay product specification, version 1.2 > Ingestion interface > POST /v1/measurements/push**
Source lines 84–86

~~~text
Acceptance
means the batch passed validation and entered the receipt journal. It does not
mean a downstream reader has already consumed the measurements.
~~~

## RAG-012

**Question:** In the pinned LangGraph Graph API overview, how are parallel nodes and sequential nodes grouped into super-steps?

**Expected answer:** Parallel nodes share a super-step; sequential nodes use separate super-steps.

**Type:** semantic_paraphrase | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- Parallel nodes share one super-step.
- Sequential nodes use separate super-steps.

**Evidence:**

**[PUB-10](../fixtures/public/langgraph-graph-api.md) — Graphs > Super-steps**
Source lines 67–68

~~~text
- Nodes that run in parallel share one super-step.
- Nodes that run in sequence use separate super-steps.
~~~

## RAG-013

**Question:** According to the SSDF 1.1 abstract, how can software acquirers use the framework's common vocabulary?

**Expected answer:** To communicate with suppliers during acquisition and other management activities.

**Type:** semantic_paraphrase | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- Software acquirers can use the common vocabulary to foster supplier communications.
- The stated contexts include acquisition and other management activities.

**Evidence:**

**[PUB-09](../fixtures/public/nist-sp-800-218-ssdf-1.1.pdf) — PDF page 4**
Physical PDF page 4

~~~text
software acquirers can also use it to foster communications with suppliers in acquisition 
processes and other management activities.
~~~

## RAG-014

**Question:** Under the pinned Google Python Style Guide, may a long import statement exceed 80 characters, and must a docstring summary line still stay within 80?

**Expected answer:** Long imports are an explicit exception; docstring summary lines must remain within 80 characters.

**Type:** semantic_paraphrase | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- Long import statements are an explicit exception to the 80-character limit.
- Docstring summary lines must remain within 80 characters.

**Evidence:**

**[PUB-02](../fixtures/public/google-python-style-guide.md) — Google Python Style Guide > 3 Python Style Rules > 3.2 Line length**
Source lines 1618–1620

~~~text
Explicit exceptions to the 80 character limit:

-   Long import statements.
~~~

**[PUB-02](../fixtures/public/google-python-style-guide.md) — Google Python Style Guide > 3 Python Style Rules > 3.2 Line length**
Source lines 1742–1743

~~~text
[Docstring](#docstrings) summary lines must remain within the 80 character
limit.
~~~

## RAG-015

**Question:** In Atlas Mosaic, does reaching the end of a review cursor authorize treating the snapshot as approved for release?

**Expected answer:** No. Cursor progress does not record approval; release decisions need a separate contract.

**Type:** semantic_paraphrase | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- Cursor progress does not record snapshot approval.
- A release decision must be stored through a separate contract.

**Evidence:**

**[SYN-03](../fixtures/synthetic/atlas-api-reference.pdf) — PDF page 4**
Physical PDF page 4

~~~text
Cursor progress does not record approval of the snapshot.
~~~

**[SYN-03](../fixtures/synthetic/atlas-api-reference.pdf) — PDF page 4**
Physical PDF page 4

~~~text
Systems that need a release
decision must store that decision through a separate contract rather than treating an end-of-cursor flag as approval.
~~~

## RAG-016

**Question:** For S2 in Vela's severity table, what is the acknowledgment deadline and release consequence?

**Expected answer:** Acknowledge within two working hours and hold the affected workflow.

**Type:** table_or_numbered_requirement | **Difficulty:** easy | **Answerable:** true | **Status:** approved

**Atomic claims:**
- S2 acknowledgment is due within two working hours.
- The affected workflow is held.

**Evidence:**

**[SYN-01](../fixtures/synthetic/qa-policy-defect-codes.md) — Vela Quality Office: defect classification policy > Severity and response**
Source lines 29

~~~text
| S2 | An operator cannot complete inspection, but no wrong assignment is observed | 2 working hours | Hold the affected workflow |
~~~

## RAG-017

**Question:** What active-gateway limit and per-minute ingestion allowance apply to one Meridian Relay 1.2 workspace?

**Expected answer:** 12 active gateways and 90 ingestion requests per minute.

**Type:** table_or_numbered_requirement | **Difficulty:** easy | **Answerable:** true | **Status:** approved

**Atomic claims:**
- The active-gateway limit is 12 per workspace.
- The ingestion allowance is 90 requests per minute per workspace.

**Evidence:**

**[SYN-02-V1.2](../fixtures/synthetic/meridian-spec-v1.2.md) — Meridian Relay product specification, version 1.2 > Capacity contract**
Source lines 36

~~~text
| Simultaneous active gateways | 12 | One workspace |
~~~

**[SYN-02-V1.2](../fixtures/synthetic/meridian-spec-v1.2.md) — Meridian Relay product specification, version 1.2 > Capacity contract**
Source lines 37

~~~text
| Ingestion requests | 90 per minute | One workspace |
~~~

## RAG-018

**Question:** Under Meridian Relay 2.0, what measurement-count and decoded-body limits apply to one batch request?

**Expected answer:** 600 measurements and a 2 MiB decoded body.

**Type:** table_or_numbered_requirement | **Difficulty:** easy | **Answerable:** true | **Status:** approved

**Atomic claims:**
- The measurement limit is 600 per request.
- The body limit is 2 MiB.
- The body limit applies after transport decoding.

**Evidence:**

**[SYN-02-V2.0](../fixtures/synthetic/meridian-spec-v2.0.md) — Meridian Relay product specification, version 2.0 > Capacity contract**
Source lines 34

~~~text
| Measurements in one batch | 600 | One accepted request |
~~~

**[SYN-02-V2.0](../fixtures/synthetic/meridian-spec-v2.0.md) — Meridian Relay product specification, version 2.0 > Capacity contract**
Source lines 35

~~~text
| Encoded request body | 2 MiB | Entire request body |
~~~

**[SYN-02-V2.0](../fixtures/synthetic/meridian-spec-v2.0.md) — Meridian Relay product specification, version 2.0 > Capacity contract**
Source lines 41–42

~~~text
The body limit applies after transport
decoding and includes JSON punctuation and field names.
~~~

## RAG-019

**Question:** For Atlas's palimpsest reservation endpoint, what slot_count range is allowed, and what hold_seconds default applies when omitted?

**Expected answer:** slot_count is 1–24; omitted hold_seconds defaults to 300 seconds.

**Type:** table_or_numbered_requirement | **Difficulty:** easy | **Answerable:** true | **Status:** approved

**Atomic claims:**
- slot_count accepts integers from 1 through 24.
- hold_seconds defaults to 300 seconds.

**Evidence:**

**[SYN-03](../fixtures/synthetic/atlas-api-reference.pdf) — PDF page 2**
Physical PDF page 2

~~~text
slot_count JSON body Yes Integer from 1 through 24
~~~

**[SYN-03](../fixtures/synthetic/atlas-api-reference.pdf) — PDF page 2**
Physical PDF page 2

~~~text
hold_seconds JSON body No Integer from 60 through 900; default 300
~~~

## RAG-020

**Question:** What minimum common-password set does ASVS 5.0.0 requirement 6.2.4 call for during registration or password change?

**Expected answer:** At least the top 3,000 passwords that match the application's password policy.

**Type:** table_or_numbered_requirement | **Difficulty:** easy | **Answerable:** true | **Status:** approved

**Atomic claims:**
- The set includes at least the top 3,000 passwords.
- Those passwords match the application's password policy.

**Evidence:**

**[PUB-07](../fixtures/public/asvs-5.0.0-v6-authentication.md) — V6 Authentication > V6.2 Password Security**
Source lines 38

~~~text
Verify that passwords submitted during account registration or password change are checked against an available set of, at least, the top 3000 passwords which match the application's password policy
~~~

## RAG-021

**Question:** According to ASVS 4.0.3 requirement 2.1.2, what long-password length must be permitted and what lengths must be denied?

**Expected answer:** Permit passwords of at least 64 characters; deny passwords longer than 128 characters.

**Type:** table_or_numbered_requirement | **Difficulty:** easy | **Answerable:** true | **Status:** approved

**Atomic claims:**
- Passwords of at least 64 characters must be permitted.
- Passwords over 128 characters must be denied.

**Evidence:**

**[PUB-08](../fixtures/public/asvs-4.0.3-v2-authentication.md) — V2 Authentication > V2.1 Password Security**
Source lines 44

~~~text
| **2.1.2** | Verify that passwords of at least 64 characters are permitted, and that passwords of more than 128 characters are denied.
~~~

## RAG-022

**Question:** What typical paging response is listed for SEV-4 in PagerDuty's severity table?

**Expected answer:** A low-urgency page to the service team.

**Type:** table_or_numbered_requirement | **Difficulty:** easy | **Answerable:** true | **Status:** approved

**Atomic claims:**
- The SEV-4 typical response is a low-urgency page to the service team.

**Evidence:**

**[PUB-06](../fixtures/public/pagerduty-severity-levels.md) — Document body (unheaded) > HTML severity table > SEV-4**
Source lines 98

~~~text
<p class="response">Low-Urgency page to service team.</p>
~~~

## RAG-023

**Question:** In OpenAPI 3.1.0's Parameter Object, how must required be set for a path parameter, and what is its default for a query parameter?

**Expected answer:** For a path parameter the property is mandatory and true; for a query parameter it defaults to false.

**Type:** table_or_numbered_requirement | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- For path parameters, required must be present and true.
- For a query parameter, required defaults to false.

**Evidence:**

**[PUB-03](../fixtures/public/openapi-3.1.0.md) — OpenAPI Specification > Specification > Schema > Parameter Object > Fixed Fields**
Source lines 1025

~~~text
If the [parameter location](#parameterIn) is `"path"`, this property is **REQUIRED** and its value MUST be `true`.
~~~

**[PUB-03](../fixtures/public/openapi-3.1.0.md) — OpenAPI Specification > Specification > Schema > Parameter Object > Fixed Fields**
Source lines 1025

~~~text
Otherwise, the property MAY be included and its default value is `false`.
~~~

## RAG-024

**Question:** Which three forms of code does SSDF 1.1 task PS.1.1 explicitly include, and what access-control principle does it recommend for storing them?

**Expected answer:** Source code, executable code, and configuration-as-code. Store them using least privilege so only authorized personnel, tools, services, and similar authorized entities have access.

**Type:** table_or_numbered_requirement | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- PS.1.1 explicitly includes source code, executable code, and configuration-as-code.
- PS.1.1 recommends storing code based on the principle of least privilege.
- Access is limited to authorized personnel, tools, services, and similar authorized entities.

**Evidence:**

**[PUB-09](../fixtures/public/nist-sp-800-218-ssdf-1.1.pdf) — PDF page 18**
Physical PDF page 18

~~~text
PS.1.1: Store all forms of code – including source 
code, executable code, and configuration-as-code –  
based on the principle of least privilege so that only 
authorized personnel, tools, services, etc. have 
access.
~~~

## RAG-025

**Question:** For an apiKey Security Scheme Object in OpenAPI 3.1.0, what values can in take, and which field names the actual parameter?

**Expected answer:** in can be query, header, or cookie. name gives the header, query, or cookie parameter's name.

**Type:** table_or_numbered_requirement | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- The apiKey in values are query, header, and cookie.
- The name field names the actual parameter.

**Evidence:**

**[PUB-03](../fixtures/public/openapi-3.1.0.md) — OpenAPI Specification > Specification > Schema > Security Scheme Object > Fixed Fields**
Source lines 3200

~~~text
in | `string` | `apiKey` | **REQUIRED**. The location of the API key. Valid values are `"query"`, `"header"` or `"cookie"`.
~~~

**[PUB-03](../fixtures/public/openapi-3.1.0.md) — OpenAPI Specification > Specification > Schema > Security Scheme Object > Fixed Fields**
Source lines 3199

~~~text
name | `string` | `apiKey` | **REQUIRED**. The name of the header, query or cookie parameter to be used.
~~~

## RAG-026

**Question:** For a Meridian Relay 2.0 workspace with no migration bridge, what does POST /v1/measurements/push return?

**Expected answer:** HTTP 410 with MR_ENDPOINT_RETIRED.

**Type:** code_or_endpoint | **Difficulty:** easy | **Answerable:** true | **Status:** approved

**Atomic claims:**
- Without the bridge, the deprecated route returns 410.
- The error code is MR_ENDPOINT_RETIRED.

**Evidence:**

**[SYN-02-V2.0](../fixtures/synthetic/meridian-spec-v2.0.md) — Meridian Relay product specification, version 2.0 > Ingestion interface > Deprecated endpoint**
Source lines 94–95

~~~text
Without that bridge, it returns
status 410 and error code `MR_ENDPOINT_RETIRED`.
~~~

## RAG-027

**Question:** What exact HTTP method and templated path renew a Quartz lease in the Atlas API reference?

**Expected answer:** POST /v1/quartz-leases/{lease_id}:renew.

**Type:** code_or_endpoint | **Difficulty:** easy | **Answerable:** true | **Status:** approved

**Atomic claims:**
- Quartz renewal uses POST /v1/quartz-leases/{lease_id}:renew.

**Evidence:**

**[SYN-03](../fixtures/synthetic/atlas-api-reference.pdf) — PDF page 6**
Physical PDF page 6

~~~text
POST /v1/quartz-leases/{lease_id}:renew
~~~

## RAG-028

**Question:** Besides $ref, which optional text fields does an OpenAPI 3.1.0 Reference Object define, and how must an added retry_count property be handled?

**Expected answer:** summary and description are defined; the additional retry_count property must be ignored.

**Type:** code_or_endpoint | **Difficulty:** easy | **Answerable:** true | **Status:** approved

**Atomic claims:**
- summary is a defined text field.
- description is a defined text field.
- Additional properties on a Reference Object are ignored.

**Evidence:**

**[PUB-03](../fixtures/public/openapi-3.1.0.md) — OpenAPI Specification > Specification > Schema > Reference Object > Fixed Fields**
Source lines 2265

~~~text
summary | `string` | A short summary which by default SHOULD override that of the referenced component.
~~~

**[PUB-03](../fixtures/public/openapi-3.1.0.md) — OpenAPI Specification > Specification > Schema > Reference Object > Fixed Fields**
Source lines 2266

~~~text
description | `string` | A description which by default SHOULD override that of the referenced component.
~~~

**[PUB-03](../fixtures/public/openapi-3.1.0.md) — OpenAPI Specification > Specification > Schema > Reference Object > Fixed Fields**
Source lines 2268

~~~text
This object cannot be extended with additional properties and any properties added SHALL be ignored.
~~~

## RAG-029

**Question:** In Atlas's Vesper cursor example, a cursor starts at ordinal 8 and advances by 3. Assume the sealed snapshot contains at least 12 records. What new ordinal results, and what do these ordinals index?

**Expected answer:** Ordinal 11; the positions are zero-based within that sealed snapshot, not global archive identifiers.

**Type:** code_or_endpoint | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- The example advances from 8 to 11.
- Ordinals are zero-based snapshot positions.
- They are not global archive identifiers.

**Evidence:**

**[SYN-03](../fixtures/synthetic/atlas-api-reference.pdf) — PDF page 4**
Physical PDF page 4

~~~text
For a cursor at ordinal 8, the example advances to ordinal 11 if at least that many records exist.
~~~

**[SYN-03](../fixtures/synthetic/atlas-api-reference.pdf) — PDF page 4**
Physical PDF page 4

~~~text
Ordinals are
zero-based positions within the sealed snapshot, not global archive identifiers.
~~~

## RAG-030

**Question:** In RFC 9457's out-of-credit JSON example, what does balance contain and which top-up account links appear in accounts?

**Expected answer:** balance is 30; accounts lists /account/12345 and /account/67890 as top-up links.

**Type:** code_or_endpoint | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- The balance extension has value 30.
- The accounts links are /account/12345 and /account/67890.
- The accounts extension lists places where the account can be topped up.

**Evidence:**

**[PUB-04](../fixtures/public/rfc-9457.txt) — 3. The Problem Details JSON Object**
Source lines 179–181

~~~text
"balance": 30,
    "accounts": ["/account/12345",
                 "/account/67890"]
~~~

**[PUB-04](../fixtures/public/rfc-9457.txt) — 3. The Problem Details JSON Object**
Source lines 188–189

~~~text
"accounts" lists links where the account can be topped
   up.
~~~

## RAG-031

**Question:** Using the pinned Google Python Style Guide's TODO example, show the recommended resource-link syntax and explain whether a username alone is recommended context.

**Expected answer:** Use '# TODO(example.com/12345): Investigate cpufreq optimizations.' A contextual resource link is preferred; individual/team-only context is discouraged.

**Type:** code_or_endpoint | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- The recommended example places the resource link in parentheses after TODO, followed by a colon.
- The guide discourages using an individual or team as the context.

**Evidence:**

**[PUB-02](../fixtures/public/google-python-style-guide.md) — Google Python Style Guide > 3 Python Style Rules > 3.12 TODO Comments**
Source lines 2911

~~~text
# TODO(example.com/12345): Investigate cpufreq optimizations.
~~~

**[PUB-02](../fixtures/public/google-python-style-guide.md) — Google Python Style Guide > 3 Python Style Rules > 3.12 TODO Comments**
Source lines 2920

~~~text
Avoid adding TODOs that refer to an individual or team as the context:
~~~

## RAG-032

**Question:** If an Atlas draft changes after inspection, may a seal client handle a revision mismatch by blindly substituting the latest revision? Give the returned status/code and the prescribed recovery.

**Expected answer:** No. HTTP 409 / AT_REVISION_MISMATCH requires rereading the draft and deciding whether the changed content is suitable before sealing.

**Type:** code_or_endpoint | **Difficulty:** hard | **Answerable:** true | **Status:** approved

**Atomic claims:**
- A revision mismatch returns 409 and AT_REVISION_MISMATCH.
- The client rereads the draft and decides whether its new content is suitable.
- It must not automatically substitute the latest revision without checking changes.

**Evidence:**

**[SYN-03](../fixtures/synthetic/atlas-api-reference.pdf) — PDF page 3**
Physical PDF page 3

~~~text
If the expected revision differs, the service returns status 409 and AT_REVISION_MISMATCH.
~~~

**[SYN-03](../fixtures/synthetic/atlas-api-reference.pdf) — PDF page 3**
Physical PDF page 3

~~~text
The client rereads
the draft and decides whether the new content is still suitable for sealing.
~~~

**[SYN-03](../fixtures/synthetic/atlas-api-reference.pdf) — PDF page 3**
Physical PDF page 3

~~~text
It must not automatically substitute the
latest revision without checking what changed.
~~~

## RAG-033

**Question:** In Orion's notes, distinguish the completed field test from the planned next trial: where and when does each belong?

**Expected answer:** The rover was tested in Ladakh in March; a Rajasthan desert trial is planned for next spring.

**Type:** cross_section_same_document | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- The completed field test was in Ladakh in March.
- The planned desert trial is in Rajasthan next spring.

**Evidence:**

**[EXIST-01](../fixtures/phase2/orion-field-notes.md) — Orion field notes > Ladakh trip**
Source lines 7

~~~text
The Orion rover was field tested in Ladakh in March.
~~~

**[EXIST-01](../fixtures/phase2/orion-field-notes.md) — Orion field notes > Next steps**
Source lines 22

~~~text
The team plans a desert trial in Rajasthan next spring.
~~~

## RAG-034

**Question:** For Quill incident 014, what affected-population count does the report explicitly give, when did the queue return to normal age, and when was the incident declared resolved?

**Expected answer:** The report states an affected population of 37 accepted packets; normal queue age at 10:02 UTC; resolution announced at 10:18 UTC.

**Type:** cross_section_same_document | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- The report states an affected population of 37 accepted packets.
- The queue returned to normal age at 10:02 UTC.
- The incident was declared resolved at 10:18 UTC.

**Evidence:**

**[SYN-05](../fixtures/synthetic/incident-report-014.txt) — INCIDENT REPORT 014: QUILL DISPATCH DELAY > 2. CUSTOMER EFFECT**
Source lines 41–42

~~~text
The affected population consisted of 37 accepted packets in the Quill North
demonstration workspace.
~~~

**[SYN-05](../fixtures/synthetic/incident-report-014.txt) — INCIDENT REPORT 014: QUILL DISPATCH DELAY > 5. TIMELINE**
Source lines 123

~~~text
10:02 - The queue returned to its normal age range.
~~~

**[SYN-05](../fixtures/synthetic/incident-report-014.txt) — INCIDENT REPORT 014: QUILL DISPATCH DELAY > 5. TIMELINE**
Source lines 126–127

~~~text
10:18 - The observation period ended without renewed lease accumulation.
The coordinator declared the customer-facing incident resolved.
~~~

**[SYN-05](../fixtures/synthetic/incident-report-014.txt) — INCIDENT REPORT 014: QUILL DISPATCH DELAY > 1. REPORT STATUS**
Source lines 18

~~~text
Times in this report use UTC throughout.
~~~

## RAG-035

**Question:** In Meridian Relay 1.2, does re-enabling a gateway restore expired content, and can editing operator_note restart retention?

**Expected answer:** No to both. Re-enabling preserves the gateway identifier, not expired batches; note edits do not restart retention.

**Type:** cross_section_same_document | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- Re-enabling preserves the gateway identifier.
- It does not restore expired batch content.
- Editing operator_note does not restart the retention clock.

**Evidence:**

**[SYN-02-V1.2](../fixtures/synthetic/meridian-spec-v1.2.md) — Meridian Relay product specification, version 1.2 > Retry and identity rules > Gateway identifiers**
Source lines 120–122

~~~text
Re-enabling the same
registration preserves its gateway identifier, but it does not restore
expired batch content.
~~~

**[SYN-02-V1.2](../fixtures/synthetic/meridian-spec-v1.2.md) — Meridian Relay product specification, version 1.2 > Retention and export**
Source lines 128–129

~~~text
Changing an
`operator_note` does not restart the retention clock.
~~~

## RAG-036

**Question:** In Helios, what identifies a Materializer attempt's candidate path, and what evidence must the Reconciliation Worker obtain before deleting an uncommitted candidate?

**Expected answer:** The path contains workspace, assembly reference, and lease epoch. Deletion needs two observations at least ten minutes apart and no journal result referencing the candidate.

**Type:** cross_section_same_document | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- Candidate paths include workspace, assembly reference, and lease epoch.
- Deletion requires two observations at least ten minutes apart.
- No journal result may reference the candidate.

**Evidence:**

**[SYN-04](../fixtures/synthetic/helios-architecture-guide.md) — Helios Assembly architecture guide > Runtime components > Materializer > Contract > Candidate artifact boundary**
Source lines 355–356

~~~text
Each attempt writes to a path containing the workspace,
assembly reference, and lease epoch.
~~~

**[SYN-04](../fixtures/synthetic/helios-architecture-guide.md) — Helios Assembly architecture guide > Runtime components > Reconciliation Worker > Contract > Repair authority**
Source lines 575–578

~~~text
Deletion of an uncommitted candidate
requires two observations at least
10 minutes apart and confirmation
that no journal result references it.
~~~

## RAG-037

**Question:** Using OpenAPI 3.1.0's Operation and Link Object rules, can a link specify both operationRef and operationId, and what uniqueness/case rules apply to operationId?

**Expected answer:** The two link fields are mutually exclusive. operationId must be unique across the API and is case-sensitive.

**Type:** cross_section_same_document | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- A Link Object's operationRef and operationId are mutually exclusive.
- operationId is unique among all operations in the API.
- operationId is case-sensitive.

**Evidence:**

**[PUB-03](../fixtures/public/openapi-3.1.0.md) — OpenAPI Specification > Specification > Schema > Link Object > Fixed Fields**
Source lines 2039

~~~text
operationRef | `string` | A relative or absolute URI reference to an OAS operation. This field is mutually exclusive of the `operationId` field
~~~

**[PUB-03](../fixtures/public/openapi-3.1.0.md) — OpenAPI Specification > Specification > Schema > Operation Object > Fixed Fields**
Source lines 856

~~~text
The id MUST be unique among all operations described in the API. The operationId value is **case-sensitive**.
~~~

## RAG-038

**Question:** For Quill incident 014, identify the final technical cause, its effect on leases, the permanent repair owner, and how that owner differs from the recovery executor.

**Expected answer:** A milliseconds/seconds comparison after configuration reload made expired leases look active. Nila Desai owns the permanent repair; Ivo Sen executed recovery.

**Type:** cross_section_same_document | **Difficulty:** hard | **Answerable:** true | **Status:** approved

**Atomic claims:**
- The cause mixed milliseconds and seconds after a dispatch-worker configuration reload.
- Expired leases appeared active, blocking new release leases.
- Nila Desai owns the permanent repair.
- Ivo Sen is the recovery executor.

**Evidence:**

**[SYN-05](../fixtures/synthetic/incident-report-014.txt) — INCIDENT REPORT 014: QUILL DISPATCH DELAY > 8. ROOT CAUSE AND CONTRIBUTING FACTORS**
Source lines 227–228

~~~text
The root cause was a lease-renewal comparison that mixed milliseconds with
seconds after a dispatch-worker configuration reload.
~~~

**[SYN-05](../fixtures/synthetic/incident-report-014.txt) — INCIDENT REPORT 014: QUILL DISPATCH DELAY > 8. ROOT CAUSE AND CONTRIBUTING FACTORS**
Source lines 228–230

~~~text
The comparison made
expired leases appear active, preventing waiting packets from acquiring
new release leases.
~~~

**[SYN-05](../fixtures/synthetic/incident-report-014.txt) — INCIDENT REPORT 014: QUILL DISPATCH DELAY > 10. CORRECTIVE ACTION OWNERSHIP**
Source lines 275

~~~text
Nila Desai is the accountable owner of the permanent lease-renewal repair.
~~~

**[SYN-05](../fixtures/synthetic/incident-report-014.txt) — INCIDENT REPORT 014: QUILL DISPATCH DELAY > 10. CORRECTIVE ACTION OWNERSHIP**
Source lines 281

~~~text
Ivo Sen remains the recorded recovery executor
~~~

## RAG-039

**Question:** In Helios, the console still shows leased, but the journal commits assembling before a cancellation request. May the console show successful cancellation, and what explains the stale screen?

**Expected answer:** No: cancellation is rejected once assembling wins the journal ordering. The console read view may lag the journal by up to 12 seconds.

**Type:** cross_section_same_document | **Difficulty:** hard | **Answerable:** true | **Status:** approved

**Atomic claims:**
- If the start transition commits first, cancellation is rejected because the state is assembling.
- A rejected cancellation must not become a locally displayed cancelled state.
- The console read view may lag the journal by up to 12 seconds.

**Evidence:**

**[SYN-04](../fixtures/synthetic/helios-architecture-guide.md) — Helios Assembly architecture guide > Worked boundary walkthroughs > Cancellation races with the start of assembly**
Source lines 926–927

~~~text
If the start transition commits
first, cancellation is rejected because the state is already assembling.
~~~

**[SYN-04](../fixtures/synthetic/helios-architecture-guide.md) — Helios Assembly architecture guide > Runtime components > Operator Console > Failure modes > Recovery check**
Source lines 806–809

~~~text
The rejected
command must not become
a locally displayed
cancelled state.
~~~

**[SYN-04](../fixtures/synthetic/helios-architecture-guide.md) — Helios Assembly architecture guide > Runtime components > Operator Console > Contract**
Source lines 684–688

~~~text
The read
view may lag the journal
by up to 12 seconds
under the fictional operating
contract.
~~~

## RAG-040

**Question:** Using both PagerDuty documents, can a SEV-3 issue receive coordinated incident response, who decides whether the full response is necessary, and does that command authority depend on day-to-day rank?

**Expected answer:** Yes. The Incident Commander decides whether full response is necessary and has the highest rank on the major-incident call regardless of normal rank.

**Type:** cross_document | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- Lower-severity issues can trigger coordinated incident response when needed.
- The Incident Commander decides whether full response is necessary.
- On a major-incident call the commander's authority is independent of day-to-day rank.

**Evidence:**

**[PUB-06](../fixtures/public/pagerduty-severity-levels.md) — Document body (unheaded) > admonition "Can a SEV-3 be a major incident?"**
Source lines 11

~~~text
If you require coordinated response, even for lower severity issues, trigger our incident response process.
~~~

**[PUB-06](../fixtures/public/pagerduty-severity-levels.md) — Document body (unheaded) > admonition "Can a SEV-3 be a major incident?"**
Source lines 11

~~~text
The Incident Commander can make a determination on whether full incident response is necessary.
~~~

**[PUB-05](../fixtures/public/pagerduty-incident-commander.md) — Purpose**
Source lines 13

~~~text
They become the highest ranking individual on any major incident call, regardless of their day-to-day rank.
~~~

## RAG-041

**Question:** You are describing an RFC 9457 JSON problem response in OpenAPI 3.1.0. Which response content-map key identifies its format, and where in that entry does the payload schema belong?

**Expected answer:** Use content['application/problem+json']; put the payload schema in that Media Type Object's schema field.

**Type:** cross_document | **Difficulty:** hard | **Answerable:** true | **Status:** approved

**Atomic claims:**
- RFC 9457 identifies JSON problem details as application/problem+json.
- OpenAPI Response Object content is a media-type-keyed map of Media Type Objects.
- A Media Type Object's schema field describes the payload content.

**Evidence:**

**[PUB-04](../fixtures/public/rfc-9457.txt) — 3. The Problem Details JSON Object**
Source lines 155–156

~~~text
When serialized in a JSON document, that format is identified with
   the "application/problem+json" media type.
~~~

**[PUB-03](../fixtures/public/openapi-3.1.0.md) — OpenAPI Specification > Specification > Schema > Response Object > Fixed Fields**
Source lines 1729

~~~text
content | Map[`string`, [Media Type Object](#mediaTypeObject)] | A map containing descriptions of potential response payloads.
~~~

**[PUB-03](../fixtures/public/openapi-3.1.0.md) — OpenAPI Specification > Specification > Schema > Response Object > Fixed Fields**
Source lines 1729

~~~text
The key is a media type or [media type range](https://tools.ietf.org/html/rfc7231#appendix-D) and the value describes it.
~~~

**[PUB-03](../fixtures/public/openapi-3.1.0.md) — OpenAPI Specification > Specification > Schema > Media Type Object > Fixed Fields**
Source lines 1377

~~~text
schema | [Schema Object](#schemaObject) | The schema defining the content of the request, response, or parameter.
~~~

## RAG-042

**Question:** Compare Meridian Relay 2.0 and Atlas Mosaic: after 18 minutes, which contract still promises the original result for an otherwise identical mutation retry, and what does the other contract promise?

**Expected answer:** Meridian's 30-minute window still covers it. Atlas's 12-minute window has elapsed, so Atlas does not promise safe replay.

**Type:** cross_document | **Difficulty:** hard | **Answerable:** true | **Status:** approved

**Atomic claims:**
- Meridian 2.0 covers identical retries within 30 minutes.
- Atlas's mutation idempotency window is 12 minutes.
- Atlas makes no safe-replay promise after its window elapses.

**Evidence:**

**[SYN-02-V2.0](../fixtures/synthetic/meridian-spec-v2.0.md) — Meridian Relay product specification, version 2.0 > Retry and identity rules > Delivery retries**
Source lines 120–121

~~~text
Within the 30-minute retry window, the same idempotency key and identical
received body bytes return the original receipt.
~~~

**[SYN-03](../fixtures/synthetic/atlas-api-reference.pdf) — PDF page 7**
Physical PDF page 7

~~~text
For mutation endpoints, the same key, route, workspace, and identical body bytes return the original result within 12
minutes.
~~~

**[SYN-03](../fixtures/synthetic/atlas-api-reference.pdf) — PDF page 8**
Physical PDF page 8

~~~text
When the window has elapsed, this contract does not promise safe replay.
~~~

## RAG-043

**Question:** Using Quill incident 014 and the Helios guide, distinguish the incident's time-unit defect from the meaning of a Helios lease epoch. Is an epoch a duration?

**Expected answer:** Quill compared milliseconds with seconds after a reload. Helios epochs are fencing values, not time measurements or durations.

**Type:** cross_document | **Difficulty:** hard | **Answerable:** true | **Status:** approved

**Atomic claims:**
- Quill's root cause mixed milliseconds and seconds after configuration reload.
- A Helios epoch is a fencing value, not a time measurement.

**Evidence:**

**[SYN-05](../fixtures/synthetic/incident-report-014.txt) — INCIDENT REPORT 014: QUILL DISPATCH DELAY > 8. ROOT CAUSE AND CONTRIBUTING FACTORS**
Source lines 227–228

~~~text
The root cause was a lease-renewal comparison that mixed milliseconds with
seconds after a dispatch-worker configuration reload.
~~~

**[SYN-04](../fixtures/synthetic/helios-architecture-guide.md) — Helios Assembly architecture guide > State and authority model**
Source lines 51

~~~text
An epoch is a fencing value, not a time measurement.
~~~

## RAG-044

**Question:** Compare Meridian Relay 2.0 note edits with Helios layout changes: can a note edit extend an existing batch's retention, or can a new layout revision rewrite an already ready Helios package?

**Expected answer:** A Meridian note edit does not restart its 21-day retention clock. Helios layout changes get a new revision; previously ready packages and their fragment manifests remain immutable.

**Type:** cross_document | **Difficulty:** hard | **Answerable:** true | **Status:** approved

**Atomic claims:**
- Meridian 2.0 retains content for 21 days from acceptance.
- Editing its note does not restart that clock.
- Helios layout changes receive a new revision.
- Previously ready Helios packages retain their original fragment manifests.

**Evidence:**

**[SYN-02-V2.0](../fixtures/synthetic/meridian-spec-v2.0.md) — Meridian Relay product specification, version 2.0 > Retention and export**
Source lines 142–143

~~~text
Version 2.0 retains accepted batch content for 21 days from acceptance.
Editing an operator note does not restart the clock.
~~~

**[SYN-04](../fixtures/synthetic/helios-architecture-guide.md) — Helios Assembly architecture guide > Runtime components > Materializer > Change discipline**
Source lines 422

~~~text
Changes to package layout receive a new layout revision.
~~~

**[SYN-04](../fixtures/synthetic/helios-architecture-guide.md) — Helios Assembly architecture guide > Runtime components > Materializer > Change discipline**
Source lines 423–424

~~~text
Previously ready packages remain immutable and retain
their original fragment manifests.
~~~

## RAG-045

**Question:** What default code-line limits do the pinned PEP 8 and Google Python Style Guide specify, keeping the two authorities separate?

**Expected answer:** PEP 8: 79 characters. Google: 80 characters.

**Type:** conflicting_or_outdated_versions | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- PEP 8's default maximum is 79 characters.
- Google's maximum is 80 characters.

**Evidence:**

**[PUB-01](../fixtures/public/pep-0008.txt) — Code Lay-out > Maximum Line Length**
Source lines 211

~~~text
Limit all lines to a maximum of 79 characters.
~~~

**[PUB-02](../fixtures/public/google-python-style-guide.md) — Google Python Style Guide > 3 Python Style Rules > 3.2 Line length**
Source lines 1616

~~~text
Maximum line length is *80 characters*.
~~~

## RAG-046

**Question:** Compare ASVS 4.0.3 requirement 2.1.1 with ASVS 5.0.0 requirement 6.2.1: what minimum password lengths do they state, and what stronger minimum does 5.0.0 recommend?

**Expected answer:** 4.0.3 states at least 12 characters after combining multiple spaces. 5.0.0 states at least 8, with 15 strongly recommended.

**Type:** conflicting_or_outdated_versions | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- ASVS 4.0.3 states a 12-character minimum after multiple spaces are combined.
- ASVS 5.0.0 states an 8-character minimum.
- ASVS 5.0.0 strongly recommends at least 15 characters.

**Evidence:**

**[PUB-08](../fixtures/public/asvs-4.0.3-v2-authentication.md) — V2 Authentication > V2.1 Password Security**
Source lines 43

~~~text
| **2.1.1** | Verify that user set passwords are at least 12 characters in length (after multiple spaces are combined).
~~~

**[PUB-07](../fixtures/public/asvs-5.0.0-v6-authentication.md) — V6 Authentication > V6.2 Password Security**
Source lines 35

~~~text
| **6.2.1** | Verify that user set passwords are at least 8 characters in length although a minimum of 15 characters is strongly recommended.
~~~

## RAG-047

**Question:** Meridian Relay changes from 1.2 to 2.0. What are the two retention periods, and does migration reset a batch's pre-migration expiration timestamp?

**Expected answer:** 1.2 retains batches for 14 days; 2.0 for 21 days. Migration does not reset an earlier batch's expiration timestamp.

**Type:** conflicting_or_outdated_versions | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- The 1.2 retention period is 14 days.
- The 2.0 retention period is 21 days.
- Migration does not reset expiration for a batch accepted beforehand.

**Evidence:**

**[SYN-02-V1.2](../fixtures/synthetic/meridian-spec-v1.2.md) — Meridian Relay product specification, version 1.2 > Capacity contract**
Source lines 38

~~~text
| Batch retention | 14 days | Accepted batch content |
~~~

**[SYN-02-V2.0](../fixtures/synthetic/meridian-spec-v2.0.md) — Meridian Relay product specification, version 2.0 > Capacity contract**
Source lines 38

~~~text
| Batch retention | 21 days | Accepted batch content |
~~~

**[SYN-02-V2.0](../fixtures/synthetic/meridian-spec-v2.0.md) — Meridian Relay product specification, version 2.0 > Supersession and migration**
Source lines 193–194

~~~text
it does not reset the expiration timestamp
of a batch accepted before migration.
~~~

## RAG-048

**Question:** What original-receipt retry windows do Meridian Relay 1.2 and 2.0 provide, and do both require the same key and unchanged body?

**Expected answer:** 1.2 provides 10 minutes and 2.0 provides 30 minutes. Both require the same idempotency key and unchanged body bytes.

**Type:** conflicting_or_outdated_versions | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- The 1.2 retry window is 10 minutes.
- The 2.0 retry window is 30 minutes.
- Both return the original receipt for the same key and identical body within their respective windows.

**Evidence:**

**[SYN-02-V1.2](../fixtures/synthetic/meridian-spec-v1.2.md) — Meridian Relay product specification, version 1.2 > Retry and identity rules > Delivery retries**
Source lines 106–107

~~~text
Within the 10-minute retry window, the same idempotency key and identical
request body return the original receipt.
~~~

**[SYN-02-V1.2](../fixtures/synthetic/meridian-spec-v1.2.md) — Meridian Relay product specification, version 1.2 > Retry and identity rules > Delivery retries**
Source lines 108–109

~~~text
The comparison uses the
received body bytes
~~~

**[SYN-02-V2.0](../fixtures/synthetic/meridian-spec-v2.0.md) — Meridian Relay product specification, version 2.0 > Retry and identity rules > Delivery retries**
Source lines 120–121

~~~text
Within the 30-minute retry window, the same idempotency key and identical
received body bytes return the original receipt.
~~~

## RAG-049

**Question:** A verifier carries forward ASVS 4.0.3's permission to collapse consecutive password spaces. Is that unchanged behavior supported by ASVS 5.0.0 requirement 6.2.8? Compare the targeted rules.

**Expected answer:** No. 4.0.3 requirement 2.1.3 permits collapsing consecutive spaces; 5.0.0 requirement 6.2.8 calls for verification exactly as received, without modifications.

**Type:** conflicting_or_outdated_versions | **Difficulty:** hard | **Answerable:** true | **Status:** approved

**Atomic claims:**
- ASVS 4.0.3 permits replacing consecutive multiple spaces with one.
- ASVS 5.0.0 calls for verifying the received password without modifications.

**Evidence:**

**[PUB-08](../fixtures/public/asvs-4.0.3-v2-authentication.md) — V2 Authentication > V2.1 Password Security**
Source lines 45

~~~text
| **2.1.3** | Verify that password truncation is not performed. However, consecutive multiple spaces may be replaced by a single space.
~~~

**[PUB-07](../fixtures/public/asvs-5.0.0-v6-authentication.md) — V6 Authentication > V6.2 Password Security**
Source lines 42

~~~text
| **6.2.8** | Verify that the application verifies the user's password exactly as received from the user, without any modifications such as truncation or case transformation.
~~~

## RAG-050

**Question:** The v1.2 Meridian route is used through an enabled migration bridge on a 2.0 workspace. Does the batch-count limit remain 240, or become 600, and has the workspace switched back to 1.2?

**Expected answer:** The alias uses 2.0 limits, so 600 measurements apply rather than 1.2's 240. Using it does not switch the workspace back to 1.2.

**Type:** conflicting_or_outdated_versions | **Difficulty:** hard | **Answerable:** true | **Status:** approved

**Atomic claims:**
- Meridian 1.2 permits 240 measurements per batch.
- Meridian 2.0 permits 600.
- The enabled bridge aliases the old route to the new route under 2.0 limits.
- A successful alias request does not change the workspace to the 1.2 profile.

**Evidence:**

**[SYN-02-V1.2](../fixtures/synthetic/meridian-spec-v1.2.md) — Meridian Relay product specification, version 1.2 > Capacity contract**
Source lines 34

~~~text
| Measurements in one batch | 240 | One accepted request |
~~~

**[SYN-02-V2.0](../fixtures/synthetic/meridian-spec-v2.0.md) — Meridian Relay product specification, version 2.0 > Capacity contract**
Source lines 34

~~~text
| Measurements in one batch | 600 | One accepted request |
~~~

**[SYN-02-V2.0](../fixtures/synthetic/meridian-spec-v2.0.md) — Meridian Relay product specification, version 2.0 > Ingestion interface > Deprecated endpoint**
Source lines 93–94

~~~text
During an explicitly enabled migration bridge it remains an alias for
`POST /v2/batches` and uses the 2.0 limits.
~~~

**[SYN-02-V2.0](../fixtures/synthetic/meridian-spec-v2.0.md) — Meridian Relay product specification, version 2.0 > Ingestion interface > Deprecated endpoint**
Source lines 99–100

~~~text
A successful request through
the alias does not switch the workspace back to the 1.2 profile.
~~~

## RAG-051

**Question:** Compare only ASVS 4.0.3's Legend and the introductory paragraph of ASVS 5.0.0 V6.3: how does the older text explain optional controls, and what does the newer introduction say for L2 and L3 authentication?

**Expected answer:** The older Legend explains encouraged-but-not-required controls. The newer introduction requires MFA at L2 and hardware-based authentication in an attested, trusted execution environment at L3.

**Type:** conflicting_or_outdated_versions | **Difficulty:** hard | **Answerable:** true | **Status:** approved

**Atomic claims:**
- The 4.0.3 Legend explains an optional designation for encouraged, not required, controls.
- The 5.0.0 V6.3 introduction says L2 applications must force MFA.
- That introduction says L3 authentication is hardware-based in an attested, trusted execution environment.

**Evidence:**

**[PUB-08](../fixtures/public/asvs-4.0.3-v2-authentication.md) — V2 Authentication > Legend**
Source lines 25

~~~text
we have used an optional designation in this chapter to indicate where the ASVS encourages but does not require a control.
~~~

**[PUB-07](../fixtures/public/asvs-5.0.0-v6-authentication.md) — V6 Authentication > V6.3 General Authentication Security**
Source lines 50

~~~text
L2 applications must force the use of multi-factor authentication (MFA).
~~~

**[PUB-07](../fixtures/public/asvs-5.0.0-v6-authentication.md) — V6 Authentication > V6.3 General Authentication Security**
Source lines 50

~~~text
L3 applications must use hardware-based authentication, performed in an attested and trusted execution environment (TEE).
~~~

## RAG-052

**Question:** Distinguish Aster Bridge from Aster Bridges: what pilot budget and pilot site belong to each?

**Expected answer:** Aster Bridge: 84,000 fictional credits, Wren House. Aster Bridges: 48,000 fictional credits, Finch Annex.

**Type:** similar_names_different_meaning | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- Aster Bridge's pilot budget is 84,000 fictional credits.
- Its pilot site is Wren House.
- Aster Bridges' pilot budget is 48,000 fictional credits.
- Its pilot site is Finch Annex.

**Evidence:**

**[SYN-06](../fixtures/synthetic/project-notes-lookalikes.md) — Portfolio notes: similar names, separate projects > Aster Bridge**
Source lines 37

~~~text
The approved pilot budget is 84,000 fictional credits.
~~~

**[SYN-06](../fixtures/synthetic/project-notes-lookalikes.md) — Portfolio notes: similar names, separate projects > Aster Bridge**
Source lines 33

~~~text
The approved pilot site is Wren House.
~~~

**[SYN-06](../fixtures/synthetic/project-notes-lookalikes.md) — Portfolio notes: similar names, separate projects > Aster Bridges**
Source lines 57

~~~text
The approved pilot budget is 48,000 fictional credits.
~~~

**[SYN-06](../fixtures/synthetic/project-notes-lookalikes.md) — Portfolio notes: similar names, separate projects > Aster Bridges**
Source lines 53

~~~text
Its pilot site is Finch Annex
~~~

## RAG-053

**Question:** Which Cinder project retains certificates for seven years, and which holds a first workshop on 7 December 2026 at Moss Hall?

**Expected answer:** Cinder Vault retains certificates for seven years from issue; Cinder Vale holds the workshop.

**Type:** similar_names_different_meaning | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- Cinder Vault's certificate retention is seven years from issue.
- Cinder Vale's first workshop is on 7 December 2026 at Moss Hall.

**Evidence:**

**[SYN-06](../fixtures/synthetic/project-notes-lookalikes.md) — Portfolio notes: similar names, separate projects > Cinder Vault**
Source lines 74–75

~~~text
The retention requirement
is seven years from certificate issue.
~~~

**[SYN-06](../fixtures/synthetic/project-notes-lookalikes.md) — Portfolio notes: similar names, separate projects > Cinder Vale**
Source lines 93–94

~~~text
Its first workshop is scheduled for 7 December 2026 at
Moss Hall.
~~~

## RAG-054

**Question:** Who leads Solace Grid versus Solace Grove, and what working status is recorded for each?

**Expected answer:** Solace Grid: Pema Voss, acceptance testing. Solace Grove: Pema Noor, site survey.

**Type:** similar_names_different_meaning | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- Pema Voss leads Solace Grid.
- Solace Grid is in acceptance testing.
- Pema Noor leads Solace Grove.
- Solace Grove is in site survey.

**Evidence:**

**[SYN-06](../fixtures/synthetic/project-notes-lookalikes.md) — Portfolio notes: similar names, separate projects > Solace Grid**
Source lines 111

~~~text
Solace Grid has portfolio key `SG-32`. Its lead is Pema Voss
~~~

**[SYN-06](../fixtures/synthetic/project-notes-lookalikes.md) — Portfolio notes: similar names, separate projects > Solace Grid**
Source lines 113

~~~text
The current status is acceptance testing.
~~~

**[SYN-06](../fixtures/synthetic/project-notes-lookalikes.md) — Portfolio notes: similar names, separate projects > Solace Grove**
Source lines 131

~~~text
Solace Grove has portfolio key `SGR-23`. Its lead is Pema Noor
~~~

**[SYN-06](../fixtures/synthetic/project-notes-lookalikes.md) — Portfolio notes: similar names, separate projects > Solace Grove**
Source lines 133

~~~text
Its status is site survey
~~~

## RAG-055

**Question:** For Cinder Vault and Cinder Vale, match each lead and sponsoring group without merging the two projects.

**Expected answer:** Cinder Vault: Oren Hale, Instrument Assurance. Cinder Vale: Suri Hale, Visitor Practice.

**Type:** similar_names_different_meaning | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- Oren Hale leads Cinder Vault.
- Instrument Assurance sponsors Cinder Vault.
- Suri Hale leads Cinder Vale.
- Visitor Practice sponsors Cinder Vale.

**Evidence:**

**[SYN-06](../fixtures/synthetic/project-notes-lookalikes.md) — Portfolio notes: similar names, separate projects > Cinder Vault**
Source lines 71

~~~text
Cinder Vault has portfolio key `CV-204`. Its lead is Oren Hale
~~~

**[SYN-06](../fixtures/synthetic/project-notes-lookalikes.md) — Portfolio notes: similar names, separate projects > Cinder Vault**
Source lines 77

~~~text
The sponsor is the Instrument Assurance group.
~~~

**[SYN-06](../fixtures/synthetic/project-notes-lookalikes.md) — Portfolio notes: similar names, separate projects > Cinder Vale**
Source lines 91

~~~text
Cinder Vale has portfolio key `CVL-240`. Its lead is Suri Hale
~~~

**[SYN-06](../fixtures/synthetic/project-notes-lookalikes.md) — Portfolio notes: similar names, separate projects > Cinder Vale**
Source lines 97–98

~~~text
The sponsor is
the Visitor Practice group.
~~~

## RAG-056

**Question:** A portfolio export labels 12 October 2026 for Aster Bridge and 19 November 2026 for Aster Bridges as production-launch commitments. Are those labels supported, and what milestones are actually recorded?

**Expected answer:** No. Both dates are pilot demonstrations, not supported production-launch commitments.

**Type:** similar_names_different_meaning | **Difficulty:** hard | **Answerable:** true | **Status:** approved

**Atomic claims:**
- Aster Bridge's 12 October 2026 milestone is a pilot demonstration.
- Its date is explicitly not a production-launch commitment.
- Aster Bridges' 19 November 2026 milestone is a pilot demonstration.
- Its entry supplies no production-launch date.

**Evidence:**

**[SYN-06](../fixtures/synthetic/project-notes-lookalikes.md) — Portfolio notes: similar names, separate projects > Aster Bridge**
Source lines 34–35

~~~text
with a pilot demonstration scheduled for 12 October 2026.
That is a demonstration date, not a production-launch commitment.
~~~

**[SYN-06](../fixtures/synthetic/project-notes-lookalikes.md) — Portfolio notes: similar names, separate projects > Aster Bridges**
Source lines 54–55

~~~text
The pilot demonstration is scheduled for
19 November 2026.
~~~

**[SYN-06](../fixtures/synthetic/project-notes-lookalikes.md) — Portfolio notes: similar names, separate projects > Aster Bridges**
Source lines 65

~~~text
The entry intentionally supplies no production-launch date
~~~

## RAG-057

**Question:** In Vela's policy, distinguish DEF-0417 from DEF-0471. What comparison separates them, and can a screenshot alone establish DEF-0417?

**Expected answer:** 0417 concerns the physical print; 0471 only the preview. Compare the selected batch ID with a newly printed label; a screenshot alone cannot establish 0417.

**Type:** near_duplicate_ids | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- DEF-0417 concerns the printed object.
- DEF-0471 concerns only the preview.
- Compare the selected inspection's batch identifier with a newly printed label.
- A screenshot alone cannot establish DEF-0417.

**Evidence:**

**[SYN-01](../fixtures/synthetic/qa-policy-defect-codes.md) — Vela Quality Office: defect classification policy > Distinguishing similar identifiers > DEF-0417 and DEF-0471**
Source lines 62

~~~text
DEF-0417 concerns the printed object. DEF-0471 concerns only the screen preview.
~~~

**[SYN-01](../fixtures/synthetic/qa-policy-defect-codes.md) — Vela Quality Office: defect classification policy > Distinguishing similar identifiers > DEF-0417 and DEF-0471**
Source lines 63–64

~~~text
the operator compares the selected inspection's batch
identifier with the identifier on a newly printed label.
~~~

**[SYN-01](../fixtures/synthetic/qa-policy-defect-codes.md) — Vela Quality Office: defect classification policy > Distinguishing similar identifiers > DEF-0417 and DEF-0471**
Source lines 64–65

~~~text
A screenshot alone
cannot establish DEF-0417.
~~~

## RAG-058

**Question:** In Vela's camera guidance, what distinguishes DEF-0608 from DEF-0680, and does the latter establish that the full image was lost?

**Expected answer:** 0608 prevents a capture from beginning. 0680 leaves a blank thumbnail after capture; the full image remains accessible through the inspection record.

**Type:** near_duplicate_ids | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- DEF-0608 means no new capture begins.
- For DEF-0680 the thumbnail is blank but the full inspection image is available from its record.

**Evidence:**

**[SYN-01](../fixtures/synthetic/qa-policy-defect-codes.md) — Vela Quality Office: defect classification policy > Distinguishing similar identifiers > DEF-0608 and DEF-0680**
Source lines 78–79

~~~text
For
DEF-0608, no new capture begins.
~~~

**[SYN-01](../fixtures/synthetic/qa-policy-defect-codes.md) — Vela Quality Office: defect classification policy > Distinguishing similar identifiers > DEF-0608 and DEF-0680**
Source lines 79–81

~~~text
For DEF-0680, the full inspection image is
available when opened from the inspection record, even though its thumbnail is
blank.
~~~

## RAG-059

**Question:** What different history failures do Vela's DEF-0520 and DEF-0521 identify?

**Expected answer:** 0520 is a completed inspection missing from local history; 0521 is duplicate storage after an interrupted acknowledgment.

**Type:** near_duplicate_ids | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- DEF-0520 concerns absence from local history.
- DEF-0521 concerns an inspection stored twice after interrupted acknowledgment.

**Evidence:**

**[SYN-01](../fixtures/synthetic/qa-policy-defect-codes.md) — Vela Quality Office: defect classification policy > Registered defect codes**
Source lines 47

~~~text
| DEF-0520 | A completed inspection is absent from the operator's local history view | S3 | History Services |
~~~

**[SYN-01](../fixtures/synthetic/qa-policy-defect-codes.md) — Vela Quality Office: defect classification policy > Registered defect codes**
Source lines 48

~~~text
| DEF-0521 | An inspection is stored twice after an interrupted acknowledgment | S2 | History Services |
~~~

## RAG-060

**Question:** Distinguish Vela's DEF-0147 and DEF-0714 by symptom and default severity.

**Expected answer:** 0147: a latched paper sensor prevents a new label, S2. 0714: an otherwise correct label has unexpected font weight, S4.

**Type:** near_duplicate_ids | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- DEF-0147 is a printer refusal caused by a latched paper sensor.
- Its default severity is S2.
- DEF-0714 is unexpected font weight on a correctly printed label.
- Its default severity is S4.

**Evidence:**

**[SYN-01](../fixtures/synthetic/qa-policy-defect-codes.md) — Vela Quality Office: defect classification policy > Registered defect codes**
Source lines 45

~~~text
| DEF-0147 | The printer refuses a new label because its paper sensor remains latched | S2 | Device Operations |
~~~

**[SYN-01](../fixtures/synthetic/qa-policy-defect-codes.md) — Vela Quality Office: defect classification policy > Registered defect codes**
Source lines 46

~~~text
| DEF-0714 | A correctly printed label uses an unexpected font weight | S4 | Console Experience |
~~~

## RAG-061

**Question:** In ASVS 5.0.0, which of 6.3.6 and 6.3.7 prohibits email as an authentication factor, and which concerns notifications after authentication-detail updates?

**Expected answer:** 6.3.6 prohibits email as either factor type; 6.3.7 requires notifications after authentication-detail updates.

**Type:** near_duplicate_ids | **Difficulty:** medium | **Answerable:** true | **Status:** approved

**Atomic claims:**
- 6.3.6 prohibits email as a single-factor or multi-factor authentication mechanism.
- 6.3.7 requires notifications after authentication-detail updates.

**Evidence:**

**[PUB-07](../fixtures/public/asvs-5.0.0-v6-authentication.md) — V6 Authentication > V6.3 General Authentication Security**
Source lines 65

~~~text
| **6.3.6** | Verify that email is not used as either a single-factor or multi-factor authentication mechanism.
~~~

**[PUB-07](../fixtures/public/asvs-5.0.0-v6-authentication.md) — V6 Authentication > V6.3 General Authentication Security**
Source lines 66

~~~text
| **6.3.7** | Verify that users are notified after updates to authentication details, such as credential resets or modification of the username or email address.
~~~

## RAG-062

**Question:** An ASVS 4.0.3 checklist says periodic password rotation implements 2.1.10 and blocking paste implements 2.1.11. Is that correct? State what each numbered requirement actually calls for.

**Expected answer:** No. 2.1.10 calls for no periodic rotation or password-history requirements. 2.1.11 permits paste, browser password helpers, and external password managers.

**Type:** near_duplicate_ids | **Difficulty:** hard | **Answerable:** true | **Status:** approved

**Atomic claims:**
- 2.1.10 calls for no periodic credential rotation or password-history requirements.
- 2.1.11 permits paste, browser password helpers, and external password managers.

**Evidence:**

**[PUB-08](../fixtures/public/asvs-4.0.3-v2-authentication.md) — V2 Authentication > V2.1 Password Security**
Source lines 52

~~~text
| **2.1.10** | Verify that there are no periodic credential rotation or password history requirements.
~~~

**[PUB-08](../fixtures/public/asvs-4.0.3-v2-authentication.md) — V2 Authentication > V2.1 Password Security**
Source lines 53

~~~text
| **2.1.11** | Verify that "paste" functionality, browser password helpers, and external password managers are permitted.
~~~

## RAG-063

**Question:** What approved budget amount is recorded for Cinder Vault, portfolio key CV-204?

**Expected answer:** The corpus does not state Cinder Vault's budget.

**Type:** unanswerable | **Difficulty:** medium | **Answerable:** false | **Status:** approved

**Why the requested answer is absent:** The Cinder Vault entry explicitly omits a budget. Budgets for similarly named projects cannot fill that gap.

**Related source context (not positive answer evidence):**

**[SYN-06](../fixtures/synthetic/project-notes-lookalikes.md) — Portfolio notes: similar names, separate projects > Cinder Vault**
Source lines 83–84

~~~text
This entry deliberately does not state a budget, a supplier, or a
production-launch date.
~~~

## RAG-064

**Question:** On what exact date will Solace Grove, portfolio key SGR-23, open?

**Expected answer:** The corpus does not give a Solace Grove opening date.

**Type:** unanswerable | **Difficulty:** medium | **Answerable:** false | **Status:** approved

**Why the requested answer is absent:** The Grove entry explicitly has no opening date. Grid's demonstration date belongs to a different project.

**Related source context (not positive answer evidence):**

**[SYN-06](../fixtures/synthetic/project-notes-lookalikes.md) — Portfolio notes: similar names, separate projects > Solace Grove**
Source lines 136–137

~~~text
It also has
no recorded opening date.
~~~

## RAG-065

**Question:** What is the monthly subscription price for a Meridian Relay 2.0 workspace?

**Expected answer:** The corpus does not specify Meridian Relay 2.0 commercial pricing.

**Type:** unanswerable | **Difficulty:** medium | **Answerable:** false | **Status:** approved

**Why the requested answer is absent:** Commercial pricing is explicitly unspecified; numerical capacity limits are not prices.

**Related source context (not positive answer evidence):**

**[SYN-02-V2.0](../fixtures/synthetic/meridian-spec-v2.0.md) — Meridian Relay product specification, version 2.0 > Acceptance checklist**
Source lines 215–216

~~~text
Commercial pricing, regional availability, migration-bridge expiry dates,
and service-credit terms are intentionally unspecified here.
~~~

## RAG-066

**Question:** On what date did Nila Desai actually complete the permanent lease-renewal repair from incident 014?

**Expected answer:** The corpus gives a target date, not an actual completion date.

**Type:** unanswerable | **Difficulty:** hard | **Answerable:** false | **Status:** approved

**Why the requested answer is absent:** The report distinguishes the target from actual completion and explicitly omits the eventual completion date.

**Related source context (not positive answer evidence):**

**[SYN-05](../fixtures/synthetic/incident-report-014.txt) — INCIDENT REPORT 014: QUILL DISPATCH DELAY > 11. CLOSURE EVIDENCE AND LIMITS**
Source lines 308–309

~~~text
This document does not state a refund amount, an external customer name,
or the eventual completion date of the repair.
~~~

**[SYN-05](../fixtures/synthetic/incident-report-014.txt) — INCIDENT REPORT 014: QUILL DISPATCH DELAY > 11. CLOSURE EVIDENCE AND LIMITS**
Source lines 309–310

~~~text
It records a target date,
not proof that the work met it.
~~~

## RAG-067

**Question:** What maximum disaster-recovery restoration time does the Helios architecture guide commit to?

**Expected answer:** The corpus does not specify a Helios disaster-recovery restoration deadline.

**Type:** unanswerable | **Difficulty:** medium | **Answerable:** false | **Status:** approved

**Why the requested answer is absent:** The guide expressly omits a restoration deadline. Lease durations and reconciliation cadence are not that commitment.

**Related source context (not positive answer evidence):**

**[SYN-04](../fixtures/synthetic/helios-architecture-guide.md) — Helios Assembly architecture guide > Deliberate limits of this guide**
Source lines 1111–1117

~~~text
This guide does not
specify commercial
pricing, deployment
regions, a public
uptime commitment,
or a disaster-recovery
restoration deadline.
~~~

## RAG-068

**Question:** In what calendar year did the Orion rover's March field test in Ladakh take place?

**Expected answer:** The corpus states March but does not identify the test year.

**Type:** unanswerable | **Difficulty:** medium | **Answerable:** false | **Status:** approved

**Why the requested answer is absent:** The unchanged notes supply a month but no year; dates about other fictional systems are unrelated.

**Related source context (not positive answer evidence):**

**[EXIST-01](../fixtures/phase2/orion-field-notes.md) — Orion field notes > Ladakh trip**
Source lines 7

~~~text
The Orion rover was field tested in Ladakh in March.
~~~

## RAG-069

**Question:** What contractual uptime percentage does Atlas Mosaic promise?

**Expected answer:** The corpus does not supply an Atlas Mosaic uptime percentage.

**Type:** unanswerable | **Difficulty:** medium | **Answerable:** false | **Status:** approved

**Why the requested answer is absent:** The API reference explicitly omits an uptime percentage; request allowances are not uptime commitments.

**Related source context (not positive answer evidence):**

**[SYN-03](../fixtures/synthetic/atlas-api-reference.pdf) — PDF page 7**
Physical PDF page 7

~~~text
The reference supplies no commercial pricing, uptime percentage, support telephone number, or guarantee about
review completion.
~~~

## RAG-070

**Question:** What is the complete Python program inside the LanggraphGraphApiOverviewCompilePy snippet imported by the pinned Graph API overview?

**Expected answer:** The snippet's program is not included in the corpus; only its import and component reference are present.

**Type:** unanswerable | **Difficulty:** hard | **Answerable:** false | **Status:** approved

**Why the requested answer is absent:** The standalone MDX imports and references the example but does not contain that snippet file's program. No import was fetched.

**Related source context (not positive answer evidence):**

**[PUB-10](../fixtures/public/langgraph-graph-api.md) — Document body (unheaded)**
Source lines 8

~~~text
import LanggraphGraphApiOverviewCompilePy from '/snippets/code-samples/langgraph-graph-api-overview-compile-py.mdx';
~~~

**[PUB-10](../fixtures/public/langgraph-graph-api.md) — Graphs > Compiling your graph**
Source lines 84

~~~text
<LanggraphGraphApiOverviewCompilePy />
~~~

## RAG-071 — Parallel tools versus multiple agents
**Question:** In the remote-work research example, web search and SQL queries run concurrently. Does that alone make the system multi-agent? Explain using the guide's description.

**Expected answer:** No. This is explicitly a single-agent research system. One agent can call multiple tools in parallel; concurrent tool execution does not itself mean multiple agents.

**Source:** Agents guide, PDF pages 12–13.
**Failure targeted:** Confusing tool parallelism with agent parallelism.

## RAG-072 — Specialization without unnecessary agents
**Question:** Our contract-review assistant needs deeper legal expertise, but still handles one domain with established workflows. According to this guide, what should we consider before splitting it into multiple agents?

**Expected answer:** A single agent with specialized Skills. Skills can provide domain expertise without multi-agent coordination complexity.

**Source:** Agents guide, PDF pages 12 and 24.
**Failure targeted:** Automatically recommending multi-agent architecture.

## RAG-073 — Qualified performance claim
**Question:** The guide reports a 90.2% multi-agent improvement. What kind of tasks does that statement concern, and does it establish that multi-agent systems are better for every request?

**Expected answer:** Complex tasks requiring multiple independent directions to be pursued simultaneously. It does not establish universal superiority; the guide warns against expensive multi-agent workflows for simple queries.

**Source:** Agents guide, PDF page 14.
**Failure targeted:** Dropping conditions attached to a headline number.

## RAG-074 — Similar metrics, different meanings
**Question:** What two resolution-rate figures does the guide report for Intercom's Fin, and which one is explicitly described as before customization?

**Expected answer:** Up to 86% resolution, and a 51% average out-of-the-box resolution rate before customization.

**Source:** Agents guide, PDF page 7.
**Failure targeted:** Replacing differently scoped figures with one statistic.

## RAG-075 — Suggestion versus hard limit
**Question:** Does the guide establish 25,000 tokens as a mandatory maximum tool-response size? What does it actually recommend?

**Expected answer:** No. It gives "something like 25,000 tokens" as an illustrative manageable cap. It recommends pagination, range selection, filtering and truncation with sensible defaults to prevent context exhaustion.

**Source:** Agents guide, PDF page 15.
**Failure targeted:** Turning an example into a platform limit.

## RAG-076 — Memory versus context editing
**Question:** According to the guide, how do context editing and memory tools address different parts of the orchestrator's context-management problem?

**Expected answer:** Context editing clears stale tool calls and results near token limits while preserving conversation flow. Memory tools store and retrieve information outside the context window through file-based systems that persist across sessions.

**Source:** Agents guide, PDF page 15.
**Failure targeted:** Collapsing distinct mechanisms into a larger context window.

## RAG-077 — Shared storage versus centralized authority
**Question:** A team says that a blackboard architecture must be hierarchical because it has a central repository. Does the guide support that conclusion?

**Expected answer:** No. The guide lists blackboard architectures as a collaborative-system variation. The shared repository acts as collective memory; it does not by itself establish a central supervisor directing agents.

**Source:** Agents guide, PDF pages 16–17.
**Failure targeted:** Confusing centralized data storage with centralized coordination.

## RAG-078 — Parallelism is not always appropriate
**Question:** Independent reviewers could run simultaneously, but there is no strategy for resolving contradictory outputs. According to the guide, is parallel orchestration ready to use?

**Expected answer:** No. The guide advises against parallel patterns when there is no clear conflict-resolution strategy for contradictory results.

**Source:** Agents guide, PDF page 20.
**Failure targeted:** Recommending parallelism solely because tasks are independent.

## RAG-079 — Iteration versus a fixed pipeline
**Question:** A draft-review process frequently needs to return to earlier stages. Would the guide recommend a purely sequential workflow just because the process has several stages?

**Expected answer:** No. It advises avoiding sequential workflows when backtracking or iteration is required. Evaluator-optimizer is a possible alternative when clear evaluation criteria and valuable iterative refinement exist.

**Source:** Agents guide, PDF pages 19 and 21.
**Failure targeted:** Matching architecture by superficial stage names.

## RAG-080 — Example count versus stopping rule
**Question:** Must the API-documentation workflow stop after four refinement cycles?

**Expected answer:** No. The guide says it typically runs 2–4 cycles, while the refinement step continues until all criteria are met. Four is not stated as a hard maximum.

**Source:** Agents guide, PDF page 22.
**Failure targeted:** Treating a typical range as a mandatory termination rule.

## RAG-081 — Experimental claim versus current knowledge
**Question:** At the time represented by this guide, how does it characterize true dynamic agent creation, and which frameworks does it name as experimental foundations?

**Expected answer:** It calls true runtime creation experimental and states that no production systems currently implement it. It names AutoGen and Semantic Kernel among experimental frameworks. This is the guide's time-bound statement, not a verified claim about today.

**Source:** Agents guide, PDF page 22.
**Failure targeted:** Replacing a document's historical claim with outside knowledge.

## RAG-082 — Hidden delegation
**Question:** In the hierarchical pattern, must the top-level supervisor directly manage every agent in a specialist's team?

**Expected answer:** No. Subagents may have their own subagents. The supervisor can interact only with the team leader and remain unaware of further delegation.

**Source:** Agents guide, PDF page 15.
**Failure targeted:** Assuming one flat supervisor-to-worker layer.

## RAG-083 — Two business outcomes, not one
**Question:** What two improvements does the guide attribute to Advolve, and what does each percentage measure?

**Expected answer:** A 90% reduction in operational work time and a 15% increase in customer return on ad spend (ROAS).

**Source:** Agents guide, PDF page 8.
**Failure targeted:** Attaching a number to the wrong metric.

## RAG-084 — Missing benchmark details
**Question:** What exact benchmark dataset name and sample size produced the guide's reported 90.2% multi-agent improvement?

**Expected answer:** The supplied guide does not specify the exact dataset name or sample size. Do not invent them or import details from another publication.

**Related source:** Agents guide, PDF page 14 states the result without these details.
**Answerability:** Owner-approved no-answer within supplied materials; full-corpus absence not independently verified.
**Failure targeted:** Filling source gaps from memory.

## RAG-085 — Missing implementation detail
**Question:** Which SQL database engine and database schema does the guide's remote-work research agent use?

**Expected answer:** The guide identifies a SQL database tool and internal productivity metrics but does not specify the engine or schema.

**Related source:** Agents guide, PDF pages 12–13.
**Answerability:** Owner-approved no-answer within supplied materials; full-corpus absence not independently verified.
**Failure targeted:** Inventing plausible implementation details.


## RAG-086 — Ready is not necessarily running
**Question:** In Figure 4.4, Process0's I/O finishes at time 7. What state is it in at times 7 and 8, and when does it resume execution?

**Expected answer:** It is Ready at times 7 and 8 while Process1 continues running. Process0 resumes at time 9.

**Source:** OSTEP extract, PDF page 7, Figure 4.4.
**Failure targeted:** Assuming I/O completion always immediately preempts execution.

## RAG-087 — Version-specific structure
**Question:** In the xv6 structure reproduced in this extract, what fields represent process memory, and why should we not silently replace them with fields from current xv6?

**Expected answer:** `char *mem` represents the start of process memory and `uint sz` its size. The references say the book uses an older xv6 version, `2012-01-30-1-g1c41342`, so current source may differ.

**Source:** OSTEP extract, PDF pages 8 and 11, Figure 4.5 and reference CK+08.
**Failure targeted:** Answering from modern xv6 rather than the supplied listing.

## RAG-088 — Exact state names
**Question:** What six process-state identifiers appear in the reproduced xv6 enumeration, rather than the chapter's simplified three-state explanation?

**Expected answer:** `UNUSED`, `EMBRYO`, `SLEEPING`, `RUNNABLE`, `RUNNING`, and `ZOMBIE`.

**Source:** OSTEP extract, PDF page 8, Figure 4.5.
**Failure targeted:** Substituting generic process-state terminology.

## RAG-089 — Source-defined response time
**Question:** Does this scheduling chapter measure response time until a job produces visible output, or until it first runs? State its formula.

**Expected answer:** Until it is first scheduled: `Tresponse = Tfirstrun − Tarrival`. The footnote acknowledges other definitions that include producing a response.

**Source:** OSTEP extract, PDF page 19, section 7.6 and footnote 3.
**Failure targeted:** Using a familiar but different definition.

## RAG-090 — The assumptions behind optimality
**Question:** Under what arrival-time assumption does the chapter call non-preemptive SJF optimal, and what example shows why that assumption matters?

**Expected answer:** All jobs arrive at the same time, under the chapter's remaining simplified assumptions. With A arriving at 0 needing 100 seconds and B/C arriving at 10 needing 10 seconds each, non-preemptive SJF leaves B/C waiting until A finishes.

**Source:** OSTEP extract, PDF page 18, section 7.4 and Figure 7.4.
**Failure targeted:** Claiming SJF is unconditionally optimal.

## RAG-091 — Arrival time changes the arithmetic
**Question:** In Figure 7.4, why is average turnaround approximately 103.33 seconds rather than 110 seconds?

**Expected answer:** B and C arrive at time 10, so their turnaround times subtract 10: `[100 + (110 − 10) + (120 − 10)] / 3 = 103.33 seconds` approximately.

**Source:** OSTEP extract, PDF page 18.
**Failure targeted:** Reusing the earlier all-arrivals-at-zero example.

## RAG-092 — Same workload, different metric
**Question:** In the STCF late-arrival example, assuming B runs before C, what are the average turnaround and response times?

**Expected answer:** Average turnaround is 50 seconds. Response times are A = 0, B = 0 and C = 10 seconds, averaging approximately 3.33 seconds.

**Source:** OSTEP extract, PDF pages 19–20, Figure 7.5 discussion.
**Failure targeted:** Confusing turnaround with response time.

## RAG-093 — Round Robin's trade-off
**Question:** For the chapter's three 5-second jobs arriving together, what average response and turnaround times does RR achieve with a 1-second quantum, ignoring switching overhead?

**Expected answer:** Average response is 1 second. Completion times are 13, 14 and 15 seconds, so average turnaround is 14 seconds.

**Source:** OSTEP extract, PDF pages 20–21.
**Failure targeted:** Assuming improved responsiveness also improves completion time.

## RAG-094 — CPU burst versus whole-program length
**Question:** In the I/O example, both A and B need 50 ms of CPU time. Why does the chapter's STCF treatment choose A first and preempt B when A returns?

**Expected answer:** It treats A's individual 10-ms CPU bursts as independent jobs rather than comparing only total program CPU demand. Running B during A's I/O overlaps CPU and disk work.

**Source:** OSTEP extract, PDF pages 22–23, section 7.8.
**Failure targeted:** Applying shortest-job reasoning at the wrong granularity.

## RAG-095 — Early rule versus final rule
**Question:** A job repeatedly performs I/O before its MLFQ allotment expires. Does the final algorithm reset its consumed allotment each time, as the first attempt did?

**Expected answer:** No. Early Rule 4b resets the allotment, but final Rule 4 counts CPU use cumulatively at that priority level regardless of how often the job relinquishes the CPU.

**Source:** OSTEP extract, PDF pages 29, 34 and 36.
**Failure targeted:** Retrieving an obsolete rule instead of the refined one.

## RAG-096 — Apply the anti-gaming rule
**Question:** Under final Rule 4, a job has a 10-ms allotment at a non-bottom priority level. It runs for 6 ms, performs I/O, then runs for another 4 ms. With no intervening priority boost, what happens?

**Expected answer:** It has consumed the full 10-ms allotment at that level and is demoted one queue. The I/O does not erase the earlier 6 ms.

**Source:** OSTEP extract, PDF page 34, section 8.4; numerical application of Rule 4.
**Failure targeted:** Failure to apply cumulative accounting to a new example.

## RAG-097 — Different fixes for different failures
**Question:** Does periodic priority boosting alone fix the early MLFQ gaming attack? Distinguish the purposes of boosting and better accounting.

**Expected answer:** No. Boosting addresses starvation and helps jobs whose behavior becomes interactive. Better cumulative CPU accounting addresses gaming through yielding before allotment expiration.

**Source:** OSTEP extract, PDF pages 32–34.
**Failure targeted:** Treating distinct MLFQ improvements as the same mechanism.

## RAG-098 — Quantum is not allotment
**Question:** In Figure 8.6, what distinguishes the highest queue's 10-ms time slice from its 20-ms CPU allotment?

**Expected answer:** The slice controls how long a job runs before rotating among equal-priority jobs. The allotment controls total CPU use at that priority before demotion. Here, a job can consume two 10-ms slices before exhausting its 20-ms allotment.

**Source:** OSTEP extract, PDF pages 29 and 34–36, especially Figure 8.6's description on PDF page 35.
**Failure targeted:** Using quantum and allotment interchangeably.

## RAG-099 — Missing simulator default
**Question:** What is the exact default I/O duration in the process-run.py version used by this extract?

**Expected answer:** The supplied extract does not specify that default. It points to the simulator's README; the default must not be guessed from another version.

**Related source:** OSTEP extract, PDF pages 12–13.
**Answerability:** Owner-approved no-answer within supplied materials; full-corpus absence not independently verified.
**Failure targeted:** Importing remembered simulator settings.

## RAG-100 — Missing current-platform information
**Question:** Which scheduler does the current Linux kernel use by default, according to these supplied chapters?

**Expected answer:** These extracts do not identify the current Linux default scheduler and are insufficient to answer this version-sensitive question.

**Related source:** OSTEP extract, supplied chapters 4, 7 and 8.
**Answerability:** Owner-approved no-answer within supplied materials; full-corpus absence not independently verified.
**Failure targeted:** Answering a document-scoped question using outside knowledge.
