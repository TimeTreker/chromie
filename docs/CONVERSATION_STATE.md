# Conversation State

## Status

Implemented, bounded, and covered by automated tests. It is process-local by
default. An optional local task-context store can persist unfinished compact
task contexts across Orchestrator restart, but it is not a general durable
memory service.

## Vocabulary and identity model

Chromie uses related identifiers with different lifetimes:

- `sid`: a per-utterance session identifier used for tracing one VAD/ASR
  input and the immediate robot response work;
- `turn`: one user utterance or one assistant reply inside a conversation;
- `conversation_id`: a longer-lived dialogue identifier shared across related
  turns;
- `task_id`: a user goal/work item that may span many sessions and turns;
- `task_context`: the prompt-facing working memory for one task.

A new SID does not automatically start a new conversation. The store keeps the
conversation identifier until hard idle expiry (only when no active Goal or
pending work remains) or process restart. There is no reset-phrase or
topic-boundary path (see [Boundaries and reset behavior](#boundaries-and-reset-behavior)).

A new task is not the same thing as a new SID. One task can include many
sessions, for example a command followed by "quickly please", "not that far",
"did it finish?", and "continue". User Meaning Interpretation states the input's
meaning (WHAT). Goal Association decides how each Responsibility relates to open
Goals: it continues, modifies, confirms, cancels, pauses or resumes one, or it is
unassociated and becomes a new Goal (optionally superseding named open Goals). For
a cancel GA identifies the target Goal(s). Trusted lifecycle code materializes a
new Goal's identity and WHAT mechanically from UMI; the Host commits the Goal write
and owns safety state.

## Stored state

The host store can retain bounded representations of:

- recent user and assistant turns;
- active interaction metadata;
- pending task hints;
- task contexts for open or recently completed user goals;
- bounded scoped discourse referents and an LLM-authored focus stack;
- a provenance-only index of verified prior tool results;
- session working memory for the current task or topic;
- follow-up context;
- the current conversation identifier and timestamps.

`ConversationStateManager` (`orchestrator/runtime/conversation_state.py`) owns
the store, its lock and its public methods. Goal state transitions run in
function modules that take the manager as `state`: `goal_association_state`
(Goal Association, Planner information gaps and semantic Task operations),
`goal_cancellation_state` (named-Goal cancellation, Goal replacement and reflex
cancellation receipts), `goal_outcome_state` (confirmation scope, pending
execution, execution outcomes, Reflection and cognitive opportunities) and
`goal_planning_state` (planning metadata, time conditions, restart revalidation
and interaction responses).

Limits are enforced for turn count, text length, context size, pending tasks,
and idle age. Older content is trimmed rather than allowed to grow without
bound.

The state is intended to improve short conversational continuity. It should not
be treated as authoritative robot state, a durable user profile, or a database
of completed side effects.

The Orchestrator exposes a compact `session_memory` object to User Meaning Interpretation and downstream Agent
prompts. It summarizes the current task, active pending tasks, extracted memory
entries, a compact `memory_summary`, and the current forgetting policy. This is
the prompt-facing working memory for the current session, not a permanent
memory store.

Conversation state does not expose one global `current_location`. Multiple
task-, Goal-, and conversation-scoped referents can coexist, so a navigation
destination, a Chongqing weather task, and a Neixiang place discussion do not
overwrite one another. User Meaning Interpretation resolves what expressions such
as `那边` mean from recent dialogue, salient referents and active Goal meaning, and
carries the value into WHAT; Goal Association links the indirect expression to the
exact canonical referent ID (`resolved_references`), and the value must match.
The Host only validates and stores the typed model results.
Verified tool evidence is not allowed to decide reference meaning.

Operational reset/follow-up phrase settings affect only whether bounded context is
retained across an idle boundary. They never resolve a pronoun, choose a task, or
associate a Goal. Expressions such as “the last task I told you” are associated by
Goal Association with open Goals (including ones restored after restart) and dialogue
semantics; recent terminal Goals are related history only.

Prior tool results are reused only through the explicit read-only
`chromie.memory.retrieve_verified_tool_result` capability. Planners receive a
result-free index of exact original arguments and provenance; the capability
returns data only when the already-resolved Goal bindings match exactly and the
record is fresh enough. See
[`DISCOURSE_REFERENTS_AND_VERIFIED_MEMORY.md`](DISCOURSE_REFERENTS_AND_VERIFIED_MEMORY.md).
A lasting fact a person tells about themselves is kept through Social Cognition's `personal_fact` at
ingress. No Capability keeps a requested note for later
("帮我记一下，明天要买鸡蛋和面包。" in a new conversation): the 2026-10-27 `chromie.memory.keep` was
removed because the local Planner model planned every reminder request as a keep and Chromie then
promised reminders she cannot give (`scenarios/model_limited/`).
When a person asks Chromie to remember something, UMI preserves what they want her
to remember. Ingress SC decides whether their words establish a lasting fact about
the speaker and cites the originating Responsibility. A short-lived plan can stay
in conversation history. A reminder at a later time remains a future effect.
The personal fact is a proposal until the Host records it for that speaker.
A required formal reply can supersede an ingress response before speech submission.
In this case the Host revokes the old expression and joins the original validated
proposal to verified playback of that exact replacement in the same user's turn.
The Memory owner rechecks the admitted turn, conversation, speaker and profile version
before committing. A later turn, deletion, interruption or unsuccessful playback
cannot revive the proposal. This path uses the already running ingress call.
A spoken acknowledgement alone cannot establish that a later conversation can retrieve it.

After a validated correction or withdrawal, Host excludes the original fact's
source turns and the update turn from projected history and Goal memory.
It rewrites the recoverable task file before committing the profile update.
A failed write or a stale proposal leaves the previous projection in effect.
A Goal may repeat the old fact in its own description, criteria or evidence
without referencing the original Goal. Since a Goal carries its entire source
turn, all Goals sharing those turn identifiers are excluded from recall, even
when association finishes after playback. Unrelated turns remain recoverable.
In-flight status, version checks and cancellation still use the Host's original
records. No Goal is marked fulfilled or cancelled by this filtering.
The [Memory owner](MEMORY_EXTRACTION.md#short-lived-self-context) retains the
update event for the speaker and retires unsupported derivatives. The Host
checks for withdrawals across asynchronous Situation and Reflection calls,
including a profile change committed by another manager. A late proposal
cannot restore the old value. A separately supported lesson can survive.
User Meaning Interpretation remains WHAT-only and never hands planning to a separate
deep-thinking agent. The one Planner consumes the bounded
Goal/Situation/Memory/Evidence/current-Work authorities.
Situation includes trusted current perception with exact source provenance; Active Memory
is relevance-selected retained meaning. Current Goal-free perception may be maintained
mechanically between conversational turns; unchanged sensor reads do not create turns, Goals,
Memory, or model calls. Planner therefore begins from the best bounded world state Chromie
already has and requests Active Perception only when that state is missing, stale, ambiguous,
or insufficient. Neither raw sensor streams nor whole Memory stores are dumped into Planner
prompts. Raw turns remain
evidence/debug context; model-facing Memory is compact retained meaning selected
by the existing Memory owner. Current prompt selection is context-conditioned so
older relevant Memory can outrank unrelated recent entries without a retrieval
agent or vector database. See [`MEMORY_EXTRACTION.md`](MEMORY_EXTRACTION.md).

Each task context should preserve the information that later sessions need:

- stable `task_id`, status, task type, and goal;
- task relation for the latest user turn (`new_task`, `continue_task`,
  `modify_task`, `close_task`, `side_conversation`, or `clarify_task`);
- important claims or facts extracted from user turns;
- salient entities, constraints, and unresolved questions;
- last meaningful user turn and last assistant response;
- related SIDs and timestamps;
- persistence policy for restart recovery.

Short ASR fragments such as "or" or "then, the" should not overwrite the latest
meaningful task context. They may remain in trace logs, but prompt-facing task
memory should privilege meaningful claims and goals over accidental fragments.
The same rule applies to ordinary chat history: bounded raw turns may be
retained for traceability, but they should not become the default memory block
for future prompts.

Memory is not a User Meaning Interpretation route and there is no maintained
separate memory agent. `ConversationStateManager` records bounded Memory only from
already-typed owner outputs such as structured extracted-memory metadata, trusted
Runtime outcomes, Reflection-approved local lessons, and explicitly consent-bound
profile updates. The Host may validate/store those records but must not infer a
preference, fact, or durable memory instruction from keywords or raw text. Keyed
updates revise a record only within the [same disclosure scope](MEMORY_EXTRACTION.md#cognitive-projections-and-storage-lifetime).
Personal writes and deletion require one resolved speaker. The default Host
constructor still assumes a single primary person. Use it only where that
assumption holds.

### Shared conversations

A trusted Host adapter can open an isolated conversation once it knows who is
speaking and who can hear. Supply a current `TrustedSocialPerceptionObservation`
and an independently resolved speaker from the same scene.

```python
state = ConversationStateManager.for_participants(
    observation=current_presence,
    speaker_ref=verified_speaker,
    durable_memory_enabled=True,
    durable_memory_path=protected_profile_path,
)
```

The adapter owns authentication, source freshness and change detection. The Host
requires unique, established observations, resolved identities for everyone still
present and an audience matching those people. An explicit `self:chromie` can
also appear in the audience and remains subject to the stored grant. The Host
never chooses a speaker from list order. Missing or inconsistent evidence leaves
personal records unavailable. A verified speaker with guests can save a fact for
themselves. The group cannot recall their personal profile.

Open a **new manager** on any speaker or audience change. Retire the previous
session, including outstanding work, before routing new turns. A reset clears
the participant binding. Each manager gets a fresh conversation ID by default.
Only the protected profile file may be shared. Persistent Goals have no owner
binding, so this entry point rejects `task_store_enabled=True` before reading
them. The default service has no participant adapter wired in. Neither room nor
vehicle telemetry provides identity or permission to act.

For ordinary ingress, `snapshot(current_text=...)` uses the pending words only to
rank eligible Memory. It leaves the latest accepted turn, transcript and profile
untouched. Without pending words the latest user turn supplies the cue.
[Hybrid retrieval](MEMORY_EXTRACTION.md#hybrid-retrieval) accepts a trusted
in-process encoder through the optional `memory_encoder` constructor argument.
Leave it unset for lexical retrieval. The routed Host awaits `prepare_memory`
after protective controls and before `snapshot`, using the same normalized
words for both. A stale conversation retires the pending turn. A cancelled
turn releases admission without recording it as accepted. Other synchronous
event-loop readers only consume exact prepared scores or rank lexically.
The [Memory owner](MEMORY_EXTRACTION.md#incremental-vector-reuse) retires
changed batches and checks the order of all remaining rows. A store mutation
invalidates scores even when some vectors can be reused. The [asynchronous
lookup contract](MEMORY_EXTRACTION.md#asynchronous-lookup) defines overload
and cancellation handling.

For a Goal-free observation, `prepare_memory` and `activated_memory_context` use
the observation's cues and audience. Exact subject precedence applies at ranking.
A newer revision from that source retires the waiter before activation.
The Host builds both cognitive requests from this selection and excludes
the previous speaker's nested session, task and dialogue projections. The
Host captures [source permissions](MEMORY_EXTRACTION.md#short-lived-self-context)
from that selection before inference. It discards a late result when the
manager, conversation or source revision has changed. The interaction ledger
supplies speech state, Activity IDs and Situation signatures to these requests.
Prior words and claims stay in the Host for delivery checks.

This is separate from the durable mind and experience layer documented in
[`CHROMIE_MIND.md`](CHROMIE_MIND.md). Session memory tracks the current
conversation; the mind profile carries owner-approved principles and long-term
goals, and the experience journal records outcomes for human-reviewed tuning.

## Boundaries and reset behavior

The Host does not infer reset, new-topic, or follow-up meaning from phrases.
Those turns reach the Cognitive Core with the bounded conversation and Goal
state. Automatic conversation boundaries remain mechanical.

Operational interruption does not erase the entire conversation by default,
but active interaction and pending execution metadata must be updated so an
interrupted action is not later represented as completed.

Chromie starts a new conversation when:

- the hard idle timeout expires while context exists and no active Goal or
  pending work remains;
- a typed, model-owned conversation-control path explicitly requests the
  boundary once such a path is enabled;
- the Orchestrator process restarts, because this memory is process-local.

Task context is closed or forgotten when:

- the conversation boundary resets;
- the Cognitive Core or user explicitly closes/cancels the task;
- the Trusted Capability Runtime reports the associated request IDs as completed, failed,
  cancelled, or expired, and the completed-task retention window elapses;
- pending-task capacity trims older entries.

Recent completed tasks are retained briefly so follow-up questions such as
"did it finish?" can still be answered, then pruned from prompt context.

If durable task memory is enabled, unfinished task contexts are saved locally
and restored as open Goals whose task (Work) status is `recoverable`;
`recoverable` is a Work condition, not a Goal lifecycle state. Physical or robot-action tasks must
require fresh user confirmation after restart; Chromie must never resume body
motion blindly after power loss.

## Configuration

Preferred names:

Defaults (`orchestrator/runtime/host_settings.py`, matching `.env.common`):

```env
ORCH_ENABLE_CONVERSATION_STATE=1
ORCH_CONVERSATION_ID=local_default
ORCH_CONVERSATION_MAX_TURNS=12
ORCH_CONVERSATION_TURN_MAX_TEXT_CHARS=260
ORCH_CONVERSATION_MAX_CONTEXT_CHARS=2200
ORCH_CONVERSATION_MAX_PENDING_TASKS=8
ORCH_CONVERSATION_MAX_TOOL_EVIDENCE=8
ORCH_CONVERSATION_MAX_MEMORY_ENTRIES=24
ORCH_CONVERSATION_MAX_DISCOURSE_REFERENTS=24
ORCH_CONVERSATION_MAX_DISCOURSE_FOCUS=8
ORCH_CONVERSATION_IDLE_TIMEOUT_SEC=180
ORCH_CONVERSATION_HARD_IDLE_TIMEOUT_SEC=900
ORCH_CONVERSATION_COMPLETED_TASK_RETENTION_SEC=180
ORCH_ENABLE_TASK_CONTEXT_STORE=0
ORCH_TASK_CONTEXT_STORE_PATH=.chromie/conversation/task_contexts.json
```


Conversation boundaries are deliberately non-semantic in the Host. It applies
the hard-idle timeout and typed control state; it does not use reset or follow-up
phrases, pronoun lists, or new-topic starters, and no model-owned
conversation-control path is enabled yet. `ORCH_CONVERSATION_IDLE_TIMEOUT_SEC` remains a bounded conversation-state value but does not authorize phrase-based soft-idle splitting; its one enforced use is ending the [long-running social skill](SOCIAL_ATTENTION_BEHAVIOR_DOMAIN.md#long-running-social-skill) after that long without conversation activity or body work.

The former `ORCH_CONTEXT_*` aliases are removed. Exact maintained settings and defaults are documented in [`CONFIGURATION.md`](CONFIGURATION.md).

## Privacy and durability

Conversation state now exposes an explicit two-tier cognitive projection while retaining the
existing storage/privacy owners. Working Memory is process-local RAM state. Long-term Memory is
only what an existing durable owner already permits: protected profile Memory of the lasting facts
a person tells about themselves (owner decisions 2026-10-26/27: kept the way
a friend remembers, without a consent question, bound to that person and deleted on request) and,
when `ORCH_ENABLE_TASK_CONTEXT_STORE=1`, unfinished canonical Goals persisted for restart
continuity. Durable Goal state is reloaded as an open Goal with `recoverable` Work status and
must be revalidated before new Work; physical execution never resumes blindly. Other world or
object facts (for example where something was delivered) have no durable owner today: they live
in Working Memory with its TTL and are lost at restart.

The model-facing long-term Goal surface is intentionally abstract: it keeps canonical Goal
identity and stable human outcome/constraints needed by GA, while omitting transient execution
bindings, raw historical wording, open per-turn gaps and source Responsibility IDs. The same
Goal can therefore be RAM-resident and disk-backed without becoming two Goals. Working detail
wins if both projections are present.

The default task-context store remains disabled, preserving the existing privacy default until
deployment policy enables durable Goal continuity. Logs, optional audio recordings, acceptance
artifacts, and external service logs may still contain user text or voice data. Durable profile
Memory holds only a person's own facts, bound to them, and is deleted on request. No memory record may
authorize future side effects or substitute for fresh Runtime/Evidence grounding.
