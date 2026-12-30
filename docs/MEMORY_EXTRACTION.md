# Memory Extraction and Prompt Context

## Status

Implemented. The host Orchestrator has bounded `MemoryEntry`, `MemoryStore`,
`MemoryExtractor`, and `MemoryPromptBuilder` support. `ConversationStateManager`
exposes `memory_summary` and `extracted_memory`, records typed task/context and
trusted Runtime outcome memory, and keeps permitted profile facts in protected
owner-local storage under the [Charter](PROJECT_CHARTER.md) retention rules. Relational Memory extends the same entry with bounded relational
provenance (`relation`, `subject_refs`, `source_person_refs`, `audience_refs`, and
`disclosure_scope`) without adding a SocialGraph or relationship-memory service. Prompt
selection is current-context-conditioned: the latest user turn, open Goal/task context,
discourse focus, or exact trusted Situation subject refs can activate an older relevant
entry ahead of unrelated recent entries. A trusted Host may also supply a local
sentence encoder for [hybrid retrieval](#hybrid-retrieval). Recency remains the fallback. Privacy-aware entries
are mechanically filtered before model projection, and unresolved/private social Memory
fails closed. No `memory` route, separate memory agent, vector database, or retrieval LLM
owns Memory semantics. Raw transcript and non-projectable retained Memory remain bounded
internal state rather than default model context.

An existing personal fact is updated by its attribute and the identified person's scope.
A person's forget or clear applies to that person's records. Original schema-version-1
identifiers survive correction. Managers sharing the local profile reread it under a
lock before writing, so interleaved edits preserve both people's entries.

For a speaker's own fact, the current value and its change history are separate.
The protected record keeps up to eight events under the record's existing
expiry and audience. Each event contains only the operation and the Host
commit time. A correction keeps only the replacement as current content.
A same-attribute write with different text records a replacement of the
stored statement. It does not establish that the person changed their habits
at that instant. A repeated delivery of the same statement adds no event.
Legacy records supply only their last known update. Never reconstruct missing
history. The owner can recall changes to the current fact from the dated
events in the same authorized projection, without disclosing earlier values.

Withdrawal leaves a content-free note with the event times for that speaker.
When confirming the withdrawal, Social Cognition must avoid repeating what
was withdrawn, even if the original value was visible earlier in that turn.
When asked what remains, it can describe the operation and its recorded time.
If the speaker later volunteers a new fact under the same attribute, it has
its own identity.
Its arrival must neither revive the withdrawn value nor change the time of
withdrawal. A late copy of the original delivery cannot rewrite the record
within the conversation. [Conversation state](CONVERSATION_STATE.md)
also excludes affected Goal and dialogue copies from future model inputs.
These rules govern application memory. Retained diagnostic traces are
separate and must be handled as private evidence.

## Principle

Chromie should not treat raw chat history as memory.

Raw user and assistant turns are evidence. Memory is the compact meaning
extracted from that evidence: current goals, constraints, preferences,
corrections, unresolved questions, task state, and useful prior outcomes.

The normal prompt path should therefore be:

```text
raw turns and runtime events
  -> MemoryExtractor
  -> scoped memory entries
  -> MemoryPromptBuilder
  -> compact prompt memory
```

The raw transcript may still be kept in bounded host state, logs, episode
records, and evidence bundles. It should not be injected as the normal prompt
payload for Goal interpretation, planning, or Reflection.

## Ownership

The host Orchestrator owns short-term memory extraction and prompt-context
construction. This keeps microphone, VAD, playback, interruption, conversation
state, and Trusted Capability Runtime coordination in the host boundary.

Soridormi remains the authority for embodied planning, execution, resource
safety, stop/emergency behavior, and hardware commissioning. Memory can help
interpret a request, but it must never authorize physical side effects.

## Memory Scopes

Memory entries carry an explicit **scope**, but scope is not lifetime:

| Scope | What may consume it | Typical lifetime policy | Examples |
|---|---|---|---|
| `turn` | Current request only | Current turn | Input/interpretation context |
| `session` | Current conversation cognition | Conversation boundary **and** a bounded maximum TTL | Current topic, recent correction, local calibration |
| `task` | The bound unfinished task/Goal | Goal/task boundary or explicit expiry | Goal constraints, accepted/revised proposals |
| `preference` | Owner-approved profile consumers | Durable only with policy/consent | Language preference, interaction style |
| `experience` | Reviewed learning/evaluation paths (not implemented as a Memory scope) | Policy-defined; never automatic global cognition | Mistakes, successful fixes, scenario mining |

A local adaptation must have both an applicability scope and an independently bounded
lifetime. A long-running Continuous Mind or active Goal must not make `session` or task
calibration de facto permanent merely because its natural boundary never arrives.
`expires_ms`/retention policy should be reused for this purpose before adding a new
adaptation lifecycle manager.

The first implementation focuses on `session` and `task` memory. The `experience`
scope above is the offline reviewed corpus and is not stored as Memory. Online Reflection
lessons are ephemeral `task` or `session` entries of *kind* `experience` or
`calibration`. The request includes the speaker's turn and can include history.
The Host captures the speaker before result planning and binds recall to
that speaker even when no profile entry was retrieved. An unresolved speaker
yields `unknown`, which blocks prompt access. A change of manager, conversation
or speaker during planning or Reflection discards the pending lesson.
The Host also rechecks [source withdrawal](#short-lived-self-context)
before dispatch and before applying the result. The
[existing expiry limit](#implementation-plan) still applies.

The [primary Reflection result](../agent/app/reflection.py) must include
`actions` and `memory_candidates`. Explicit empty lists allow abstention.
A summary alone cannot request a write. Practice feedback can support a
local lesson with its examples and amendments. Assignment counts or provider
status alone do not teach a convention. A quantity in the finding itself
can be essential. Reflection retains the condition and result together,
including any amendment, even when the enclosing check failed.

For execution outcomes the [Reflection projection](../agent/app/reflection.py)
omits the evaluator clock, Goal maintenance times and internal task handles.
The Host already checked freshness and selected the Goal history. Ordered
snapshots, Goal identity and versions, qualification decisions, provider
times and original provenance remain intact. Within the outcome budget,
validated available observations cited by this opportunity are shown once
with their evidence IDs, next to the learning decision. If grouping would
exceed the budget, the original bounded layout is used. The original
request and evidence records are never edited.

Ordered decoders receive the candidate fields before the actions. The
required fields and validation rules are unchanged. A candidate without
the corresponding action still invalidates the whole proposal. In the
[offline comparison](../HANDOFF.md#current-snapshot) three mixed Mandarin
reports now yield empty proposals. One new English report still led
to an unnecessary entry.

The [Host](../orchestrator/runtime/goal_outcome_state.py) records the raw
candidate count and counts distinct accepted Memory IDs in `memory_promoted`
per Goal for the result. An accepted ID can already exist. For a direct
question without pending work, Social Cognition can use the disclosed
examples or acknowledge that a needed private rule is unknown. It owns
the answer and the effect of a correction on the examples.

For a direct Runtime answer without bound Goals, pending Work or cited
Evidence, the [Social Cognition prompt](../agent/app/social_cognition.py)
uses a copy made after disclosure. A visible ephemeral self experience
or calibration with one source session and attributed turns permits a
narrow projection. For these entries and ephemeral personal facts with
the same single source, replace session handles with local group numbers,
express creation and update times as relative positions and omit expiry
from the model view. Include the arrival order of unbound completed Host
receipts with empty arguments. Keep provider data, dates in the content,
source turns, audience and consent. Equal times keep equal positions.
The [Host](../orchestrator/runtime/memory.py) retains the original fields
for source binding, expiry and withdrawal.

Activation still orders entries by relevance. When every visible self
record in the bounded quotation is an attributed experience with a
creation time, quote multiple records oldest first with their turn
references. Recording order alone confers no priority. Choices retain
their existing presentation. See the [isolated comparison](../HANDOFF.md#current-snapshot).

Durable preference and experience-fed memory still need consent, deletion, retention,
and review rules before broad use.

## Cognitive projections and storage lifetime

The existing Memory owner supplies short/current context and relevant retained context.
The role's question determines relevance; memory age or persistence does not assign a
semantic responsibility to UMI, GA or Planner.

| Role | Core question | Supplied context and Memory |
| --- | --- | --- |
| UMI | What does the person mean in the current utterance? | Current authoritative wording; recent accepted context, referents and corrections; the UMI-scoped Active Memory projection (identity/reference, stable semantic preferences, corrections, discourse continuity, explicitly meaning-relevant entries). |
| GA | How does that accepted meaning relate to existing Goals? | Accepted UMI Responsibilities and any explicit unresolved material; relevant canonical Goals, bounded Goal/progress history and unfulfilled commitments; disclosure-permitted activated Memory needed for association. |
| Planner | Given the intent, Goals and actual state, what should happen now? | Relevant Responsibilities and available canonical Goals; prepared, queued, running and completed Work projections; trusted Evidence and delivered/pending communication records; the broader Planner-scoped Active Memory projection, including remembered world/task priors. |

Historical world/task entries remain usable while retained when their location is outside
current perception; they are Working Memory with a TTL, not durable storage, because no
durable owner for world/object facts exists yet. Both Memory's prompt entry and its cognitive projection preserve
`created_ms`, `updated_ms` and original source references. A previous delivery to the
living room supplies a candidate search location, not proof the water is still there.
Planner may use that prior to choose search Work; perception verifies current state.

These are views of existing owners, not three Memory stores. Activation first chooses bounded,
disclosure-safe entries from Working and Long-term Memory; `cognitive_roles` then controls which
cognitive owner may consume each activated entry. UMI is conservative by default: identity,
relationship, preference, correction, entity and constraint-like Memory may help semantic
resolution, while generic facts/notes/outcomes remain GA/Planner context unless a trusted producer
explicitly marks them UMI-relevant through a trusted Memory ingress. Ordinary model-authored
Memory updates cannot widen their own cognitive-role projection. This prevents a remembered Beijing hotel object location from
silently becoming current WHAT after the user is in Chongqing, while still allowing a remembered
name, relationship, or "usual drink" meaning to resolve language. Existing Goal snapshots and
interaction history supply bounded continuity, not a promise of complete historical replay. The
initial UMI-triggered Planner does not wait for canonical Goal state that GA has not yet committed.

UMI preserves a request for current information, a new observation, repeated action or a
specific historical result as WHAT. Planner decides whether the available facts satisfy
that request and whether further Work/Evidence is needed; merely lacking an answer does
not make the user's meaning unresolved. A clear requirement to observe again cannot be
fulfilled by substituting an older remembered result. Memory never grants execution
authority, changes accepted meaning or substitutes remembered intent for completed Work.

The Host uses the same selection procedure for ordinary turns and trusted observations.

1. Prune expired records. Filter both bounded stores by the current audience before
   ranking. A missing, malformed or over-capacity audience (over 16 distinct references)
   cannot unlock a shared record. The trusted caller must establish completeness.
2. Rank eligible profile and working entries together once. Exact subject overlap
   sorts ahead of both lexical and semantic evidence. Within that order use
   the lexical score plus any qualifying semantic contribution. Ties prefer
   later input rows. Up to 96 distinct lexical cues are taken in encounter
   order. The lexical score counts shared terms, adds two per shared key term
   and adds up to 0.1 for confidence on a lexical or subject match.
3. Keep at most 12 entries on the standard path. When matches overflow a window of
   at least three slots, reserve the best match for each represented role, counting
   a shared match once. Fill remaining slots in rank order, then use recent rows
   from the combined input when there are too few matches. A selected record still
   needs to fit the consumer's budget.

### Hybrid retrieval

The default Host uses lexical ranking. A trusted application can supply a
`LocalMemoryEncoder` to `VoiceAssistant`, `ConversationStateManager`,
`from_settings` or `for_participants`. Construct it once before accepting turns.
Do not use network encoders. The optional encoder receives only a bounded
query and eligible entry text. It cannot write records, grant access, choose
a Goal or authorize actions. No API field, role prompt or new model decision
is required.

- Use the pending user text or the last accepted user text for the semantic
  query. Goal-free opportunities supply their own observation cues and audience.
  The Host reads identity and Mind directly for that request, avoiding an
  unrelated full dialogue lookup. Task and discourse cues retain lexical weight.
- The [local encoder](../orchestrator/runtime/memory_embeddings.py) checks both
  artifacts before use. The pinned quantized multilingual MiniLM model uses
  CPU inference in batches of eight, at most 128 tokens per input and
  attention-mask mean pooling. For cosine similarity at least 0.50 add three
  times the cosine to the lexical score. The maximum bonus equals the lexical
  contribution of one exact key token. This score orders existing candidates
  only. It never establishes the truth or freshness of a remembered fact.
- Collect both eligible tiers before looking up scores. One conversation
  manager keeps one set of scores and at most twelve later MiniLM batches in
  RAM. At 96 eligible rows and 384 dimensions the retained vector data uses
  at most 273,408 bytes (89 rows of 64-bit values). Digests and Python object
  overhead are separate. The cache holds no query vector or additional text.
  Keep these private arrays out of files, logs and model-facing context.
- Missing or mismatched artifacts fail explicit initialization. Without an
  encoder, without a cue or without visible entries, skip inference. Above
  96 eligible entries, on an encoder failure or on a malformed, zero-norm or
  nonfinite result, log the reason and use the original lexical ranking.
  Diagnostics omit input text and vectors. Runtime still filters by audience
  and role and applies the same serialization limits.

#### Incremental vector reuse

An exact score hit requires the same bounded query, encoder, conversation,
resolved speaker, complete audience and ordered eligible records. Check these
inputs after pruning and disclosure filtering on every projection. Replacing
the encoder, changing participant scope or resetting the conversation clears
all batches. Managers never share cached results. Replace an encoder instance
when changing the model. Do not mutate it in place.

1. On a store change, invalidate scores and advance the generation so older
   workers cannot publish. Each corrected, evicted, removed or expired record
   retires the entire batch containing its ID. During a profile refresh,
   compare the final entries by ID and content once. Detect external edits
   and expired entries at the next store read. Each batch owns its array so
   the cache can release it without retaining the full original matrix.
2. Regroup the authorized rows in their current order. Only a complete group
   with the same ordered record digests, including provenance, tier, lifetime
   and disclosure fields, can be reused. A group can move intact. Insertion
   or deletion can shift all later boundaries. Drop unmatched groups. Never
   splice individual rows across groups because quantization and padding
   depend on the other inputs in the batch.
3. On a score miss, always keep the query and first seven candidates together.
   Pack that group and the missing later groups into a single encoder call.
   Only the final group can be short. Reassemble the original sequence,
   validate the whole matrix and compute cosine scores before ranking.
   Only the pinned MiniLM implementation guarantees independent groups.
   An opaque encoder receives the full sequence on every score miss.

For example, 88 records plus the query occupy twelve batches. Correcting
record 44 (one-based) requires the eight query-batch inputs and the eight
inputs in the corrected group. Replacing the oldest row by appending a new
one shifts all groups and may require all 89 inputs again.

#### Asynchronous lookup

Ordinary ingress runs deterministic controls first. Inside the existing
admission lock, the Host gathers authorized rows and awaits `prepare_memory`
before assembling context. A Goal-free Situation uses its own cues and audience
and rechecks its source revision before activation. The executor receives
bounded strings, the encoder and the reusable read-only batches. It cannot publish
Memory. Profile reads, identity checks, score publication and ranking stay on
the Host thread. No profile lock spans the wait.

One manager permits a single outstanding encoding job. A busy worker, executor
unavailability or a 500 ms wait timeout restores lexical ordering. The budget
covers the executor wait. Filtering and projection add time. Task cancellation
propagates immediately. Native work can finish later and holds the slot until
completion. Only an active waiter can publish. Reread both stores before
publication. If rows changed, discard the batch and rank fresh entries lexically
without retry. Retire a replaced conversation, changed audience or superseded
observation before handing context to the next role.

Synchronous readers on a running event loop consume an exact prepared hit or
use lexical ranking. Background diagnostics and re-entry cannot start blocking
inference. Outside an event loop a synchronous call may encode on a miss.

Using the local dependencies and artifacts in [Handoff](../HANDOFF.md#resume-and-verify),
this example shows both interfaces for a single-person conversation.

```python
from pathlib import Path
from orchestrator.runtime.conversation_state import ConversationStateManager
from orchestrator.runtime.memory_embeddings import LocalMemoryEncoder

encoder = LocalMemoryEncoder(Path(".chromie/acceptance/hybrid/minilm"))
state = ConversationStateManager(memory_encoder=encoder)
state.record_personal_fact(sid="demo", key="seat", text="Seat heating on low")
active = state.session_memory(current_text="warm the chair")["active_memory"]


async def lookup(state, query):
    if await state.prepare_memory(current_text=query):
        return state.session_memory(current_text=query)["active_memory"]
    return None  # The conversation or speaker changed.
```

[Offline evaluation](../benchmarks/modules/memory_retrieval.py) compares both
selectors after reopening a protected file per query. It separates target
matches from recent rows, checks mixed audiences and measures session projection
time. With `--verify-cache` it also requires identical scores and session
content from a long-lived asynchronous reader. The update benchmark compares
the cached vectors with a full pass after middle corrections, appends, tail
removals and first-row evictions. It counts actual encoder inputs and times
the projection separately from the store write. See [measured limits](../HANDOFF.md#retrieval-evidence)
before considering voice deployment.

### Personal record lifetime

Keyed revision requires the same scope, kind, key, relation, disclosure policy,
subjects, source people and allowed audience. A repeated identifier cannot merge
provenance across those boundaries. An identified person's existing profile ID
survives an update. Unresolved speakers cannot write or clear a personal profile.

For an explicit profile update the Host checks the existing current-turn consent
and retention contract before binding the subject, source and sole permitted
listener to the [resolved speaker](CONVERSATION_STATE.md#shared-conversations).
A model cannot supply this binding. The approved volunteered-fact path retains
its distinct consent basis. Session preferences use the same speaker restriction
without gaining durability. Apply the audience check to the full profile view,
the active selection and its text summary. A guest must not recover a preference
through a second copy.

Schema 1 also contains older unscoped explicit-consent records. They belong to
`person:primary` only. Bind them in memory on read, retaining their IDs. Persist
that binding with the next mutation or expiry cleanup. Reject invalid personal
bindings instead of assigning a record to whoever opened the file.

The working store can evict old entries. The protected file has a shared
capacity and must never evict one owner to admit another. Under the existing
file lock, prune expired rows and stage a batch with room for every proposed
change. If the resulting live record count exceeds capacity, reject the batch,
retain the previous state and report `profile_capacity_reached`. Corrections
and consented deletions can still proceed at capacity. Reopening a file above
a reduced limit fails closed without rewriting it. Restore a sufficient limit
to inspect the file and apply approved deletions.

`role_memory_context` projects only the already activated, disclosure-filtered
`session_memory.active_memory.entries`, then applies the entry's cognitive-role projection. UMI
receives at most four whole meaning-scoped entries within 2,400 characters; GA and both Planner
depths receive at most eight within 4,800 characters.
The budget counts the compact JSON array including commas and brackets. Skip an
oversized entry whole and continue checking later entries. Debug logs report match
counts, role, selected count, oversize skips and character usage without fact text
or identifiers. Source IDs, confidence,
scope, persistence policy, consent and expiry travel with the selected entry; raw stores,
summary text and verified-tool indexes do not become a second source of facts.

Short/long relevance and volatile/persistent storage are separate axes. Ephemeral Memory
uses the existing conversation/TTL boundaries. Protected durable profile Memory retains
the existing personal-fact, explicit-consent, expiry, forget and clear rules. A long-running Goal does
not automatically promote Memory into persistent storage, and using historical Memory
for UMI does not change UMI's current-turn WHAT authority. No new memory service or
persistence default is introduced by these projections.

## Entry Shape

Memory entries should be structured and small:

```json
{
  "id": "mem_<stable_id>",
  "scope": "session|task|preference|experience",
  "kind": "goal|constraint|preference|correction|entity|pending_question|outcome",
  "key": "optional stable key for replacing a prior entry",
  "text": "Compact natural-language memory statement.",
  "confidence": 0.0,
  "cognitive_roles": ["umi", "ga", "planner"],
  "relation": "optional bounded relation token",
  "subject_refs": ["person:..."],
  "source_person_refs": ["person:..."],
  "audience_refs": ["person:..."],
  "disclosure_scope": "legacy_context|public|self_context|shared_with_audience|private|unknown",
  "source_turn_ids": ["turn_..."],
  "source_sids": ["sid_..."],
  "created_ms": 0,
  "updated_ms": 0,
  "expires_ms": null,
  "persistence_policy": "ephemeral|persist_if_unfinished|requires_owner_approval",
  "safety_note": "Memory guides interpretation only; it does not authorize side effects."
}
```

`cognitive_roles` is an activation-consumer hint, not authority and not persistence. If absent,
Memory applies conservative kind-based defaults: Planner and GA can consume the broad activated
projection, while UMI receives only semantic/reference-oriented kinds. A trusted producer may mark
a generic fact/note as UMI-relevant through a trusted Memory ingress when it truly defines meaning
(for example an established alias); ordinary model-authored Memory updates cannot self-promote, and
stale world state must not be widened merely to make UMI convenient.

The `text` field should be a refined statement, not a copied transcript. For
example:

```text
User prefers English for technical project discussion.
Current task: design and implement extracted prompt memory for Chromie.
Open concern: prompt context should not include raw original chat history.
```

## Extraction Rules

The extractor should create or update memory only when the information is
useful later.

Extract:

- user-stated preferences and corrections;
- current task goals and constraints;
- salient entities and references needed for follow-up turns;
- unresolved questions or pending decisions;
- visible mistakes and the corrected interpretation;
- execution outcomes reported by trusted runtime evidence.

Do not extract:

- filler, acknowledgements, or ASR fragments;
- every sentence from the transcript;
- model guesses as facts;
- unverified real-world claims as system truth;
- completed physical side effects unless Trusted Capability Runtime or Soridormi evidence
  confirms them;
- anything that would grant future action authority.

When uncertain, store a lower-confidence memory or skip the write.

## Relational and social memory

A persistent social individual needs retained meaning about people and shared experience,
but this does not justify a separate SocialGraph or RelationshipManager. Reuse the Memory
owner and add structure only where future behavior requires distinctions that plain text
cannot preserve safely.

Useful relational Memory includes:

- person identity/referent facts learned from introductions or trusted recognition;
- one person's stated relationship to another person;
- Chromie's own repeated shared experiences with that person;
- preferences or interaction boundaries that remain useful later;
- bounded current relationship interpretations such as familiar/acquaintance/friend when
  supported, confidence-qualified, and revisable; and
- social expectation/correction experience when it is reusable rather than a one-off mood.

Do **not** collapse these into one numeric `relationship_level`. Familiarity, closeness,
care, factual trust, privacy/disclosure scope, and authorization are different meanings.
A remembered fact such as "David is Dad's friend" does not imply "David is Chromie's close
friend" or authorize David to control household effects.

Multi-person Memory also requires privacy provenance before it can safely become broad
social context. The target contract must be able to distinguish at least who supplied the
information, who/what it is about, the interaction/audience in which it was learned, and
whether later disclosure is permitted/unknown. `I know X` and `I may tell Y about X` are
not the same fact. Until source fields for that boundary exist, broad durable retention of
private third-party social information must fail conservatively rather than assume family
access.

The **first relational Memory source slice is implemented**. `MemoryEntry` now carries bounded
`relation`, `subject_refs`, `source_person_refs`, `audience_refs`, and
`disclosure_scope`. Structured relational entries with no disclosure decision default to
`unknown` and are retained but excluded from ordinary model prompts. `public` entries may
be projected normally; `shared_with_audience` entries are visible only when the caller
supplies a complete current audience contained by the stored allowed audience. `private`
and `unknown` remain non-projectable. Legacy non-social entries retain their earlier
prompt behavior.

Exact Situation `subject_refs` now participate in deterministic Memory activation, so a
Goal-free observation about `person:dad` can surface older public relationship/shared
experience Memory even when the observation text does not repeat a name. The generic
Goal-free path uses only the new observation's audience. A perception source
must account for all present people. A candidate, stale observation, partial
list or conflicting presence cannot unlock restricted items. A valid observation
can still contribute Situation evidence without granting access. Model context
uses the Memory owner's filtered projection. The Agent applies the operator's
[remote disclosure policy](CONFIGURATION.md) before building remote prompts.

Permissive disclosure is not model authority. Ordinary interaction/model `memory_updates`
may retain structured social Memory, but any attempted `public` or
`shared_with_audience` promotion is mechanically downgraded to `unknown`. Only the
dedicated `ConversationStateManager.record_trusted_relational_memory(...)` ingress accepts
a permissive disclosure scope, and that method explicitly assumes a source-specific adapter
has already established principal/source/audience policy; it does not perform recognition or
authentication itself. Restrictive `private|unknown` labels may always fail closed.

Third-party relationships cannot use the personal profile store. The only
permitted relation there is the Host-bound `self_fact` for one person with
identical subject, source and allowed audience. Independent consent, deletion
and identity evidence for third-party records remain unqualified.

## Cognitive relationship experience

Shared-experience Memory lets the same Goal-free Cognitive Core to propose a small `shared_experience` entry grounded in the current trusted Situation. Runtime binds subject/source provenance and stores it only as private, ephemeral session Memory. The proposal records an episode; it does not promote a person to friend/family/trusted, grant disclosure, or authorize effects. Because its disclosure scope is `private`, the prompt disclosure filter (`orchestrator/runtime/memory.py` `_memory_prompt_visible`) keeps it out of every UMI, GA, Planner and SC prompt: today it is retained, provenance-bound evidence only, and later cognition does not see it until a trusted disclosure owner permits a wider scope. Relationship status is never inferred from hard-coded thresholds.

## Short-lived self context

Goal-free cognition may propose a short-lived `self_concern` or `interest`.
The relation `self_context` describes whose interest it is. Disclosure depends
on the inputs. A model can paraphrase any selected Memory even when its
proposal cites only the Situation. Before inference, the Host intersects
the allowed audiences of all restricted entries in that selection, including
earlier derivatives. A model cannot grant additional access.

- With no restricted Memory input, the usual `self_context` scope permits
  local recall. Unselected entries have no effect.
- With a nonempty intersection, the Host stores `shared_with_audience` and
  that intersection. The entire audience must qualify on each later read.
- With no common permission, the Host skips the proposal.

The [writer tests](../tests/test_derived_memory_audience.py) cover local
prompt access. The existing Situation references and expiry remain in
force. This grants no Goal, timer, Work, effect or durable retention.

**Source withdrawal.** The Host keeps the evidence for each contribution in
session RAM. An interest or private relationship experience can draw on any
selected entry. The Host links task summaries to their originating turns
when it extracts them. This preserves the link even if the summary leaves
the queue before the fact writer finishes. Reflection can use the original
turn and the supplied Goal projections, so the Host records their turn
identifiers. Model-supplied citations cannot claim independence. These
internal links never enter prompts or the protected profile.

- A proposal using A and B together requires both. Withdrawing A removes
  that contribution and any later paraphrase that depends on it.
- If two independent episodes each establish the same lesson under the
  same disclosure identity, either can support it. On withdrawal the
  surviving contribution supplies its own text, provenance, confidence
  and expiry. A repetition based on recall adds no independent evidence.
- Each new derivation carries the source dependencies forward and respects
  the earliest applicable expiry. Ordinary queue eviction leaves the
  permissions intact. An explicit removal, correction, replacement, forget
  or profile clear invalidates dependent copies and their cached vectors.
  A profile refresh reconciles another manager's changes before working
  Memory is projected. A failed write that rolls back preserves support.

The store keeps up to 32 alternative groups per entry and 256 source
identifiers per group. If a proposal exceeds either bound, it skips the
new proposal and logs the reason. It never drops required dependencies
to fit a limit. This is limited to the existing Memory writers and their
trusted inputs. No model reconstructs provenance for older unlinked data.

## Prompt Builder

Every model-facing component should receive a role-appropriate compact memory
block.

For the fast User Meaning Interpreter, keep it very small:

```text
Memory Summary:
- Current task: improve Chromie's memory extraction design.
- User preference: English for this technical discussion.
- Open concern: avoid raw transcript injection.
```

For the Planner on complex Work, include richer task memory:

```text
Extracted Conversation Context:
- task.goal: implement refined prompt memory, docs first.
- task.constraints: raw chat history should be evidence/debug only.
- user_position: speech, action, and memory writes are all robot skills.
- unresolved: how to implement extractor and prompt builder safely.
```

For conversation and capability planning, use compact extracted context by
default. A tiny recent-turn window may be used only for immediate reference
resolution, such as "that one", "continue", or "why?", and should remain
bounded. Relational fields are context, not authority: a `relation=family` or
`relation=friend` entry may change salience/wording but never grants factual trust,
privacy permission, or action authorization.

## Raw History Policy

Raw bounded history is allowed for:

- local trace and debugging;
- episode/evidence recording;
- tests that verify conversation boundaries;
- emergency diagnosis of ASR or routing failures;
- a very small immediate-reference fallback.

Raw bounded history is not the normal memory channel. New prompt work should
prefer `MemoryPromptBuilder` output over `history_block`.

## Safety Rules

Memory is interpretive context, not authority.

- A remembered preference cannot bypass confirmation, policy, schema
  validation, Trusted Capability Runtime checks, or Soridormi safety gates.
- A model-written memory update cannot prove that an action happened.
- Runtime evidence may update task outcome memory; model speech alone may not.
- Contradictory new evidence should revise or expire stale memory rather than
  stacking duplicate statements.
- Apply corrections only within the [record identity above](#cognitive-projections-and-storage-lifetime).
  A second person can have an independent preference under the same key.
- Sensitive or durable memory must remain opt-in until retention, deletion,
  encryption, and review behavior are defined.
- Reflection may propose experience/calibration from trusted terminal evidence, but
  online Memory remains advisory context: it cannot mutate Stable Mind, shared
  Fast/Deep policy, authorization/safety, Capability semantics, or encode a semantic
  shortcut such as phrase→Capability or pattern→always/never-Deep.
- Reflection proposes semantic content; trusted policy caps maximum scope/lifetime;
  Memory owns materialization and expiry. The model does not choose indefinite or
  global persistence.

## Implementation Plan

1. Implemented: host-side `MemoryEntry` schema and process-local `MemoryStore`.
2. Implemented first slice: `MemoryExtractor` reads the latest user turn,
   structured task context metadata, explicit extracted-memory metadata, and
   Trusted Capability Runtime outcomes.
3. Implemented first slice: deterministic extraction from typed task/context
   metadata, explicit memory entries, model-authored memory updates, and trusted
   runtime task outcomes.
4. Future: add an optional LLM-assisted extractor only after the deterministic
   path is covered, with strict JSON output and low temperature.
5. Implemented first slice: `MemoryPromptBuilder` feeds `session_memory`,
   sanitized User Meaning Interpreter prompts, direct fallback context, conversation prompts,
   Planner prompts and Reflection context.
6. Implemented first slice: direct fallback and ordinary conversation prompts
   keep only a tiny recent-turn fallback for immediate reference resolution;
   capability planning and review prompts rely on extracted memory/task context
   instead of raw history.
7. Implemented first slice: focused tests cover extracted-memory storage,
   reset and hard-idle expiry, keyed correction updates, explicit typed memory
   updates, trusted outcome memory, User Meaning Interpreter prompt sanitization,
   conversation/Planner prompt migration, and Planner Memory visibility.
8. Implemented: terminal Goal history may feed evidence-grounded local
   `experience`/`calibration` proposals without reopening or rewriting the old Goal.
   Responsibility-control actions remain open-Goal only. The Host materializes those
   proposals as ephemeral Memory with an independent wall-clock maximum TTL: by
   default `min(conversation hard-idle timeout, 900 seconds)`, so an active Goal cannot
   keep local calibration alive indefinitely merely by suppressing the conversation
   boundary. Reflection cannot choose that lifetime or durable persistence.
9. Implemented first offline-review slice: episode evaluation can write compact
   reviewed experience notes in `offline_reviews.jsonl` without injecting raw
   experience logs into prompts. Shared/systemic adaptation stays on the
   owner-governed [Experience-To-Ability Learning](EXPERIENCE_TO_ABILITY_LEARNING.md)
   path.

## Acceptance Criteria

The first implemented slice should prove:

- the next turn receives compact extracted memory for a multi-turn task;
- raw transcript turns are not injected into the Planner as the normal path;
- fast User Meaning Interpreter receives a small memory summary, not the full chat;
- a user correction revises the memory summary used by the next turn;
- runtime-confirmed outcomes can update task memory;
- model speech alone cannot mark a physical action as completed;
- typed conversation boundaries and hard-idle expiry remove or expire session memory;
- Reflection-created local advisory Memory expires on a trusted wall-clock maximum
  even while an active Goal keeps the conversation open;
- terminal history can teach future local cognition without reopening the old Goal;
- docs, unit tests, and scenario fixtures describe the same behavior.
