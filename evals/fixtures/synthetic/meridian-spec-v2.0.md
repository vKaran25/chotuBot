---
synthetic: true
doc_id: SYN-02-V2.0
version: "2.0"
---
FICTIONAL DOCUMENT - not real-world information

# Meridian Relay product specification, version 2.0

## Status and applicability

Meridian Relay is an invented service for accepting measurement batches from
laboratory gateways. This document defines the version 2.0 compatibility
profile. It is not a statement about a real product. A workspace continues
to use its provisioned profile until an operator records an explicit
migration event.

The workspace remains the boundary for authorization, retained batches, and
request allowances. A gateway belongs to one workspace at a time. Requests
that name another workspace's gateway return the same not-found response
as requests naming an unknown gateway. The response must not confirm the
existence of the other registration.

A client library upgrade does not migrate a workspace. Before using this
contract, the integration owner checks that the workspace configuration says
`meridian-2.0`. The service rejects attempts to select a profile through an
arbitrary request header. That rule avoids accidental changes caused by a
copied example or a shared network proxy.

## Capacity contract

| Item | Version 2.0 limit | Scope |
|---|---|---|
| Measurements in one batch | 600 | One accepted request |
| Encoded request body | 2 MiB | Entire request body |
| Simultaneous active gateways | 30 | One workspace |
| Ingestion requests | 150 per minute | One workspace |
| Batch retention | 21 days | Accepted batch content |
| Client retry window | 30 minutes | One idempotency key |

One MiB means 1,048,576 bytes. The body limit applies after transport
decoding and includes JSON punctuation and field names. The gateway limit
counts active registrations, not open network connections. Closing a
connection therefore does not free a registration slot.

The service validates the entire request before accepting it. A request
over either batch limit is rejected in full; there is no implicit
truncation or partial success. Clients that divide work into smaller
requests must still respect the workspace's ingestion allowance. Increased
capacity is not permission to bypass workspace isolation or validation.

## Ingestion interface

### POST /v2/batches

The supported ingestion endpoint is `POST /v2/batches`. Its required
fields are `gateway_id`, `batch_key`, and `measurements`. Optional fields
are `captured_at` and `operator_note`. The client-assigned `batch_key`
identifies the logical batch, while the idempotency key identifies a
delivery attempt.

| Field | Required | Meaning |
|---|---|---|
| gateway_id | Yes | Active gateway registration in the current workspace |
| batch_key | Yes | Client-assigned reference preserved in exports |
| measurements | Yes | Nonempty array of measurement objects |
| captured_at | No | Descriptive client observation timestamp |
| operator_note | No | Human-readable annotation |

```http
POST /v2/batches
Idempotency-Key: vial-run-42-attempt-a
Content-Type: application/json
```

```json
{
  "gateway_id": "gw_cobalt",
  "batch_key": "vial-run-42",
  "measurements": [{"channel": "temperature", "value": 18.4}]
}
```

Successful acceptance returns status 202 with a `receipt_id` and a
`retained_until` timestamp. The timestamp tells the client when this
accepted batch's content is scheduled to expire. It does not promise that
the batch has already reached final storage. Clients still inspect the
receipt to determine processing state.

### Deprecated endpoint

`POST /v1/measurements/push` is deprecated for version 2.0 workspaces.
During an explicitly enabled migration bridge it remains an alias for
`POST /v2/batches` and uses the 2.0 limits. Without that bridge, it returns
status 410 and error code `MR_ENDPOINT_RETIRED`.

There is no automatic redirect because a client must preserve the body and
delivery identity deliberately. The bridge must be enabled on the workspace,
not inferred from a client's user-agent string. A successful request through
the alias does not switch the workspace back to the 1.2 profile.

### GET /v2/receipts/{receipt_id}

The receipt endpoint reports `queued`, `stored`, or `rejected`. A queued
receipt has passed initial acceptance but is not yet final. A stored
receipt corresponds to durable batch content. A rejected receipt includes
a machine-readable reason and never claims that some measurements were
accepted.

The returned `retained_until` describes content retention, not the lifetime
of the receipt's journal entry. Receipt identifiers remain opaque. Their
characters must not be decoded into gateway names, timestamps, or
authorization decisions. Readers must check the actual fields returned by
the service.

## Retry and identity rules

### Delivery retries

Within the 30-minute retry window, the same idempotency key and identical
received body bytes return the original receipt. Reusing that live key
with a different body returns status 409 and `MR_KEY_REUSED`. Semantically
equivalent JSON with different whitespace still counts as a different body.
The service does not canonicalize client JSON for this comparison.

When a response is lost, the client reuses the original key and body
inside the window. A new key is not a harmless substitute: it can create
another accepted batch. Once the retry window has expired, the client
must inspect the earlier receipt before deciding whether a new delivery
is appropriate.

### Gateway identifiers

Disabling a gateway prevents new ingestion but leaves already accepted
batches subject to ordinary retention. Re-enabling that registration
preserves its identifier. Display names remain non-unique labels intended
for people; they are not credentials, unique keys, or a way to cross
workspace boundaries.

## Retention and export

Version 2.0 retains accepted batch content for 21 days from acceptance.
Editing an operator note does not restart the clock. Service-side time,
not `captured_at`, controls expiration. An old or future gateway timestamp
therefore cannot extend the lifetime of a stored batch.

An export includes available measurements, their original `batch_key`,
the receipt identifier, and `retained_until`. It excludes credentials and
internal queue diagnostics. Export requests operate on a snapshot of
content that still exists; they cannot restore batches already removed
by retention or recover a request that never passed acceptance.

The receipt journal is separate from retained measurement content. A journal
entry can outlive its batch, but this document does not define a general
journal retention duration. Clients must not conclude that content remains
available solely because they can still inspect a receipt transition.

## Operational safeguards

A workspace ingestion pause does not queue hidden successful requests.
Requests made while the pause is active are rejected, while authorized
reads of retained content remain available. The normal expiration clock
continues during the pause. Operators must not describe a pause as a
backup, a deletion request, or an extension of retention.

An integration runbook should preserve the exact request bytes associated
with an unresolved timeout. This allows a client to follow the retry
contract rather than reconstructing a nearly equivalent body. Operators
can redact unrelated annotations when sharing a diagnostic account, but
the client must retain its original bytes locally for an actual retry.

## Error contract

| Error code | HTTP status | Interpretation |
|---|---|---|
| MR_BATCH_TOO_LARGE | 413 | Batch count or body size exceeds the active profile |
| MR_GATEWAY_INACTIVE | 409 | Registration exists in this workspace but is disabled |
| MR_KEY_REUSED | 409 | A live idempotency key was reused with different bytes |
| MR_RATE_LIMITED | 429 | Workspace ingestion allowance is exhausted |
| MR_ENDPOINT_RETIRED | 410 | The deprecated ingestion path has no enabled bridge |

Clients branch on machine-readable codes rather than exact English
messages. A message can be clarified without changing the contract.
Receiving one error does not waive another rule; for example, changing the
endpoint does not cure an oversized body. Diagnostic tools should show both
the active profile and the requested route.

## Supersession and migration

For a workspace provisioned with the 2.0 profile, this document supersedes
version 1.2's capacity limits, ingestion route, receipt route, retry window,
and batch-retention rules. It does not retroactively change a workspace
still provisioned for 1.2, and it does not reset the expiration timestamp
of a batch accepted before migration.

Workspace isolation, opaque receipt identifiers, all-or-nothing acceptance,
and byte-for-byte retry identity continue in version 2.0. These are
explicitly retained rules, not permission to combine the 1.2 endpoint
contract with whichever 2.0 limit a client prefers.

The migration owner is Tamsin Vale. Before migration, that owner records
the workspace's current profile, outstanding receipt identifiers, and the
client route change. After migration, the owner verifies the new route and
one expected retired-route response with the bridge disabled. Any bridge
exception must be recorded separately from the profile change.

## Acceptance checklist

The integration owner verifies a small accepted batch, receipt polling,
an oversized request, a changed body with a reused key, and the deprecated
route behavior. The verification record states whether the migration bridge
was enabled. A successful alias request without that context is an
incomplete migration test.

Commercial pricing, regional availability, migration-bridge expiry dates,
and service-credit terms are intentionally unspecified here. A client
must not derive those terms from the larger capacity limits or from the
existence of a bridge. Questions about such commitments require a separate
document rather than an invented answer.
