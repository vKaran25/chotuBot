---
synthetic: true
doc_id: SYN-01
version: "1.0"
---
FICTIONAL DOCUMENT - not real-world information

# Vela Quality Office: defect classification policy

## Purpose and scope

This policy belongs to the invented Vela Quality Office. It governs defects
reported against the fictional Lumen inspection console and its attached label
printer. It is not an industry classification scheme. A code describes the
observed failure, while severity describes the current effect on a customer.
The same defect may therefore change severity without changing its identifier.

The release coordinator owns this policy. Test operators collect observations
but do not negotiate code meanings during a release meeting. Where several
symptoms occur together, the ticket records one primary code and any secondary
codes in separate fields. A short description must accompany every identifier;
a string of digits alone is not an acceptable report.

## Severity and response

| Severity | Meaning in this policy | Acknowledge within | Release consequence |
|---|---|---|---|
| S1 | An inspection result can be assigned to the wrong physical item | 15 minutes | Stop shipment and quarantine affected labels |
| S2 | An operator cannot complete inspection, but no wrong assignment is observed | 2 working hours | Hold the affected workflow |
| S3 | Inspection completes correctly using a documented workaround | 1 working day | Release coordinator may accept a temporary waiver |
| S4 | Presentation defect with no effect on inspection or assignment | 3 working days | Track for a later maintenance release |

Acknowledgment is a named person accepting responsibility, not an automated
notification. Working hours mean the office's staffed support period; this
document does not define a worldwide calendar. If a reporter cannot rule out a
wrong assignment, the coordinator initially treats the report as S1. That
precaution changes the response, not the evidence required to confirm a cause.

## Registered defect codes

| Code | Registered meaning | Default severity | Responsible group |
|---|---|---|---|
| DEF-0417 | The printed label contains a batch identifier from the previous inspection | S1 | Label Integrity |
| DEF-0471 | The label preview shows an old batch identifier, but the physical label is correct | S3 | Console Experience |
| DEF-0147 | The printer refuses a new label because its paper sensor remains latched | S2 | Device Operations |
| DEF-0714 | A correctly printed label uses an unexpected font weight | S4 | Console Experience |
| DEF-0520 | A completed inspection is absent from the operator's local history view | S3 | History Services |
| DEF-0521 | An inspection is stored twice after an interrupted acknowledgment | S2 | History Services |
| DEF-0608 | An attached camera cannot begin a capture session | S2 | Device Operations |
| DEF-0680 | The camera thumbnail remains blank after a successful capture | S3 | Console Experience |

Default severity assumes the exact condition stated in the table. A ticket
must not retain the default when new observations show a different customer
effect. For example, a preview problem becomes S2 if the workstation's
documented workaround cannot be used. It does not become DEF-0417 unless the
physical label itself carries the wrong batch identifier.

## Distinguishing similar identifiers

### DEF-0417 and DEF-0471

DEF-0417 concerns the printed object. DEF-0471 concerns only the screen preview.
To distinguish them, the operator compares the selected inspection's batch
identifier with the identifier on a newly printed label. A screenshot alone
cannot establish DEF-0417. The operator attaches a photograph of the physical
label and the inspection record reference, with unrelated customer information
covered before the evidence is circulated.

Do not swap the last two digits when copying a code into a handover message.
Read the description back to the receiver as well as the identifier. The
temporary workaround for DEF-0471 is to close and reopen the preview panel
before confirmation. There is no approved shipping workaround for DEF-0417;
the affected labels remain quarantined until the release coordinator signs the
verification record.

### DEF-0608 and DEF-0680

A failed camera session and a missing thumbnail are not equivalent. For
DEF-0608, no new capture begins. For DEF-0680, the full inspection image is
available when opened from the inspection record, even though its thumbnail is
blank. Operators should first check the full image through that record. They
must not infer image loss merely from the small preview.

## Exception recorded outside the register

One historical condition remains prose-only because it is handled through the
quality office rather than the ordinary engineering queue. DEF-0902 means that
a replacement label was attached before the original label was removed.
Its initial severity is S1, and its responsible group is Label Integrity.
The operator isolates the item and records both label serials. This condition
must not be silently recoded as DEF-0417: the printed values can both be correct
even though two labels are present.

The absence of DEF-0902 from the register table does not make it an unknown
code. Conversely, an identifier mentioned in a customer email does not become a
registered code merely because it resembles an existing entry. Unrecognized
identifiers are retained verbatim in the report's original-description field,
while the classification field remains unassigned pending coordinator review.

## Required ticket evidence

Every defect ticket includes the operator's workstation alias, the inspection
record reference, the observed behavior, and the expected behavior. For a
printing defect it also includes the printer alias and whether the observation
came from a preview, a physical label, or both. Those distinctions let another
operator repeat the check without guessing what the original reporter saw.

Evidence must describe a reproducible observation or explicitly say that the
condition has not been reproduced. Avoid descriptions such as "the printer is
broken" when the actual observation is a blank thumbnail. If the report covers
several items, list their record references individually rather than attaching
a folder with no explanation of which image belongs to which inspection.

The quality office keeps original observations even when later evidence
changes the classification. A correction adds a dated note explaining the old
code, the new code, and the reason. It does not erase the earlier account.
This preserves a useful trail when a handover has already referred to the
original identifier.

## Triage and escalation

The duty coordinator checks the assignment risk first, the ability to finish
inspection second, and the availability of a documented workaround third.
An impressive-looking screen defect does not outrank a less visible wrong
assignment. The coordinator records the customer effect before considering the
engineering team's estimate of how difficult the repair will be.

An unresolved disagreement about severity goes to the release coordinator.
The team follows the more protective response while the disagreement is open.
Escalation is not permission to merge two tickets that describe different
physical outcomes. Related tickets may link to a shared investigation, but
their observations and identifiers remain separate.

## Closure and verification

The person who changes the code is not the sole verifier of the repair.
A second operator repeats the reported sequence using a new inspection
record. For a label-integrity issue, that check includes the physical label;
reopening a preview alone is insufficient. The verifier records the tested
build and describes what was compared.

A ticket closes only when the verification record is attached and the duty
coordinator accepts the resulting classification. A temporary waiver can
permit a release without closing the defect, but the waiver must name its
scope and its owner. This policy intentionally specifies no general waiver
expiry period or financial compensation schedule.
