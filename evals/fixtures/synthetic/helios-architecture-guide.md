---
synthetic: true
doc_id: SYN-04
version: "1.0"
---
FICTIONAL DOCUMENT - not real-world information

# Helios Assembly architecture guide

## Purpose and system boundary

Helios Assembly is an invented service that combines small laboratory
fragments into a reviewable package. The fictional Fern Workshop uses it
to prepare demonstration material before an operator decides whether to
release that material. All limits, roles, components, and incidents
described here are invented. This document does not describe chotuBot
or prescribe an architecture for any real production service.

The service's central promise is narrow: every accepted assembly has a
durable identity and a visible outcome. Acceptance is not completion.
Completion is not operator approval. Keeping those boundaries separate
allows an operator to explain why a package is still waiting without
pretending that a successful network request has finished all work.

An assembly is identified by a workspace and an `assembly_ref`. References
are unique only inside their workspace. A fragment is an input object
named in the accepted envelope. A package is the immutable output of a
successful assembly. The service does not infer workspace membership from
the spelling of any reference; it checks the caller's authority and the
stored workspace together.

Seven runtime components appear below: Intake Gate, Admission Journal,
Lease Dispatcher, Materializer, Result Ledger, Reconciliation Worker, and
Operator Console. Each owns one responsibility. No component may bypass
another component's authority by copying a convenient status field.
In particular, the console's read view is not a second command journal,
and the dispatch queue is not the durable record of acceptance.

## State and authority model

The ordinary assembly states are `accepted`, `leased`, `assembling`, and
`ready`. An assembly can also become `held` when a condition requires
operator attention. Cancellation is permitted from `accepted` or `leased`;
an `assembling` request must reach an outcome before a new decision.
A `ready` package is immutable and cannot be changed by cancelling its
old submission.

The Admission Journal serializes state transitions. A queue message may
suggest that work is available, but it cannot grant authority to perform
that work. Workers obtain a current lease epoch through the journal.
An epoch is a fencing value, not a time measurement. When a new epoch is
issued, an older worker cannot commit a result merely because its process
is still running.

Workspace isolation applies to reads, commands, queues, and stored
artifacts. A package lookup naming another workspace returns the same
not-found response as an unknown package. Operators investigating a
failure must therefore include the workspace in their account; a bare
assembly reference is not enough to identify the intended record.

The service uses service-side timestamps for lease deadlines and command
ordering. Client timestamps remain descriptive input. An old fragment's
capture date does not extend a lease or change the order in which two
commands were committed. Every transition records the previous state,
new state, command reference, and responsible service identity.

## Runtime components

### Intake Gate

#### Contract

The Intake Gate validates submitted envelopes and authenticates workspace
commands. Its owner is the Boundary Services group. The request limit is
80 fragment references and 256 KiB of decoded JSON per envelope. A
request exceeding either limit is rejected in full. The gate does not
silently accept a shorter list, and it does not treat a compressed body
size as the decoded-body size.

Every submission includes `assembly_ref`, `fragment_refs`, and a delivery
key. Fragment references are an ordered list because package layout
preserves that order. The gate validates the list's shape before asking
the Admission Journal to accept it. It does not download fragment
content or decide whether the final package will satisfy an operator's
review criteria.

##### Delivery identity

For 20 minutes, repeating the same workspace, route, delivery key,
and identical body bytes returns the original acceptance result.
Reusing a live key with different bytes produces `HL_KEY_REUSED`.
The gate does not canonicalize JSON for that comparison. Clients
must retain their original request body if they want reliable recovery
after an uncertain network response.

The gate returns status 202 only after the journal confirms durable
acceptance. If the network fails before a response reaches the client,
the client must not infer rejection. Conversely, a request that never
reached the journal must not be described as accepted simply because
the gate had already validated its fields.

#### Handoff and observations

The handoff record contains the workspace, assembly reference, exact
envelope digest, and delivery identity. It contains no fragment bytes.
The digest allows later components to check that they are processing
the accepted envelope rather than a nearly identical replacement.
The gate waits for the journal result instead of assigning an
independent acceptance sequence.

The boundary dashboard distinguishes validation rejection, authorization
rejection, and uncertain handoff. An uncertain handoff is not folded
into a generic failure count because the correct client recovery
depends on whether the journal may already contain the command.
Support accounts name the workspace and delivery key but never include
the caller's credential.

#### Failure modes

An unavailable journal prevents new acceptance. The gate returns
`HL_ADMISSION_UNAVAILABLE` and must not enqueue unrecorded work as a
temporary shortcut. A saturated validation process may reject a
request before any journal attempt; its diagnostic account explicitly
identifies that boundary rather than suggesting the assembly is waiting.

A lost journal response creates uncertainty at the gate. Recovery
queries the delivery identity before considering a repeat append.
The system must not generate a new identity merely to make a retry
look successful. A repeated body under a fresh key can be a distinct
request and therefore cannot safely stand in for recovery of the
original attempt.

##### Recovery check

Boundary Services tests recovery by interrupting a response after
durable append and retrying the exact request. The expected result
is the original acceptance reference, not a second accepted assembly.
The check also changes one body byte to establish that a live
identity conflict remains visible. A simple successful submission
does not exercise either failure boundary.

#### Change discipline

Adding a validation rule requires an account of which previously
accepted envelopes would now be rejected. The gate must not apply
new validation retroactively to rewrite a journaled envelope.
Old accepted work retains its original identity and content; a
subsequent correction is a new explicit command, not an invisible
edit made while retrying.

The owner reviews request examples without embedding real laboratory
data. A field that looks descriptive may still affect byte identity,
so examples must not imply that a client can regenerate an equivalent
body freely during a live retry window.

### Admission Journal

#### Contract

The Admission Journal is the durable authority for accepted envelopes,
state transitions, and lease epochs. Its owner is the Record Integrity
group. A successful append writes the command and its resulting state
in one transaction. A record describing acceptance without the envelope
needed to process it is an integrity failure, not a normal queued state.

The journal assigns a monotonically increasing sequence inside each
workspace. Sequences from different workspaces are not comparable.
The sequence supports ordered observation and audit; it is not a
customer credential or a wall-clock timestamp. A client must not
guess another assembly's visibility by increasing a sequence number.

##### Atomic append boundary

An acceptance append stores the immutable envelope, its digest,
delivery identity, assembly reference, and initial state together.
The journal confirms acceptance only after that boundary commits.
The gate's earlier validation does not permit an empty placeholder
record to be committed with the promise of filling the envelope later.

The journal rejects a conflicting assembly reference in the same
workspace as `HL_REFERENCE_CONFLICT`. It can still return an earlier
result for an exact delivery retry. Those outcomes are different:
a duplicate delivery recovers an existing command, while a conflicting
new command attempts to reuse an existing assembly identity.

#### Handoff and observations

A committed acceptance creates an outbox entry in the same transaction.
An outbox publisher subsequently announces available work to the Lease
Dispatcher. Publishing can lag without invalidating durable acceptance.
The journal retains the outbox entry until publication is acknowledged,
so a short queue outage does not require guessing which commands
should be re-created.

The outbox event contains a pointer to the journaled assembly and
its workspace. It does not carry an alternative editable envelope.
A consumer rereads the journal before obtaining authority. That
extra boundary prevents a stale queue message from becoming a
second, inconsistent source of truth.

The journal dashboard shows append latency, unacknowledged outbox
age, and rejected transition counts separately. High outbox age
means accepted work is waiting to be announced; it is not evidence
that the original acceptance should be erased. Rejected transitions
can indicate normal fencing of stale workers as well as a defect.

#### Failure modes

A failed transaction leaves neither acceptance nor its outbox event
committed. A client retry must therefore resolve delivery identity
through the journal rather than assume that a half-written envelope
exists. Operators must not repair an absent command by inserting
an outbox pointer without an accepted envelope.

An unavailable outbox publisher allows acceptance to continue while
the configured admission guard permits the backlog. The guard closes
new admission when the oldest unpublished outbox entry exceeds
8 minutes. Closing admission protects the waiting work from an
unbounded backlog; it does not delete or cancel commands already
accepted.

##### Recovery check

Record Integrity verifies that restarting the publisher after a
queue outage announces every retained outbox entry. The dispatcher
must tolerate duplicate announcements because acknowledgment can
be lost after a successful publish. A test that checks only the
number of queue messages would miss whether all committed commands
remain discoverable in the journal.

#### Change discipline

Journal migrations preserve old command bodies and their digests.
New derived fields can be populated from an accepted envelope,
but a migration must not claim that a changed envelope was the
one originally submitted. Repair records identify the affected
workspace, assembly, observation, and authorizing command.

An operational export includes journal sequence and state history.
It excludes credentials and private fragment content. Reviewers
check that exports preserve unsuccessful transitions as diagnostic
events without presenting them as state changes that actually
committed.

### Lease Dispatcher

#### Contract

The Lease Dispatcher finds accepted work and grants short-lived
worker authority through the journal. Its owner is the Flow Control
group. A lease lasts 45 seconds, and the active worker sends a
heartbeat every 15 seconds. After two missed heartbeat acknowledgments,
the worker stops beginning new artifact operations.

A queue message is a wake-up hint, not a lease. The dispatcher
checks the current journal state before requesting authority.
Duplicate queue messages for an already leased or completed
assembly do not create a second grant. A cancellation committed
before the lease request also prevents a new grant.

##### Epoch authority

Each new lease receives a higher epoch for that assembly. The
worker must include the epoch when it requests an `assembling`
transition or commits a completion. The journal rejects an old
epoch even if the old process still has a local file or a
recently buffered network response.

Epochs are scoped to an assembly, not a global priority ordering.
A larger epoch on one assembly gives no authority over another.
The worker also carries the workspace in each operation, because
an assembly reference alone is not globally unique.

#### Handoff and observations

The dispatcher gives the Materializer the accepted envelope pointer,
workspace, assembly reference, lease epoch, and deadline. It does
not rewrite fragment order or normalize accepted content. The
Materializer rereads the envelope digest before assembly rather
than trusting an old queue payload.

The dispatcher records grant attempts and reasons for rejection.
Normal rejection reasons include an already active grant, a
committed cancellation, or a state no longer eligible for leasing.
These reasons are retained separately from journal unavailability,
because one is a valid authority decision and the other is an
inability to obtain a decision.

Fairness is evaluated inside a workspace before applying the
shared worker allocation. The service makes no guarantee that
sequences from unrelated workspaces will be served in numeric
order. A dashboard presenting such an order would create a
promise absent from the journal model.

#### Failure modes

A worker that cannot confirm renewal must stop starting new
artifact operations after the missed-heartbeat threshold. It may
retain diagnostic files, but possession of those files does not
extend authority. The dispatcher eventually makes expired work
eligible for another grant through a journal transition.

A delayed heartbeat response can arrive after a newer epoch
has been issued. The old worker does not regain authority merely
because it sees a success from an earlier request. All subsequent
commits still require the current epoch. This protects against
two processes completing the same assembly in different histories.

##### Recovery check

Flow Control pauses one worker long enough for a replacement
grant, then resumes the original worker. The expected outcome
is that the replacement can proceed and the old epoch cannot
commit. Counting two running processes is not the failure;
accepting two authoritative completions would be.

The check also restarts the dispatcher with duplicate queue
announcements. The recorded assembly must have one current
grant, with rejected attempts visible in diagnostics. Suppressing
all duplicate messages before the test would hide the authority
boundary the check is meant to exercise.

#### Change discipline

Heartbeat periods and lease duration are changed together only
through an explicit contract review. A deployment must not mix
time units or allow one worker to interpret a deadline differently
from the journal. New defaults do not retroactively extend a
lease already recorded with an earlier deadline.

The group reviews oldest waiting age alongside grant throughput.
A high grant count can conceal an assembly that is repeatedly
leased without progressing. Operators need its transition history
to distinguish useful retries from a loop that merely produces
activity.

### Materializer

#### Contract

The Materializer fetches accepted fragments and builds a candidate
package. Its owner is the Assembly Runtime group. It preserves
the accepted fragment order and records the digest of each
retrieved fragment. It cannot substitute a similarly named fragment
when the specified object is missing.

The Materializer requests the `assembling` transition before
creating a candidate package. That request includes its current
lease epoch. Local preparation files do not prove the transition
succeeded, and a worker that lacks current authority cannot
continue merely because it has already done expensive work.

##### Candidate artifact boundary

Each attempt writes to a path containing the workspace,
assembly reference, and lease epoch. A worker never writes
directly over another attempt's candidate. The attempt remains
unpublished until its content digest and completion record are
accepted by the Result Ledger through the journal.

The candidate contains the assembled content and a manifest
of ordered fragment references with their digests. That manifest
lets an operator explain what actually entered the package.
It does not automatically certify that a fragment's scientific
interpretation or an operator's release decision is correct.

#### Handoff and observations

The completion request contains the candidate location, package
digest, ordered fragment-manifest digest, workspace, assembly
reference, and lease epoch. The Materializer retains the
candidate until it can determine the completion outcome.
An uncertain response is investigated through the journal;
it is not resolved by uploading another candidate under an
unrelated assembly reference.

The runtime reports fetch time, assembly time, and completion
handoff time separately. A slow completion handoff must not
be described as a fragment-fetch problem just because both
contribute to end-to-end delay. The distinction tells the
operator which owner can inspect the relevant boundary.

Content previews are diagnostic aids. A preview can be
generated before completion and therefore cannot prove the
package is ready. The console labels such previews as
candidate material and must not offer them through the
same action as a ready immutable package.

#### Failure modes

An inaccessible required fragment places the assembly in
`held` with reason `HL_FRAGMENT_UNAVAILABLE`. The worker
records the exact reference it could not read. It does not
skip the fragment, reorder the remaining list, or borrow
an object from a different workspace to make the package
look complete.

A lost lease prevents publication even when the candidate
file is complete. The stale attempt remains uncommitted,
and the Reconciliation Worker later classifies its files
according to their journal references. Deleting evidence
immediately on every uncertain completion would make that
classification harder and could remove a committed artifact.

##### Recovery check

Assembly Runtime tests a missing middle fragment, not just
an absent first fragment. The expected result is a held
assembly with no ready package. The test verifies both
the diagnostic reference and the absence of a silently
shortened output.

A second check interrupts the worker after it writes the
candidate but before it receives a completion result.
Recovery must discover whether that candidate was committed.
Re-running the entire process without examining the
completion record would not establish correct handling
of the uncertain boundary.

#### Change discipline

Changes to package layout receive a new layout revision.
Previously ready packages remain immutable and retain
their original fragment manifests. A new rendering
preference cannot silently rewrite an old package
while leaving its earlier digest in the ledger.

The owner compares outputs by accepted fragment order
and content digests, not by whether two previews look
similar at a glance. Review examples include distinct
fragments with similar display names so a name-based
substitution cannot pass unnoticed.

### Result Ledger

#### Contract

The Result Ledger records ready package references and
their verified digests. Its owner is the Artifact Assurance
group. It accepts a completion only when the journal
confirms the worker's current epoch and the candidate
artifact can be read and checked.

The ledger does not accept a location string alone
as proof of a package. A missing object, a digest
mismatch, or a stale epoch leaves the assembly
without a ready transition. A completion request
therefore has an observable validation boundary
separate from the earlier candidate write.

##### Publication boundary

A successful completion atomically records the package
reference, content digest, fragment-manifest digest,
and `ready` state. The console can expose the package
only after observing that committed result. It must
not turn a storage listing into an independent
publication feed.

Repeated delivery of the same valid completion
returns the existing result. A different candidate
for an already ready assembly produces
`HL_RESULT_CONFLICT`. The ledger never selects
whichever artifact was uploaded most recently.
Ready packages are immutable within their assembly
identity.

#### Handoff and observations

The ledger publishes a result-view update after
the ready transition commits. That update carries
the journal sequence so the console can compare
its read view with the authoritative state.
The update is recoverable from the journal;
losing a notification does not require reassembling
the package.

Artifact Assurance monitors completion validation
failures separately from view-publication lag.
Digest mismatches require investigation of content
or identity. A delayed view update may instead
mean the console has not caught up with an
already valid result. Combining those conditions
under a single "package failed" label would
mislead operators.

The ledger exposes the content digest to authorized
readers so they can compare a downloaded artifact.
The digest is descriptive, not a password.
Knowing it does not grant access to the package
or reveal the workspace's other artifacts.

#### Failure modes

A digest mismatch produces `HL_DIGEST_MISMATCH`
and prevents publication. The candidate remains
available for the authorized investigation path.
The ledger must not recalculate an expected
digest from whatever file happens to exist
and then claim the original completion was valid.

If publication commits but the worker loses
the response, a retry resolves to the existing
ready result. The worker must not delete its
candidate before checking whether that location
is now the committed package. A local impression
that a request timed out cannot override the
journal's durable transition.

##### Recovery check

Artifact Assurance changes a candidate after its
digest has been calculated and confirms that
the ledger refuses publication. The check
must inspect the final state as well as
the returned error, because an error message
would be insufficient if a ready record
had nevertheless committed.

The group also interrupts a completion response
after commit. A replay must return the
same ready package rather than a conflict
or a new result. This check protects
the distinction between a duplicate delivery
and an attempt to replace immutable content.

#### Change discipline

Ledger schema changes preserve the meaning
of an existing package digest. A change
to how new packages are represented
does not authorize recalculating old records
as if their content had always used
the new representation.

Exports identify the package, assembly,
workspace, and journal sequence together.
A list of artifact paths without those
relationships is not an adequate audit
export, even if every referenced file
is still readable.

### Reconciliation Worker

#### Contract

The Reconciliation Worker finds disagreements
between durable journal state, queue hints,
and artifact storage. Its owner is the
Continuity Operations group. It begins
a reconciliation cycle every 90 seconds.
The cycle interval is an observation
cadence, not a promise that every
problem will be repaired within that time.

Reconciliation works from journal records,
not from a storage-directory listing alone.
It checks accepted work lacking a current
announcement, expired grants, candidate
artifacts without committed results, and
ready results whose artifact checks fail.
Each condition requires a different response.

##### Repair authority

The worker may republish a missing
work hint and request an eligible
lease-expiration transition. It may not
invent an accepted envelope or mark
a candidate ready without completion
validation. Convenience is not a
reason to bypass another component's
authority boundary.

Deletion of an uncommitted candidate
requires two observations at least
10 minutes apart and confirmation
that no journal result references it.
An artifact younger than that
evidence window is retained even
if a storage listing makes it
look orphaned.

#### Handoff and observations

Every repair attempt records the
workspace, assembly reference, observed
condition, journal sequence, and
proposed action. The next cycle
can therefore distinguish a repeated
observation from a repair that
was attempted and rejected.

The operator-facing reconciliation view
shows retained candidates separately
from proven unreferenced candidates.
The absence of a ready record
at one moment does not prove
that a completion cannot still
commit. The evidence window and
reference check protect that
uncertain boundary.

Continuity Operations monitors the
oldest unresolved disagreement rather
than only the number repaired
per cycle. Repeatedly fixing easy
queue hints can produce an
impressive activity count while
leaving one missing committed
artifact unresolved.

#### Failure modes

An unreadable artifact referenced
by a ready result is escalated
with reason `HL_READY_ARTIFACT_MISSING`.
The worker does not silently
rebuild a different package
under the original ready record.
That would erase the relationship
between reviewed content and
its recorded digest.

A failed reference query
prevents candidate deletion. The
worker retains the object and
records an incomplete check.
It must not interpret an
unavailable journal as an empty
set of references; absence of
an answer is not evidence
that no reference exists.

##### Recovery check

Continuity Operations simulates
a journal query failure
during an otherwise eligible
cleanup cycle. The candidate
must remain present. A test
that checks only eventual
cleanup would not establish
that uncertain records are
protected at this boundary.

Another check restores the
query and supplies a committed
reference before the second
observation. The candidate must
then be retained as referenced,
not deleted because an earlier
cycle had tentatively called
it an orphan.

#### Change discipline

Repair procedures remain
separate from observations.
Adding a new diagnostic
condition does not automatically
grant a destructive repair
permission. A broader action
requires a named authority
and a clear account of
which evidence permits it.

Cycle reports retain failed
and deferred checks. Hiding
them would turn an apparently
clean reconciliation report
into an account of only
the easy records the worker
was able to inspect.

### Operator Console

#### Contract

The Operator Console presents
assembly progress and accepts
authorized operator commands.
Its owner is the Workshop
Experience group. The read
view may lag the journal
by up to 12 seconds
under the fictional operating
contract. The screen displays
its last observed sequence.

The console distinguishes
accepted work, active assembly,
held work, and ready packages.
It does not replace these
states with a single
optimistic "done" indicator.
An operator should be able
to explain whether a
request was accepted and
whether its package is
actually ready.

##### Command boundary

Cancellation goes through
an authenticated command
to the Admission Journal.
It is not a local
edit to the read view.
Cancellation is allowed
from accepted or leased,
not from assembling or
ready. The journal's
response determines whether
the command took effect.

The console rereads state
after an uncertain command
response. It must not
display a completed cancellation
just because an operator
clicked a button. Likewise,
a stale button remaining
visible does not prove
that the journal will
accept that action.

#### Handoff and observations

Ready-package links come
from committed ledger
results. Candidate previews
are labeled separately
and cannot be downloaded
through the ready-package
action. This distinction
prevents a helpful preview
from becoming an accidental
publication channel.

The console shows a
held reason with its
assembly reference and
workspace. It does not
replace an unknown reason
with a familiar generic
repair instruction. New
reason codes remain
visible so operators
can escalate without
inventing a meaning.

Workshop Experience tests
the screen with similar
assembly references in
different workspaces.
The workspace context
must remain visible
through the details
and command-confirmation
views, not disappear
after the list screen.

#### Failure modes

A delayed result view
produces a stale display,
not permission to alter
the journal. The console
shows the observation age
and offers a fresh
state read. It must
not instruct an operator
to resubmit work merely
because a ready notification
has not appeared yet.

An unauthorized command
is rejected without
changing the read view's
underlying state. The
interface explains that
the action was not
applied. A decorative
success notification
would be misleading
even if the next
refresh eventually restored
the correct status.

##### Recovery check

Workshop Experience holds
back view updates while
allowing a ready transition
to commit. The console
must preserve its stale
indicator and obtain
the authoritative result
when refreshed. The
test does not require
a second assembly.

A separate check issues
cancellation after assembly
has begun. The rejected
command must not become
a locally displayed
cancelled state. This
verifies that screen
optimism cannot overrule
the serialized command
history.

#### Change discipline

New status labels
must retain the
acceptance-versus-completion
distinction. A shorter
label is not an
improvement if operators
can no longer tell
which boundary was
crossed.

The console never
marks a package
approved solely because
it is ready.
Release review belongs
to a separate
human workflow outside
this architecture's
completion contract.

## Worked boundary walkthroughs

### Response lost after durable acceptance

Consider an envelope whose final network response disappears after the journal
transaction commits. The gate's caller sees a connection failure, while the
journal already has an accepted assembly and an outbox event. Those two
observations are compatible. Calling the event a rejected submission would
be an interpretation unsupported by either boundary.

The client retains the original body and delivery key. A retry inside the
20-minute identity window returns the first acceptance result. The outbox may
have been published already or may still be waiting; neither condition requires
a second command. The operator follows the assembly reference returned by the
recovered acceptance rather than creating a new reference for the same intent.

The boundary exercise saves the journal sequence before retrying and compares
it with the recovered result. It also checks that no additional accepted
envelope appeared. This is stronger than observing one successful HTTP
response, because a superficially successful retry could otherwise hide
duplicate accepted work.

### Duplicate announcement during publisher recovery

An outbox publisher can send a hint successfully and then lose the queue's
acknowledgment. On restart it sends the retained entry again. The resulting
duplicate is not proof that the acceptance transaction ran twice. It reflects
uncertainty about delivery of the same announcement.

The dispatcher reads the journal for both hints. If the first read has already
obtained a current grant, the second hint does not authorize another one. If
the assembly is already ready, both hints are stale navigation information.
They may be acknowledged without reopening the immutable package.

The exercise records the assembly's transition history and current epoch
rather than treating a particular queue-message count as correct. Queue
delivery is permitted to repeat, but durable authority is not permitted to
split into two simultaneously valid histories. That distinction lets the
publisher recover conservatively without forcing every consumer to pretend
that messages arrive exactly once.

### Worker resumes after replacement

Suppose a worker pauses after receiving its lease and later resumes after the
journal has issued a replacement epoch. Its local files, accepted envelope,
and original deadline are still useful diagnostic material. None grants the
old process renewed authority to publish.

The resumed worker supplies its original epoch when asking to commit. The
journal rejects that stale authority even if the content happens to match
the replacement worker's candidate. Agreement of content does not remove the
need for one serialized completion boundary. Otherwise an implementation
could appear correct in a friendly test and fail when the two candidates
actually differ.

The exercise deliberately allows the old worker to reach the commit attempt.
Simply terminating every paused process would avoid the race rather than
verify fencing. Reviewers inspect the rejected attempt and the one committed
result together. They do not interpret a rejected stale worker as a failure
of the replacement workflow.

### Candidate exists but completion is uncertain

A Materializer may finish writing a candidate and lose the completion
response. Storage now contains a plausible package, but the worker does
not know whether the Result Ledger accepted it. The correct next step is
a reference check against the journal, not immediate deletion and not
manual publication through the console.

If the candidate is the committed ready artifact, deleting it would damage
a successful result. If no committed reference exists, it remains a candidate
subject to the reconciliation evidence window. A failed reference query
cannot distinguish these possibilities and must leave the artifact intact.

The recovery exercise therefore includes all three outcomes: a committed
reference, a successful query finding no committed reference, and an
unavailable query. The observation that cleanup eventually removed a file
is not sufficient. The reviewer needs to know which evidence authorized
that particular deletion and whether the required waiting interval elapsed.

### Cancellation races with the start of assembly

An operator can request cancellation while a worker is preparing to enter
`assembling`. The console may still display `leased`, especially while its
read view lags. That screen is useful context, but it cannot decide which
command takes effect first.

The journal serializes the cancellation and start commands. If cancellation
commits while the assembly remains eligible, the worker cannot subsequently
start assembly under that cancelled state. If the start transition commits
first, cancellation is rejected because the state is already assembling.
The console shows the actual command outcome rather than claiming both
requests succeeded.

The exercise records both commands and their resulting states. It does not
force the same winner on every run; either ordering is legitimate if it
respects the permitted transitions. The invariant is a consistent durable
history, not a test harness preference for the button click or the worker.
An eventual ready result after rejected cancellation is therefore different
from work continuing after a cancellation that actually committed.

### Ready result reaches a delayed view

The Result Ledger can commit a ready package before the console receives its
view update. An operator looking at the old screen may still see active
assembly. Repeating the original submission is not an appropriate remedy,
because the accepted command and completed result already exist.

A fresh authoritative read identifies the ready result and its digest.
The console can then display the correct state while the ordinary view
publication catches up. The diagnostic account records the last observed
sequence so Workshop Experience can separate a delayed view from a missing
completion.

The exercise delays only publication, not the ready transition itself.
This ensures the test actually reaches the read-view boundary. If both
were delayed together, a later correct screen would not establish whether
the console handled an already committed but not yet displayed result.
The operator still makes any release decision separately from the ready
status, even after the screen catches up.

## Cross-component operating procedures

### An uncertain acceptance

The operator first identifies
the workspace, delivery key,
and exact request body.
Boundary Services checks
the corresponding journal
identity. If acceptance
committed, the existing
assembly remains the
record to follow.
The team does not
create a second assembly
to conceal an uncertain
first response.

If the journal has
no accepted command,
the client may repeat
the original delivery
according to the active
retry contract. An
operator must distinguish
that finding from
a failed query.
An unavailable journal
does not establish
that the original
request never committed.

### A package that looks complete

The presence of a
candidate file establishes
only that some worker
wrote material. The
operator checks the
assembly state, current
epoch, and committed
result before describing
the package as ready.
A readable preview
cannot substitute for
those relationships.

If a ready result
exists, the operator
uses its recorded
digest and location.
If completion is
uncertain, the candidate
is preserved pending
the reference check.
No owner may turn
an unexplained storage
listing into a manual
ready-state patch.

### A disagreement between owners

The incident coordinator
records the observed
boundary before assigning
an investigation. A
late screen can belong
to view publication,
while an uncommitted
package can belong
to completion validation.
Those symptoms look
similar to an operator
but require different
evidence.

Each owner supplies
the sequence, identity,
and outcome from its
boundary. The coordinator
compares them instead
of choosing whichever
component reports the
most recent timestamp.
Client clocks and
cross-workspace sequence
values are not a
global ordering system.

## Verification and change review

### Required boundary exercises

The workshop's release
review includes uncertain
acceptance, duplicate
announcements, stale
worker fencing, missing
fragments, completion
digest mismatch, uncertain
completion, delayed
views, and guarded
candidate cleanup.
The exercises describe
observable outcomes,
not a requirement to
use a particular
internal test framework.

Each exercise records
the accepted envelope,
workspace, assembly
reference, relevant
epoch, and final
journal outcome.
A screenshot alone
is insufficient for
state-authority checks.
The reviewer needs
to see which
transition actually
committed.

### Backward compatibility

Changes retain the
meaning of accepted
envelopes and ready
package digests.
A component may
learn to display
an old record
more clearly, but
it must not
pretend that the
record originally
contained new content.

An incompatible layout
or command contract
receives an explicit
revision. Operators
record which revision
was active during
an exercise. A
mixed deployment must
not rely on
guessing from file
names or process
start times.

## Deliberate limits of this guide

This guide does not
specify commercial
pricing, deployment
regions, a public
uptime commitment,
or a disaster-recovery
restoration deadline.
The component owners
and operating limits
above do not imply
those missing terms.

It also does not
define the human
criteria for approving
a ready package.
Helios can preserve
accepted identity,
build material, and
show its result,
while a reviewer
still decides that
the content should
not be released.
