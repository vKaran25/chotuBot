---
synthetic: true
doc_id: SYN-03-SOURCE
version: "1.0"
counts_for_retrieval: false
---
FICTIONAL DOCUMENT - not real-world information

# Atlas Mosaic API reference

## Contract overview

Atlas Mosaic is an invented archive-preparation service. It lets a laboratory
reserve an assembly slot, seal an immutable snapshot, and move a review cursor
through the resulting records. All routes, identifiers, tokens, organizations,
and examples in this reference are fictional. The example origin is
`https://atlas.example.invalid`; it is not a reachable production endpoint.

This reference defines the `mosaic-1` contract. A reservation is a temporary
claim on preparation capacity. A snapshot is a sealed record of selected
archive objects. A cursor is a reader's position in a snapshot. These objects
have separate identifiers and lifetimes. In particular, a reservation does
not become a snapshot merely because a client retains its identifier.

Every request carries `Authorization: Bearer <workspace-token>` and
`X-Atlas-Workspace`. The token must belong to the named workspace. A valid
identifier from another workspace is indistinguishable from an unknown
identifier to that caller. The service never treats an identifier's prefix as
proof of authorization.

Requests use UTF-8 JSON unless an endpoint explicitly describes query
parameters. Responses use JSON and include `request_ref`, an opaque diagnostic
reference. A client may include that reference in a support account, but
must not send its bearer token or assume that a request reference authorizes
access to an archive object.

| Contract property | Value |
|---|---|
| Maximum decoded JSON request body | 256 KiB |
| Default list page size | 40 records |
| Maximum list page size | 120 records |
| Mutation idempotency window | 12 minutes |
| Workspace request allowance | 180 requests per minute |

One KiB means 1,024 bytes. Limits apply to the whole decoded body, including
field names and punctuation. A request exceeding its body limit receives
`AT_BODY_LIMIT` and is not partially processed. List pagination and mutation
idempotency are independent mechanisms: a continuation token cannot be used
as an idempotency key.

Clients should use endpoint-specific response fields rather than infer state
from HTTP success alone. A successful reservation proves capacity was held.
A successful seal proves a snapshot was made immutable. Neither response
proves that an operator has reviewed its contents or accepted a downstream
release. The reference deliberately distinguishes those boundaries.

<!-- pagebreak -->

## POST /v1/palimpsest-reservations

This endpoint reserves preparation capacity for an archive collection.
Its unusual name is part of the exact route; replacing it with an ordinary
`reservations` path is not supported. A successful request returns status
201 with `reservation_id`, `expires_at`, and the accepted `slot_count`.

| Parameter | Location | Required | Rule |
|---|---|---|---|
| collection_key | JSON body | Yes | Nonempty collection reference |
| slot_count | JSON body | Yes | Integer from 1 through 24 |
| hold_seconds | JSON body | No | Integer from 60 through 900; default 300 |
| reviewer_alias | JSON body | No | Display label, not authorization |
| Idempotency-Key | Header | Yes | Stable key for this delivery attempt |

```http
POST /v1/palimpsest-reservations
X-Atlas-Workspace: ws_saffron
Idempotency-Key: reserve-ember-01
Content-Type: application/json
```

```json
{
  "collection_key": "collection_ember",
  "slot_count": 4,
  "hold_seconds": 600,
  "reviewer_alias": "review-desk-b"
}
```

A reservation expires according to service-side time. Changing a local clock
or repeating an identical request does not extend its original `expires_at`.
The client should read that returned value instead of calculating a new
deadline from the time it received a retry response. A delayed network
response can arrive after much of the hold has already elapsed.

Reservation creation checks collection visibility before assigning slots.
If the collection is inaccessible, the service returns `AT_NOT_FOUND`.
If it is visible but there is insufficient capacity for the requested
slots, the service returns `AT_NO_CAPACITY`. It does not reserve fewer slots
and report an apparent success. The client may choose a smaller request
later, but that is a distinct attempt with its own delivery identity.

The optional reviewer alias helps a person recognize the intended desk.
It is not a user identifier and cannot grant review permission. Clients
must not place tokens or private contact details in that label. The service
returns it as supplied for display and does not guarantee that labels
are unique within a collection.

An expired reservation cannot be revived through this endpoint by reusing
the same identifier. A new successful reservation receives a new identifier.
Clients that need to distinguish an unsuccessful request from a lost
response should follow the idempotency rules later in this reference rather
than repeatedly creating new capacity claims.

<!-- pagebreak -->

## POST /v1/umbra-snapshots/{snapshot_id}/seal

Sealing makes an existing draft snapshot immutable. The request identifies
the draft through the path and identifies its expected revision in the
body. The service will not seal a draft merely because a client previously
read it; the revision check protects against intervening changes.

| Parameter | Location | Required | Rule |
|---|---|---|---|
| snapshot_id | Path | Yes | Identifier of a visible draft snapshot |
| expected_revision | JSON body | Yes | Positive integer matching the current revision |
| reservation_id | JSON body | Yes | Unexpired reservation for the same collection |
| seal_note | JSON body | No | Human-readable explanation |
| Idempotency-Key | Header | Yes | Mutation delivery key |

```http
POST /v1/umbra-snapshots/snp_ember_07/seal
Idempotency-Key: seal-ember-07
```

```json
{
  "expected_revision": 3,
  "reservation_id": "res_saffron_12",
  "seal_note": "Prepared for the afternoon review"
}
```

A successful seal returns status 200 with `state` equal to `sealed` and
a `sealed_revision`. Subsequent edits to that snapshot are rejected.
The archive objects referenced by a sealed snapshot are addressed through
their captured revisions, so later catalog edits do not silently rewrite
the sealed record.

If the expected revision differs, the service returns status 409 and
`AT_REVISION_MISMATCH`. The client rereads the draft and decides whether
the new content is still suitable for sealing. It must not automatically
substitute the latest revision without checking what changed. That would
turn a concurrency safeguard into an unexplained acceptance of new content.

The reservation must belong to the snapshot's collection. A visible
reservation for a different collection is not a valid substitute even
when it has enough slots. An expired reservation produces `AT_HOLD_EXPIRED`.
No snapshot is partly sealed when a validation rule fails.

Repeating the same successful mutation with its original live idempotency
key returns the original seal result. A different key sent after the
snapshot is already sealed receives `AT_ALREADY_SEALED`. Clients should
not treat those two outcomes as evidence that two snapshots were created;
both concern the same object, but they arise through different request
histories.

<!-- pagebreak -->

## POST /v1/vesper-cursors:advance

A Vesper cursor tracks a reviewer's progress inside one sealed snapshot.
The colon in the route is intentional. This endpoint advances a cursor
only when the client's supplied previous position matches the stored
position. It cannot move a cursor to another snapshot.

| Parameter | Location | Required | Rule |
|---|---|---|---|
| cursor_id | JSON body | Yes | Existing cursor in the current workspace |
| from_ordinal | JSON body | Yes | Integer equal to the stored current position |
| step_count | JSON body | No | Integer from 1 through 50; default 1 |
| stop_at_end | JSON body | No | Boolean; default true |
| Idempotency-Key | Header | Yes | Mutation delivery key |

```json
{
  "cursor_id": "cur_vesper_18",
  "from_ordinal": 8,
  "step_count": 3,
  "stop_at_end": true
}
```

For a cursor at ordinal 8, the example advances to ordinal 11 if at
least that many records exist. Ordinals are zero-based positions within
the sealed snapshot, not global archive identifiers. A client must not
compare ordinal 11 from one snapshot with ordinal 11 from another and
conclude they identify the same archive object.

With `stop_at_end` true, an advance beyond the final record stops at the
final record and returns `at_end: true`. With it false, the same attempt
returns `AT_CURSOR_BOUNDARY` without changing the position. The response's
`new_ordinal` is authoritative; the client should not assume that every
successful call moved by the requested count.

A stale `from_ordinal` returns status 409 and `AT_CURSOR_STALE`. This
commonly indicates another accepted advance or a retried request with
a new delivery identity. The client rereads the cursor state instead
of sending larger steps to compensate. Guessing a new position can skip
review work without anyone noticing.

Cursor progress does not record approval of the snapshot. A reviewer
may advance while inspecting material and still withhold release.
This endpoint intentionally contains no `approved` parameter. Systems
that need a release decision must store that decision through a
separate contract rather than treating an end-of-cursor flag as approval.

<!-- pagebreak -->

## GET /v1/ochre-digests/{digest_id}

An Ochre digest describes the captured content of a sealed snapshot.
It is a descriptive record, not a bearer credential. Knowing a digest
identifier does not grant access to the associated snapshot or its
archive objects. Workspace authorization is checked for every read.

| Parameter | Location | Required | Rule |
|---|---|---|---|
| digest_id | Path | Yes | Digest identifier |
| include_members | Query | No | Boolean; default false |
| member_limit | Query | No | Integer from 1 through 120; default 40 |
| continuation | Query | No | Opaque token from the previous digest response |

```http
GET /v1/ochre-digests/dig_ochre_04?include_members=true&member_limit=20
X-Atlas-Workspace: ws_saffron
```

The response includes `digest_id`, `snapshot_id`, `algorithm`, and
`content_digest`. For the mosaic-1 contract, `algorithm` is `sha256`.
When members are requested, the response also includes their captured
object references and a continuation token if another page is available.
The digest is calculated over the service's sealed representation, not
over a client's screen rendering.

Continuation tokens are bound to the digest and requested member view.
A token returned for one digest cannot paginate another digest.
Changing `member_limit` is allowed, but changing `include_members`
while reusing a token produces `AT_PAGE_CONTEXT`. A client can restart
the read without a token if it wants a different view.

With `include_members` false, supplying `member_limit` does not cause
members to appear. It only supplies a limit that would matter if the
member view were requested. Clients should inspect the actual response
fields rather than infer that a nonempty query string implies a member
list. This distinction avoids accidentally treating a summary as a
complete inventory.

The service does not define an endpoint that reverses a content digest
into source objects. A digest can help compare known artifacts, but
it is not a compressed copy of the archive. This reference also makes
no promise that two differently ordered client presentations will
produce the same display-level checksum outside the service.

<!-- pagebreak -->

## POST /v1/quartz-leases/{lease_id}:renew

A Quartz lease grants a worker temporary authority to prepare a
particular reservation. Renewal extends an existing active lease.
It does not create a reservation, revive an expired reservation, or
allow a worker to switch the collection covered by the original grant.

| Parameter | Location | Required | Rule |
|---|---|---|---|
| lease_id | Path | Yes | Existing active lease |
| expected_epoch | JSON body | Yes | Integer matching the current lease epoch |
| extend_seconds | JSON body | Yes | Integer from 30 through 180 |
| Idempotency-Key | Header | Yes | Mutation delivery key |

```http
POST /v1/quartz-leases/lease_quartz_09:renew
Idempotency-Key: renew-quartz-09-a
```

```json
{
  "expected_epoch": 6,
  "extend_seconds": 90
}
```

The response includes a new `lease_epoch` and an authoritative
`expires_at`. A renewal cannot extend beyond the reservation's own
expiration. If the requested extension would cross that boundary,
the service returns `AT_LEASE_HORIZON` without changing the lease.
It does not silently shorten the extension.

A stale epoch returns `AT_EPOCH_STALE`. The caller rereads the lease
before making another decision. Epochs are service-assigned fencing
values, not wall-clock timestamps. Workers compare them for equality
where the contract requires it; they do not translate an epoch into
a duration or use another lease's epoch to authorize their work.

The worker should stop preparing content after it loses authority.
A delayed success response does not restore an authority window that
has already expired. This is why the returned deadline must be
interpreted using service state rather than a fresh countdown started
when the response reaches the worker.

Renewal is not a heartbeat that can run indefinitely without review.
The reservation horizon remains the outer bound. A workflow needing
more time must obtain a new reservation through the appropriate
creation process and explicitly transfer any unfinished work according
to its own procedure. This reference does not define automatic
reservation transfer.

<!-- pagebreak -->

## GET /v1/zygon-probes

Zygon probes expose a narrow diagnostic view of archive-preparation
progress. They report observed states rather than issue instructions
to workers. Reading a probe does not renew a reservation or lease.
The endpoint is suitable for a status screen that must distinguish
waiting, preparing, and sealed work without receiving full archive
contents.

| Parameter | Location | Required | Rule |
|---|---|---|---|
| collection_key | Query | Yes | Visible collection reference |
| state | Query | No | One of waiting, preparing, sealed |
| limit | Query | No | Integer from 1 through 120; default 40 |
| continuation | Query | No | Opaque continuation token |

```http
GET /v1/zygon-probes?collection_key=collection_ember&state=preparing&limit=15
```

Each result includes a probe identifier, its observed state, and
`observed_at`. The response is a diagnostic snapshot, so a later
mutation may already have changed the underlying object. Clients
must not use probe ordering as a command queue or assume that the
first result is the next object a worker must process.

The optional state filter applies before pagination. A continuation
token is bound to the collection and state filter used to obtain it.
Changing either while retaining that token returns `AT_PAGE_CONTEXT`.
A new query without a continuation token begins a new diagnostic
view and may observe different service state.

Probe responses do not include bearer tokens, original archive
content, or reviewer decisions. Absence from one page is not
evidence that a reservation never existed; the record may appear on
another page or fail the selected filter. A client claiming complete
coverage must follow continuation tokens until none remains.

## Idempotency and errors

For mutation endpoints, the same key, route, workspace, and identical
body bytes return the original result within 12 minutes. Changing
any of that request identity while reusing a live key returns
status 409 and `AT_IDEMPOTENCY_REUSED`. The byte comparison does
not canonicalize JSON, so clients must retain the original body
for a delivery retry.

The error envelope contains `code`, `message`, and `request_ref`.
Clients branch on `code`; exact human-readable messages may change.
Unknown optional response fields should be preserved or ignored,
not treated as proof that the whole response is invalid. Unknown
request fields, however, are rejected as `AT_UNKNOWN_FIELD`.

The reference supplies no commercial pricing, uptime percentage,
support telephone number, or guarantee about review completion.
Those missing commitments cannot be inferred from request allowances
or successful diagnostic reads. A caller asking for them needs
another source, not an invented value based on a plausible API design.

<!-- pagebreak -->

## Worked preparation sequence

A client preparing collection_ember first requests a reservation for the
number of slots it intends to use. It stores the returned reservation
identifier and expiration separately from the client-side description of
the work. If the response is lost, it repeats that creation request with
the original delivery key and unchanged bytes. It does not immediately
create a second reservation with a fresh key.

The client then inspects its draft snapshot and records the revision it
actually reviewed. It submits that revision and the compatible reservation
to the seal endpoint. If another editor changed the draft, the client
receives a revision mismatch and returns to inspection. The correct
recovery is a new human or application decision about the changed content,
not a loop that increments the expected revision until the request succeeds.

After a successful seal, a reader can inspect the associated Ochre digest.
It requests members explicitly when it needs an inventory rather than a
summary. If the inventory spans several pages, it follows each continuation
token using the same digest and member view. The reader records the sealed
snapshot identifier alongside the digest so later operators know which
immutable record was compared.

A review cursor advances independently of the digest read. Two readers can
inspect the same snapshot without sharing the same progress position.
The application must retain each cursor's identifier and current ordinal.
Copying a position from another reader can produce a stale-position error
or misrepresent what this reviewer has actually inspected. Reaching the end
does not approve the snapshot for release.

Diagnostic screens may poll Zygon probes while this sequence runs. Those
results explain observed service progress, but they do not replace the
specific mutation responses or final object reads. A screen showing
preparing work has not established that a seal request failed; it may be
showing an older observation or another reservation in the collection.

### Distinguishing failure from an uncertain response

A received error envelope is a known service response. A broken connection
before a response arrives is an uncertain delivery result. The client must
not treat those two situations as interchangeable. Where the idempotency
window still applies, it can repeat the exact original mutation to recover
the original result without creating a new request identity.

When the window has elapsed, this contract does not promise safe replay.
The caller first inspects the relevant object and determines whether the
intended change is already present. If the result cannot be established,
the application records the uncertainty for an operator rather than hiding
it behind an endless stream of fresh keys.

## Parameter boundary checks

JSON integer parameters accept mathematical integers represented without a
fractional component. The values `1.5`, `"4"`, and `true` are not accepted
as integer substitutes. Missing optional parameters use their documented
defaults; explicitly supplying `null` is not equivalent to omission and
receives `AT_PARAMETER_INVALID` unless a parameter explicitly allows null.

Boolean query parameters use the literal strings `true` and `false`.
The service does not accept `yes`, `on`, or an empty value as a boolean.
A repeated query parameter receives `AT_PARAMETER_INVALID` rather than
silently choosing its first or last appearance. This rule lets clients
diagnose a malformed URL instead of relying on parser-specific behavior.

| Example condition | Result |
|---|---|
| slot_count is 24 | Within the reservation count boundary |
| slot_count is 25 | AT_PARAMETER_INVALID |
| hold_seconds is omitted | Use the documented 300-second default |
| step_count is 0 | AT_PARAMETER_INVALID |
| extend_seconds is 180 | Within the renewal parameter boundary; the reservation horizon still applies |
| member_limit is 121 | AT_PARAMETER_INVALID |

A value inside its parameter range can still fail another rule. For
example, a 180-second renewal request can be well formed and yet exceed
the reservation's remaining horizon. The service then returns the
horizon-specific error rather than claiming that the numeric parameter
itself lies outside the allowed range. Clients should retain that
distinction in their diagnostic displays.

## Error response examples

```json
{
  "code": "AT_REVISION_MISMATCH",
  "message": "Read the current draft before deciding whether to seal.",
  "request_ref": "req_ochre_29"
}
```

The example message explains a useful next step, but its exact wording is
not a stable machine contract. The code and the endpoint context identify
the condition. The request reference is diagnostic and must not be reused
as a snapshot identifier or an authorization token.

| Error code | HTTP status | Caller interpretation |
|---|---|---|
| AT_PARAMETER_INVALID | 400 | A supplied parameter violates its declared shape or boundary |
| AT_UNKNOWN_FIELD | 400 | The request includes an unsupported field |
| AT_NOT_FOUND | 404 | The caller cannot access the named object |
| AT_REVISION_MISMATCH | 409 | The inspected draft revision is stale |
| AT_CURSOR_STALE | 409 | Cursor progress differs from the supplied previous position |
| AT_EPOCH_STALE | 409 | The lease epoch no longer matches |
| AT_IDEMPOTENCY_REUSED | 409 | A live delivery key identifies a different request |
| AT_BODY_LIMIT | 413 | The decoded request body is too large |

Clients log an error's code and request reference without logging bearer
tokens. A support account may describe which route and parameter failed,
but should not paste complete archive content merely to show that an
error occurred. The diagnostic contract is intentionally small so
operators can investigate request handling without receiving every
document held by a workspace.
