---
synthetic: true
doc_id: SYN-02-V1.2
version: "1.2"
---
FICTIONAL DOCUMENT - not real-world information

# Meridian Relay product specification, version 1.2

## Status and applicability

Meridian Relay is an invented service for accepting small measurement batches
from laboratory gateways. This document defines version 1.2 of its fictional
customer contract. It applies only to workspaces explicitly provisioned for
the 1.2 compatibility profile. The product is unrelated to any real service
with a similar name.

A workspace is the boundary for authorization, retained batches, and rate
limits. A gateway belongs to one workspace at a time. A client that supplies a
valid gateway identifier from another workspace receives the same not-found
response as a client supplying an unknown identifier. The response must not
reveal whether the other workspace exists.

The compatibility profile is selected when the workspace is provisioned.
Sending an extra version header does not move a workspace to another profile.
Operators must inspect the workspace's configuration record when diagnosing a
contract disagreement. An example copied from a different profile is not
evidence that the current workspace accepts the same behavior.

## Capacity contract

| Item | Version 1.2 limit | Scope |
|---|---|---|
| Measurements in one batch | 240 | One accepted request |
| Encoded request body | 512 KiB | Entire request body |
| Simultaneous active gateways | 12 | One workspace |
| Ingestion requests | 90 per minute | One workspace |
| Batch retention | 14 days | Accepted batch content |
| Client retry window | 10 minutes | One idempotency key |

One KiB means 1,024 bytes. The body limit includes field names, delimiters, and
measurement values after transport decoding. The gateway limit counts active
registrations, not concurrent network connections. Disabling a registration
frees its slot, but closing a connection does not.

A request exceeding any capacity limit is rejected as a whole. Meridian
does not silently keep the first measurements and discard the remainder.
The response describes which limit was exceeded without echoing the complete
measurement body. A client should correct the batch or wait for capacity
rather than changing identifiers merely to repeat the same invalid request.

## Ingestion interface

### POST /v1/measurements/push

The ingestion endpoint is `POST /v1/measurements/push`. It accepts a JSON
object with `gateway_id`, `batch_key`, and `measurements`. The `batch_key` is
the client's stable name for the logical batch, while the idempotency key
protects a particular delivery attempt. They serve different purposes and
must not be substituted for one another.

| Field | Required | Meaning |
|---|---|---|
| gateway_id | Yes | Active gateway registration in the current workspace |
| batch_key | Yes | Client-assigned batch reference |
| measurements | Yes | Nonempty array of measurement objects |
| captured_at | No | Client observation timestamp |
| operator_note | No | Human-readable note retained with the batch |

```http
POST /v1/measurements/push
Idempotency-Key: vial-run-27-attempt-a
Content-Type: application/json
```

```json
{
  "gateway_id": "gw_cobalt",
  "batch_key": "vial-run-27",
  "measurements": [{"channel": "temperature", "value": 18.4}]
}
```

A successful acceptance returns status 202 and a `receipt_id`. Acceptance
means the batch passed validation and entered the receipt journal. It does not
mean a downstream reader has already consumed the measurements. Clients use
the receipt interface to distinguish those states rather than treating an
acceptance response as final processing confirmation.

### GET /v1/receipts/{receipt_id}

The receipt endpoint reports `queued`, `stored`, or `rejected`. A queued
receipt has not reached final storage. A stored receipt identifies a durable
batch. A rejected receipt includes a machine-readable reason and contains no
partial success count because partial acceptance is not supported.

Receipt identifiers are opaque. A client may store and compare them but must
not derive a gateway name, ordering guarantee, or creation date from their
characters. A not-found response can mean an unknown receipt, an inaccessible
workspace, or a receipt whose content has expired.

## Retry and identity rules

### Delivery retries

Within the 10-minute retry window, the same idempotency key and identical
request body return the original receipt. The same key with a different body
returns status 409 and error code `MR_KEY_REUSED`. The comparison uses the
received body bytes; changing whitespace in a JSON body therefore changes the
body for this rule even when the decoded values are equivalent.

After the retry window expires, clients must obtain the earlier receipt state
before attempting a new delivery. This version makes no promise that a late
retry can be safely distinguished from a new request. Operators should not
recommend repeatedly generating new keys while a gateway's connection is
unstable, because that can create separate accepted batches.

### Gateway identifiers

A disabled gateway cannot ingest new batches. Re-enabling the same
registration preserves its gateway identifier, but it does not restore
expired batch content. Gateways have display names for operator convenience;
those names are not unique and do not appear in authorization decisions.
All operational requests use the registration identifier.

## Retention and export

Batch content is retained for 14 days from acceptance. Changing an
`operator_note` does not restart the retention clock. The journal records
receipt transitions separately from the measurement content, so an operator
may still see a journal entry after the related content is no longer
available. This specification does not promise indefinite journal retention.

Workspace owners can request an export of currently retained batches.
An export contains the original `batch_key`, the stored measurement objects,
and the receipt identifier. It excludes authentication material and internal
queue diagnostics. The export is a snapshot of available content, not a way
to retrieve batches already removed by retention.

## Operational safeguards

Clients must not interpret a network timeout as evidence that a request was
rejected. The service may have accepted a batch before the connection failed.
The prescribed recovery is to reuse the original idempotency key and original
body inside the retry window, then inspect the returned receipt.

Operators may temporarily disable ingestion for a workspace while
investigating a suspected identity problem. Existing retained batches remain
readable to authorized readers during that pause. A pause is not deletion,
and the normal retention clock continues to run. A disabled workspace must
not accumulate hidden accepted requests for later release.

Service-side timestamps determine rate-limit windows and retention. A
gateway's `captured_at` value is descriptive metadata, not authority for
extending either limit. A laboratory with a gateway clock set far in the past
therefore receives the same service-side retention period as any other
workspace using the 1.2 profile.

## Error contract

| Error code | HTTP status | Interpretation |
|---|---|---|
| MR_BATCH_TOO_LARGE | 413 | Measurement count or body size exceeds the profile limit |
| MR_GATEWAY_INACTIVE | 409 | The gateway registration exists here but is disabled |
| MR_KEY_REUSED | 409 | A live idempotency key was presented with different body bytes |
| MR_RATE_LIMITED | 429 | The workspace's ingestion request allowance is exhausted |

Clients should branch on the error code rather than exact English wording.
The message is written for a person and may be clarified without a profile
change. An error response does not authorize a client to exceed another
limit; for example, splitting a large batch still consumes separate requests
against the same workspace allowance.

## Compatibility and change control

Version 1.2 is self-contained for its compatibility profile. This document
does not describe a migration to version 2.0 and makes no claim that later
profiles preserve these limits or endpoint names. When two specifications
disagree, a reader must first identify the workspace's profile rather than
mixing the more generous limits from one with the interface of the other.

The release owner records a profile change as an explicit provisioning
event. A customer support message, a new client library, or a changed display
name is not a provisioning event. Tests for the 1.2 contract must continue
to use the limits and behavior in this document until the workspace is
deliberately moved.

## Acceptance checklist

Before enabling a gateway, the workspace owner checks registration identity,
batch sizing, receipt polling, and timeout recovery using a harmless sample
batch. The check must include one intentionally changed body with a reused
key so the client demonstrates that it recognizes `MR_KEY_REUSED` rather
than retrying forever.

The owner also verifies that export output distinguishes client batch
references from service receipt identifiers. A successful sample run does
not waive capacity limits for later traffic. The integration record names
the tested profile and keeps the request examples used during the check.
This version intentionally leaves commercial pricing, regional availability,
and service-credit terms unspecified.
