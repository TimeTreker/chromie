# Cognitive Turn Loop / 认知话轮循环

## Social Cognition lifecycle

The [Charter amendment](PROJECT_CHARTER.md#social-cognition--accepted-target-2026-09-14)
defines the implemented ownership split: Planner decides task Work and SC decides
interaction. The source paths below describe this split; [STATUS](STATUS.md) records
which contract, native-model and live evidence has actually passed.

```mermaid
sequenceDiagram
    participant UMI as User Meaning Interpretation
    participant H as Host / shared state
    participant G as Goal Association
    participant S as Social Cognition
    participant P as Planner
    participant R as Trusted Runtime
    UMI->>H: Complete accepted Responsibilities + immutable source
    par Canonical continuity
        H->>G: Same UMI result + bounded Goal context
        G->>H: Validated Goal commit
    and Communication when eligible
        H->>S: UMI + Goal overview + relevant history / Memory / Work / Evidence
        S->>H: Complete grounded communicative decision or silence
        H->>R: Validate identity, versions, claims and delivery eligibility
    and Work planning when eligible
        H->>P: UMI + relevant Goals / Work / Capability contracts
        P->>H: Complete Work Plan / no change / grounded input need
        H->>R: Validate full Plan and required Goal / authorization barriers
    end
    R->>H: Correlated lifecycle and qualified terminal Evidence
    H->>S: New relevant state and delivery records
    opt New Work decision required
        H->>P: Exact affected Goal / Work / Evidence scope
    end
```

Parallel branches indicate eligibility and distinct ownership, not guaranteed
simultaneous GPU execution. Neither optional speech nor its silence result is a
Work-start barrier. A required confirmation remains a causal barrier bound to the
exact validated Plan/request; Social Cognition receives the established need and
authors its words, while Host owns consent and expiry. A planning-input question
likewise cites the Planner-owned gap; UMI interprets the next admitted user reply.
For a material change marked by Planner, the hold covers the proposed Work even
when the provider normally permits immediate execution.

A protective control can arrive while SC is deciding, while an attention
request waits for the provider lock or after dispatch. Host revokes the
offer in the first two cases and serializes the stop behind an in-flight
start in the third. The residual Work path retains the control even when
the delivery ledger refreshes. See [attention lifetime](SOCIAL_ATTENTION_BEHAVIOR_DOMAIN.md#ending-attention-across-asynchronous-decisions).
The [streaming Planner](GOAL_DRIVEN_COGNITIVE_ARCHITECTURE.md#decision-order-within-one-streaming-planner-invocation)
separates the selected outcome from provider fit. An offer spoken by SC
cannot retroactively authorize a planned effect.

For a spoken confirmation, Host stages a single-use token with the request
fingerprint and original expiry. Scheduling the question opens no permission.
Host records delivery only after the question's interaction, speech request,
confirmation ID, normalized wording and all chunks of the exact playback attempt
match. A late or repeated receipt cannot transfer permission or extend expiry.
The admitted reply must match the input and session, belong to the active
conversation and reach the Gateway after that record and before expiry. For
voice this time is capture of final ASR text. It does not prove when the
person began speaking.

Only then does GA receive the pending question and its exact Goal scope.
After GA returns, Host checks the conversation, token, expiry and request
fingerprint again. Only a matching affirmative decision can authorize the
bound requests once. An unverified reply within the pending exchange closes
it without dispatch. A turn from another conversation or captured before
staging cannot consume this token. Ordinary SC offers still depend on
delivered context and a subsequent user decision. A direct request needs
no prior offer and remains subject to applicable confirmation rules.
An initial communication result cannot predict an unfinished Planner decision.

Use existing turn, Responsibility, Goal, Plan, request and Activity identities.
Each invocation captures a source/snapshot version and explicit writable scope.
Social Cognition may read the current Goal overview for context while its output
remains bound to exact supplied Responsibilities/Goals or trusted Goal-free
Situation. It cannot mutate any Goal or task. GA-only identity binding is
mechanical and does not require another communication or planning invocation.

Independent SC results retain their exact request/snapshot and complete decision
through the Host response envelope, including nonverbal-only acts. The existing
social-expression adapter validates each proposal and submits it through the
same Runtime admission queue used by Capability execution. Queue admission is
not completion: actual terminal results are appended to the interaction ledger
with their exact completed/failed/cancelled state, without completing task Goals
or re-entering Planner. Speech still requires confirmed playback before it enters
heard dialogue. The admitted user-turn ID remains the delivery correlation when
available; the distinct SC request ID remains the inference/snapshot identity.
For Soridormi expression, the provider recognizes the Runtime-validated SC source
and semantic owner. Its existing transport preflight still requires a skill
Soridormi declares a low-risk expressive gesture (a nod, look or bow may move the
body; locomotion, manipulation and delivery never qualify), no confirmation
requirement from request/definition/fresh body plan, and successful safety
monitoring; this never fabricates user consent.
Grouped SC decorations retain optional-member status. Goal-free Situation ingress
retains its own observation identity. Later Goal
binding therefore cannot hide early speech or expression from the same turn.

Host applies an atomic compare-and-commit for each returned act and rechecks
delivery eligibility before playback. Delivery records include pending, playing,
completed, interrupted, cancelled and failed states; pending is relevant to
duplication but is never treated as already heard. Exact identity/version checks
reject stale commitments, while semantic equivalence and necessary repetition
remain Social Cognition decisions. If Work finishes before an early progress
result returns, the obsolete progress cannot be queued after the final result.
Neither text similarity nor event-name rules may replace this division of work.

An exact Plan reservation may expire while SC is awaiting its primary decision or
before Host publication/Runtime dispatch. Runtime keeps its strict version, Plan
identity and fingerprint checks. Normal stale-proposal suppression additionally
requires every Goal covered by that Plan to have a current validated successor
Plan or qualified canonical satisfaction. Coverage is copied from the validated
Canonical Plan, never inferred from its wider watched context. The rejection
records versions and successor/fulfillment provenance without applying the old
expression/Skill decision, provider effects or confirmation token. Uncovered,
partially covered or invalidated replacements remain failures with notification;
cancellation, refusal or a missing Goal alone does not prove a required answer
was delivered. Goals, prepared meaning and other Work are not semantically
cancelled by this check. Foreground, result/provider/restart/time re-entry and
speech delivery retain their own session-finalization authority. Identity/model
corruption and service failures remain hard; no semantic repair call is added.

Failure handling preserves independent truth. Invalid communication creates no
utterance and cannot undo valid Work. Invalid planning creates no executable Work
and cannot invalidate a truthful already-delivered act. Required unanswered
Responsibilities remain open; a failed output cannot manufacture a retry loop or
another wording owner. An ordinary new turn does not cancel unrelated tasks.
Stop/cancel/emergency/silence, shutdown and audio interruption retain their
deterministic Host/Provider paths.

At the primary decoder boundary, SC compiles the existing relationship between
`truth_stage` and `progress_kind` into explicit alternatives: prospective acts
must author a progress kind, and other acts cannot carry one. When an upstream
Need specifies delivery order, complete act alternatives admit only Need IDs
compatible with the authored phase; Need bindings and phase precede wording in
the decoder. Verbal and nonverbal alternatives preserve the existing requirement
that wordless interaction includes an actual embodied-expression proposal. An
optional expression's target states its source first: an untargeted one claims
nothing, a targeted one names its `target_ref` (live 2026-10-29: a wave decoration
wrote the speaker's evidence with no source and the contract failed the turn). These
constraints do not supply a semantic decision or change SC/Planner ownership.
GA likewise exposes
the existing location-type vocabulary directly on UMI-bound location values,
including information query scope. Cross-field JSON Schema conditionals alone
are insufficient for the maintained SGLang decoder. Host validators retain the
same meaning and fail closed; they never fill in missing semantic fields.
SC contract errors return an explicit 422 response, and the independent SC path
records failures/cancellations in the session workflow as well as successful and
stale decisions. A Work-state decision made stale only by Work progress, on a turn
that has no reply yet, is decided once more on the newer state (live 2026-10-29: a
2.5 s celebrate finished while SC decided and the turn ended silent); a turn that
already has speech keeps the plain drop. Startup logging names SC as the
communication owner.

GA information-source status uses complete decoder alternatives too: `known`
requires a source name; `unknown` and `provider_resolved` cannot name a source or
referent. Host does not normalize invented names such as the literal `none` into
absence. If cognition subsequently fails, earlier SC acknowledgement cannot
replace the existing operational failure notice. Host dispatches that terminal
response without resetting earlier playback, including a silent response when
speech is prohibited. Normal delivery completion closes the session; skipping
speech must never skip session finalization. This bounded operational path does
not author a replacement Goal, Plan or ordinary social response.

### Source migration inventory

The ordinary turn and Goal-free Situation paths share the SC transaction.

| Boundary / owner | Implemented contract | Evidence boundary |
|---|---|---|
| Host fan-out | Every admitted addressed turn starts SC; one UMI result starts the GA and Planner Work it requests, independently. | SC output cannot predict an unfinished Plan. |
| Planner | One complete validated Work result, no early presentation. | No partial Work or raw token dispatch. |
| Canonical Planner | Word-free Work and exact communication Needs. | SC joins against the immutable Plan and input snapshot. |
| Goal-free Situation | Activation and SC receive Memory projected for the observation’s own audience. The Host excludes inherited dialogue and task copies. | A superseding source revision stops pending activation before SC dispatch. Results are checked again before delivery or Memory application. |
| Delivery | Ordered speech, cancellation and actual playback receipts. | Pending or started speech is not heard/completed history. |
| Optional expression | SC proposals anchor to its exact communicative act. | Runtime validates exact catalog/target/resource authority; optional failure cannot block Work. |

The [acceptance section](ACCEPTANCE.md#social-cognition-acceptance) defines required
proof; [Roadmap](../ROADMAP.md#social-cognition-migration) owns delivery order.

## Current implemented lifecycle

Status: authoritative design and implemented contract baseline for one complete
admitted interaction turn. The
[Cognitive Gateway](COGNITIVE_GATEWAY.md) owns input admission and protective
reflexes. The
[Goal-Driven Cognitive Architecture](GOAL_DRIVEN_COGNITIVE_ARCHITECTURE.md)
remains the cognitive constitution. This document owns the executable
turn-loop, delegation, observation, outcome-reconciliation, and final-response
boundary between them. The host closes effectful cognitive turns through immutable plan/request/result
correlation, per-Goal reconciliation, Goal-state updates, typed Evidence, and bounded
Planner re-entry. Result meaning is not composed by Host: trusted terminal truth returns
to Planner for Work revision and scoped communication needs, and reaches SC for
interaction or silence. SC receives it through the Planner's Plan when the Planner revises
Work, and directly, with a Runtime result Need, when Activation or the Planner chooses no
further Work for a Goal whose Responsibility asked for a result; either way there is
exactly one SC communication for that Evidence. Automated contract evidence exists; retained provider-backed and live robot
evidence remains open and is owned by [STATUS.md](STATUS.md).

## Bounded addressedness before Core semantics

The Gateway's focused Attention Review consumes the latest transcript, Host engagement
evidence, and a bounded recent-dialogue projection. That projection contains admitted
user dialogue plus assistant dialogue; Gateway-suppressed room speech may remain bounded
input evidence but is not fed back as if Chromie had accepted it into the conversation.
Recent exchange is context, not an automatic addressedness grant: a temporary
user-authored rule such as "wait until I say Chromie" makes ambient nearby speech
unaddressed while allowing a later explicitly addressed turn. Attention Review makes one
model call and suppresses only confident unaddressed ambient speech while engagement is
inactive; malformed, low-confidence, contradictory, or unavailable review fails open to
ordinary Core cognition with no repair or second call
([Gateway §4.3](COGNITIVE_GATEWAY.md#43-attention-review--注意审查)).

The executable loop applies `TURN-GOAL-BOUNDARY-001`, `PLANNER-AUTHORITY-001`, and `ASYNC-COGNITION-001`; these names refer to Charter invariants, not additional stages.

## 1. Decision

Chromie uses an **evidence-grounded, event-driven and readiness-driven cognitive
turn/continuation loop**. The loop is not a requirement to run cognition after every
mechanical event:

```text
receive person input
  -> admit or protect
  -> User Meaning Interpretation preserves Responsibility / WHAT
  -> concurrently when useful:
       the Planner authors the smallest safe useful Work commitment
       Goal Association commits canonical Goal continuity
       -> an ordinary complete response may end there
       -> an explicit provisional response may remain open and schedule one bounded
          deliberative continuation with communication-only authority
       -> an unmet ability loads library contracts; the same Planner plans once with them
  -> Trusted Capability Runtime validates and submits ready Work asynchronously
  -> Provider / Runtime lifecycle events report what happened
  -> Host correlation turns qualified terminal observations into Evidence
  -> meaningful Goal / Work / Evidence / Situation transition creates CognitiveOpportunity
  -> Core/Planner re-enters with Responsibility + Goal + Situation + actual Work + Evidence
       -> 0..N new Activity changes, or no new Activity
       -> reconcile against actually delivered speech when prior communication exists
       -> an honest unavailable outcome for what cannot be done now
  -> remain active, wait, listen, speak, act, repair, or close naturally
```

This is the robot equivalent of a general tool-using agent loop, but it is not
a claim about ChatGPT's private implementation. OpenAI's public Agents SDK
describes a runner that repeatedly inspects model output, executes tool calls
or handoffs, returns results to the model, and stops at a final output. Its
public orchestration guidance distinguishes a manager that keeps conversation
control while invoking specialists from a handoff that transfers control.
Chromie adopts the manager pattern because one authority must retain user-goal,
confirmation, resource, physical-safety, evidence, and final-response
responsibility.

Public references:

- [OpenAI Agents SDK: Running agents](https://openai.github.io/openai-agents-python/running_agents/)
- [OpenAI Agents SDK: Agent orchestration](https://openai.github.io/openai-agents-js/guides/multi-agent/)
- [OpenAI API developer quickstart: tools and agents](https://platform.openai.com/docs/quickstart)

These references inform the generic loop shape only. Chromie's contracts,
models, deployment, safety boundaries, and physical execution remain local
project decisions.

The public SDK describes interfaces for developer-built agent applications; it
is not documentation of ChatGPT's product architecture, hidden reasoning,
training system, or proprietary orchestration. Chromie does not infer or try to
reproduce private chain-of-thought. Terms such as understand, plan, delegate,
observe, reconcile, and respond name Chromie's own auditable contract stages,
not claimed internal ChatGPT modules.

## 2. Ownership

The Cognitive Gateway owns:

- immutable input capture and normalization;
- deterministic protective reflexes;
- bounded attention review;
- source-attributed context assembly;
- turn admission.

The Goal-Driven Cognitive Core is the sole cognitive manager and final semantic
and conversational authority for every admitted turn. It owns:

- intent and goal understanding;
- goal continuity and independent-goal segmentation;
- complete canonical planning;
- selection of bounded Agent, tool, memory, and Trusted Capability Runtime work;
- outcome reconciliation against each goal;
- replan, clarification, failure, or completion decisions;
- the final user-facing response.

Specialist Agents, tools, memory providers, and Soridormi:

- receive bounded assignments;
- operate only within their declared capability and authorization;
- return structured results and evidence;
- never widen the user goal;
- never become the final conversation authority.

The host Orchestrator is the trusted runtime controller, not a second cognitive
manager. It enforces timeouts, cancellation, confirmation, resource policy, schema
validation, result correlation, playback ordering, and legal transitions between loop
states. It may reject invalid Core output, retain typed failure/Evidence facts, and fail
closed, but it cannot author an ordinary semantic fallback, reinterpret the user Goal,
invent a replacement Plan/outcome, or transfer final conversation authority to a
specialist. Soridormi remains the authority for embodied planning, execution, resource
safety, stop/emergency behavior, and hardware commissioning.

Speech composition and user-task execution may be prepared or scheduled
independently, including with bounded parallel model calls, but they consume
the applicable immutable authoritative state: the same Core-owned turn, plus
Goal versions, a Canonical Plan, and evidence when each exists. This output
scheduling does not transfer semantic or conversation authority to a response
composer or execution specialist.

### Maintained module I/O and non-ownership boundaries

| Module | Authoritative input | Authoritative output | Must not decide |
|---|---|---|---|
| Cognitive Gateway | captured turn, bounded Host context, deterministic protective controls | admitted immutable `UserTurnEnvelope` or protective outcome | user Goal, Capability, Plan, or social expression |
| User Meaning Interpretation | admitted turn plus bounded Situation/continuity context | complete contextual intentions, source evidence and unresolved meaning | Capability input gaps, clarification policy, Goal continuity, or Work |
| Planner (one pass; PLANNER-AUTHORITY-001) | UMI Responsibilities plus applicable Goal, Situation, Work, Evidence, schemas/catalog, and trusted context | complete desired `CanonicalPlan`, word-free communication Needs, Capability Work and honest limitations | canonical Goal identity, execution truth, or Host/runtime mutation |
| Goal Association | unchanged UMI result plus bounded retained Goals | Existing-Goal association or a decision that a Responsibility starts a new Goal, plus source-preserving updates only when an existing Goal is selected | New Goal WHAT, `requires_replan`, Work compatibility, Capability, or next action |
| Planner current-state re-entry | Canonical Goals, open Responsibilities, Situation, Evidence, and bounded queued/running/completed Work after a meaningful state transition | 0..N desired Activity changes, including explicit reuse/cancel/replace/follow-up/response decisions | execution truth or mutation without Runtime validation |
| Host Orchestrator and Trusted Capability Runtime | accepted UMI/GA semantics, validated Plan, and exact live request/version/state/resource/safety bindings | mechanical materialization of the new Goals GA decided exist; accepted/rejected dispatch, reuse/cancellation receipts, traces, and typed Evidence | reinterpreting WHAT, deciding Goal association, semantic compatibility, or rewritten SC wording |
| Runtime event/state transition → Evidence or bounded Situation observation → `CognitiveOpportunity` | exact authority-owned source provenance plus affected Goal IDs when continuing an existing Responsibility; target situation-only social/world readiness may instead be Goal-free | ephemeral readiness signal for the same Core; no fabricated user turn/Responsibility/Goal and no response decision. Terminal qualified observations enter through Evidence. Meaningful live/provider/perception/interaction state enters Situation with exact provenance and does **not** become Evidence merely to wake cognition. Provider-state/restart Work paths remain Goal-bound; the implemented trusted Goal-free Situation path invokes SC without task Work authority. | Goal ownership, Evidence truth, relationship/authorization truth, or any Activity by itself |

Progressive conversational deliberation intentionally does **not** add another row or
module to this table. It is an invocation mode of the existing Core/SC communication
authority: the same bounded state is read, no private durable truth is written, and the
result is either no new Activity or an SC-owned communicative delta/repair. When the
continuation is communication-only it receives no Capability/Work mutation authority; a
separate need for HOW uses the normal Planner contract.

`situation_revision` and `time_condition` have bounded source contracts without gaining semantic authority, but their implementation state is deliberately distinguished. `SituationProjection` v3 already carries bounded current interpretations plus exact authority-owned source references and can conceptually represent social meaning without creating a `SocialSituation`. Meaningful provider Runtime-state transitions are the first production `SituationRevisionObservation` ingress: blocked/waiting/degraded/paused/recovering or material phase/member-state changes may revise Situation and wake the **same Planner**, while heartbeat/percentage churn is filtered. Provider Runtime state is not fabricated Evidence, so this re-entry carries zero Evidence refs and cannot by itself mark speech `post_evidence`; the **current source** accepts a `situation_digest` opportunity only with exact validated Situation/Goal binding. The implemented source-neutral Goal-free Situation path may independently invoke SC when no Responsibility exists. It preserves exact source/subject provenance, never synthesizes UMI meaning or task Work, and may validly choose silence. Broader scene/body/environment/social ingress still needs source-specific trusted adapters. `GoalTimeCondition` remains Goal/current-Plan-bound because it continues a concrete Responsibility. Host still must not parse free-form Goal/deadline text into timers or run an ambient semantic-thinking loop.

Planner context construction follows one rule: **reason from the best bounded current cognitive state already owned by Chromie before creating new Work**. The Planner therefore consumes canonical Goals, current Situation, role-filtered Active Memory, trusted Evidence, current/recoverable Work, and the applicable Capability contracts. Sensor providers do not own this cognitive synthesis. Raw sensor streams remain outside the Planner prompt; trusted adapters convert them into bounded source-attributed observations first. Rebuilding Situation for GA/Planner must preserve a still-valid trusted perception already attached to the current context rather than replacing it with an empty stage-local projection.

Ambient perception is a separate mechanical path. Soridormi may be polled continuously or periodically at low cost; provider-owned change identity suppresses unchanged reads, and Chromie retains the newest trusted Goal-free perception as current Situation. **A sensor poll does not itself invoke UMI, GA, Planner, Social Cognition, or Memory extraction.** On the next ordinary Goal-driven turn, the Planner receives that bounded current Situation together with activated Memory, Evidence, canonical Goals, current Work, and Capability contracts. If that context is insufficient, Planner may author ordinary `acquire_information` Active Perception Work and re-enter on trusted results. User clarification is therefore not a substitute for perception when a safe perception Capability can resolve the information gap.

The MuJoCo scene-marker adapter is the first concrete ambient scene source; real camera/person/body/environment sources still require their own trusted adapters and provenance contracts. Ambient maintenance alone is not a cognition wake and never synthesizes UMI meaning or task Work.

## 3. Turn state machine

Every received input has one stable `turn_id`. The normal path is:

```text
RECEIVED
  -> ADMITTED
  -> GOALS_RESOLVED
     -> COMMUNICATIVE_ACTIVITY_READY
     or
     -> PLAN_VALIDATED
        -> WAITING_FOR_CONFIRMATION | EXECUTING | COMMUNICATIVE_ACTIVITY_READY
        -> OUTCOMES_RECONCILED
        -> EVIDENCE_RESPONSE_READY
  -> CLOSED | WAITING_FOR_USER | REPLAN_REQUIRED
```

A delivered `provisional_response` does not require a new persistent turn state. The
canonical Goal remains open and the one-shot continuation remains an ephemeral readiness
obligation; after delivery the turn is therefore not `CLOSED` merely because a
Communicative Activity completed. Closure still follows Responsibility reconciliation.

Alternative terminal ingress states are:

- `SUPPRESSED` for policy-qualified ambient or unusable input;
- `REFLEX_APPLIED` for a deterministic control that needs no ordinary
  cognition;
- `REFLEX_AND_ADMITTED` when the control must also be retained for goal-state
  reconciliation and a possible concise response.

`REPLAN_REQUIRED` is a task-lifecycle state for unfinished Responsibility after
new user meaning, trusted observations, failed Work, dependency change, or other
new authoritative state. It is not permission to repair a rejected model output.
It may return only to canonical planning with the original/current Goal authority
intact. It cannot return to input classification, widen the Goal, bypass a new
material confirmation, or repeat a physical action without fresh authorization.
WorkDAG execution follows Planner-authored dependency/concurrency topology; DAGEngine may dispatch only nodes that are mechanically ready and runtime-qualified.

### 3.0 Deeper passes are cognition depth, not repair

The Planner has one pass. For UMI and SC, the primary pass handles cognition that is sufficiently obvious and cheap for the contemplated
progress. Deep is exceptional and receives authoritative source evidence when
remaining uncertainty or consequence justifies broader reasoning. A numeric confidence
score is evidence, not the sole escalation switch. Harmless ordinary conversation
should not pay a Deep-thinking tax merely because confidence is imperfectly calibrated.

The word **deep** is owner-scoped. Deep UMI, deliberative SC and Reflection keep their
separate semantic responsibilities. Planner owns Work planning and SC owns ordinary communication, with permissions
fixed by each invocation's input contract. SC's restricted Situation pass may choose
silence or qualified interaction with no task Goal/Work authority. A completed decision
receives no model review. A provider-free provisional
Responsibility may retain the separately authorized bounded communication continuation;
it preserves prior delivered speech and the explicitly unfinished scope. Depth alone
never grants Capability Work. Shared SC communication and validation contracts
apply across these independent calls.

The stage boundary remains exact. Fast User Meaning Interpretation may escalate once to Deep
User Meaning Interpretation for genuine consequential ambiguity in the person's intended
outcome, scope, or referent. The Planner has no deeper pass: complex HOW acquires missing
contracts, Evidence or input, or ends in an honest limitation. A missing execution
input or external result is not by itself a reason for Deep UMI, and the Planner cannot
reinterpret Responsibility. A mechanically malformed DTO may be regenerated once under
the same meaning and schema. A semantic/grounding/coverage failure is not repaired by
rewriting previous model output; a rejected Plan fails closed, and only a genuine
user-resolvable gap becomes a clarification. The Host validates and contains; it does
not become a third semantic planner.

GA retains the original parsed response before preprocessing. Only an existing
object at a required array field, or a singleton object array at a required object
field, may enter one structural regeneration. Host builds that lossless projection,
validates its DTO and existing source/conservation contracts without committing
state, and supplies the complete original plus mechanical errors to the repair call.
Before acceptance, exact parsed-content comparison ignores object-key order only;
explicit fields, values, references, requirement replacement indices, array order
and cardinality must match. No changed meaning or third invocation is accepted.
Unknown fields, missing meaning, null/scalar containers, hidden semantic failures,
and over-budget repair input reject before regeneration. Invalid optional referent
updates or quantities, malformed new-Goal reference containers and an explicitly
conflicting segmentation decision also reject. Existing exact resource-binding
relocation/duplicate-copy consolidation is retained only when the active owner is unambiguous and no authored value is
discarded; malformed destinations and populated unknown-source branches reject.
Failure returns no accepted Goal operation; Goal state, Planner and Runtime do not
acquire authority from a rejected repair.

A provisional conversational commitment is intentionally different from a rejected
Planner result. It is a valid external Activity whose Responsibility remains open. Its one
bounded continuation reasons forward from authoritative source state rather than editing
or qualifying prior model text. Later speech, if any, is a new Activity that reconciles
with immutable delivered history.

### 3.0.1 Internal state-transition activation

A trusted internal transition is not itself a semantic instruction to Planner or SC. Execution
Evidence, provider state, due-time state, restored provider truth, cancellation, and Situation
first form a bounded `CognitiveActivationContext` with exact provenance and the authorities
structurally legal for that ingress. One narrow model decision may request an existing owner or
no cognition. Runtime cannot replace that decision with `if event -> Planner/SC`. Goal-bound
activation starts the one Planner, which has no deeper pass. Activation gates Work
reconsideration only: terminal Capability Evidence for a Goal whose Responsibility asked for
a result reaches SC directly when no Planner communication of it follows. Goal-free Situation activation
starts primary SC; only SC may request its deeper pass. Invalid or unavailable Activation fails
closed and never fabricates progress.

On that direct path, a pending Planner answer ordered after Work keeps
its original need ID, Goal and Responsibility bindings. The Host releases
it for immediate expression only when the selected, qualified Evidence
matches the interaction and immutable Plan and establishes the prerequisites.
Acquisition alone and unresolved Work cannot discharge the obligation.
SC receives the completed dependencies and any separate result updates.
Only an act that covers the answer after Evidence and has a matching
completed playback receipt can discharge it. The Host rechecks the
current Plan, completed steps and evidence references at delivery.
A failure update for a sibling Goal retains its own status.

### 3.1 Continuous progress and the critical path

The state machine above records authoritative semantic, authorization, and
evidence milestones. It is **not** a requirement that every model call,
read-only acquisition, response preparation step, or Social-Attention proposal
wait for the previous box to finish in wall-clock time.

For each prospective piece of progress, Chromie evaluates four independent
questions:

1. is the current model-authored meaning sufficient for this exact progress;
2. are the required inputs, evidence, schemas, and dependencies already
   available;
3. do effect, safety, prohibition, confirmation, authorization, and resource
   boundaries allow this progress now; and
4. can later cognition refine Goal relationships without making this already
   allowed progress unsafe or falsely treating it as completion?

When the answers are sufficient, that part may advance while unrelated cognition
continues **only inside the authority already established for that part**. This is
the general runtime rule behind responsive conversation and later parallel work. Goal
Interpretation itself stops at Responsibility evidence; once that WHAT is sufficient,
Planner is the first HOW owner. It must not be implemented as a greeting/weather
phrase rule, route shortcut, or second semantic authority.

The choice to request non-standing cognition belongs to the current cognitive
owner, not Runtime semantic routing. UMI may request GA and Planner with exact
Responsibility scope. Runtime mechanically starts one turn-wide SC interaction for
every fresh admitted addressed turn, and closes hard prerequisites such as GA for
requested Planner Work; these are standing architectural obligations. Later owners
may request bounded re-entry from new state. Runtime validates the edge and schedules
it without inferring Planner readiness, clarification or replanning from keywords,
output modes or task classes. Each owner still produces only its own result.

For a sufficiently understood task, UMI may therefore fan out immediately:

```text
validated UMI result
  |-> SC   -> communicate / silence decision -> qualified delivery
  |-> GA   -> canonical Goal continuity
  `-> Planner -> provisional Work decision
                  |
             effect boundary
             |          |
       safe read      effectful
       may dispatch   prepare only
             \          /
              GA / new Evidence / Situation
                         |
                  Planner reconciliation
                         |
          retain / reuse / add / wait /
          cancel / replace / no change
                         |
                  canonical validation
                         |
                       Runtime
```

SC starts on each fresh addressed turn and decides whether to express anything.
Not every turn requests Planner or GA independently; Runtime may schedule GA as a
hard prerequisite of requested Planner Work. The model may determine that a
non-standing branch lacks enough meaning while another is useful. Waiting is scoped to the true
dependency: unresolved Goal motive does not block an otherwise grounded lookup; unresolved
execution input does not block an independent social response; optional speech does not
block Work. Conversely, side-effectful Work cannot cross its execution boundary merely
because Planner reasoning finished early.

GA does not produce a new interpretation of WHAT. It establishes canonical identity and
continuity. If that result changes the scope or ownership relevant to provisional or
retained Work, Planner reasons again from the **actual current Work state**, including
queued, running, completed, cancelled, and provisional Activities and current Evidence.
The Planner decides semantic compatibility and the remaining delta. Runtime may
mechanically bind a conserving identity-only result, but cannot infer Work compatibility,
cancel/reuse semantics, or a replanning need from Goal IDs or argument equality.

No partial Work result is dispatchable. Optional communication cannot hold Work;
required confirmation and exact before/after communication preserve causal ordering.
A failure authorizes no invented replacement words or effects.

UMI is the sole producer of typed semantic uncertainty and emits it only after authorized
conversation, Situation/perception, pending-clarification, activated Memory, and relevant
active-Goal semantic context are insufficient. It does not turn every absent utterance value
into an InformationGap or decide which Capability inputs are required. User-required freshness,
new observation, repetition and historical-result scope travel in the accepted WHAT;
missing answer data does not itself require deeper UMI. When semantic uncertainty remains,
GA first gets one bounded continuity pass against relevant canonical Goal candidates; only
the remaining uncertainty may justify Planner/SC clarification. Planner determines whether
trusted context/Evidence already satisfies non-semantic execution conditions or new Work is needed. Relevant old
Memory can resolve a current referent without becoming a fresh observation. Role-specific
context responsibilities and the existing bounded Memory projections are described in
[Memory Extraction](MEMORY_EXTRACTION.md#cognitive-projections-and-storage-lifetime).
Planner compares the
immutable Responsibility with applicable planning, Agent-Skill, Capability, safety, and
provider contracts. It owns planning InformationGaps and the resolution order: explicit
or contextual evidence, trusted observation/query, an owner/schema default, a permitted
consequence-bounded ordinary default, user clarification, or fail closed. It asks only
when the user can resolve the need, the answer materially changes the next action, and no
safer authorized source is sufficient. Capability schemas constrain realization but
cannot redefine user meaning.

A short answer such as “Green tea” is read by the next UMI against the pending
clarification and relevant active Goal semantic Context. UMI emits the resolved meaning as
a Responsibility (and, when useful, a grounded semantic binding) without any Goal
relationship or Goal ID. GA alone decides whether that Responsibility modifies or continues
the canonical Goal and commits the resulting Goal version. The pending Activity retains whether the question came from UMI unresolved
meaning or a Planner-owned input need; this continuity does not transfer source-policy
ownership into UMI. The Planner asks a question only for a genuine input gap and
consumes one canonical Goal/Evidence projection. Cancellation Evidence, terminal result Evidence,
Goal response shape, and whether prior execution is still a prerequisite are projected
once by the shared Planner context owner. Capability applicability and mechanical
provenance normalization live in the common Planner validation owner.

Safe, side-effect-free, schema-valid reads may start without awaiting GA once their
Capability also explicitly declares parallel safety, needs no confirmation, and is
available. Their stable runtime request identity initially carries UMI Responsibility
refs, never an inferred Goal ID. GA commits only Canonical Goal continuity and emits no
Work/replan decision. A newly created Goal that conserves the same Responsibility does
not cause a second Planner call merely to attach Goal identity or GA's resource projection;
Host performs that exact typed join after the original terminal frame validates. When a
Goal commit instead intersects Work that actually started provisionally, retained Work,
or changed retained Goal meaning, Planner receives that
Goal plus the relevant queued/running/completed Activity and result state. It semantically decides which existing Activities still
advance the Responsibility and authors the complete desired Plan. A task shared by
multiple Goals still has one request identity and executes once.

Planner explicitly selects provisional Work for reuse through
`CanonicalPlanStep.reuse_activity_id` and complete Capability/argument/Goal/timing
semantics. Host validation checks that the
selected Runtime request, version, state, ownership, and exact Work match the snapshot;
it does not interpret Goal prose, relationship enums, result payloads, or Plan omission
as a compatibility decision. A newer state fails closed for the current dispatch; the
corresponding Runtime/Evidence change is the next bounded Planner-reactivation event
rather than a Host repair.
Runtime reuses validated Work or cancels pending/cancellable Work only after the Planner
decision and executes the corrected Plan. An incompatible observation that completed
before cancellation remains
unbound audit Evidence and cannot support Goal completion or response claims. Neither
result payloads nor the Host infer a semantic correction.

UMI and GA trigger separate Planner tasks/calls when each has distinct planning input.
A GA-triggered call may finish while the UMI-triggered stream is still running; a complete
new Goal plan supersedes the unfinished UMI result. A failed GA-triggered call does not
erase a valid UMI result covering the same Responsibilities, and a failed UMI result waits
for a requested GA plan; completion order alone never decides. Already delivered or pending speech
is retained in Interaction Context. An identity-only GA join of unchanged Responsibility
meaning remains mechanical and does not require another call: when GA's result adds no
association, related or superseded Goal, or referent change to what UMI handed over, its own
Planner or SC request joins the cognition already running for those Responsibilities
(`ga_planner_request_coalesced`, `ga_social_request_coalesced`). No task reviews or repairs
another task's semantic decision.

Each GA/Evidence-triggered call receives actual Runtime Work plus canonical Goal state.
Runtime snapshots carry Goal-owner state, queued/running request identities, prepared
Activities, and per-Goal/turn commit versions. Intersecting commits serialize after model
calls complete; unrelated Goals can progress independently. The exact Plan ID/fingerprint
and a single-use version guard bind the returned response through Host publication and
actual Runtime submission. Goal changes, new Work, or another accepted Plan reject an
obsolete submission. Normal completion preserves terminal request identity and Evidence;
explicit cancellation must close before replacement dispatch. Host publication of that
same accepted Plan is recorded atomically with its guard. There is no automatic semantic
retry or second reviewer call after rejection. Host publication also carries exact
retained Work bindings into the existing Goal progress owner. Each original Plan keeps
its own execution record; the Goal view aggregates still-owned requests across those
records. Completion of a newly added request cannot hide an older running request.
Evidence from explicitly preserved older Work is retained with its original Plan
identity and cannot overwrite the current Plan's evidence summary. An unbound stale
result still fails closed. Named Goal cancellation resolves all of those retained and
current Plan bindings and requires an exact closure receipt for each before recording
the Goal as cancelled. For a Goal replacement that defers GA persistence until Work
stop, the Host finalizes the same submission guard only after that authorized Goal-owner
transaction succeeds; a competing Planner reservation still invalidates it.

Concurrent SC/Planner catalog readers join the existing provider refresh lock before
reading a snapshot. Freshness begins after a complete result or recorded provider
failure is published, never when the lookup starts. Cancellation leaves the snapshot
stale for the next reader; an in-flight initial refresh cannot masquerade as a fresh
catalog containing only static capabilities. This changes no capability selection
authority or provider-failure retention policy.

Before GA, only a complete validated Planner result can enter Runtime preparation. Its
Capability argument objects use the same recursive lexicographic order in the Planner
decoder and rendered catalog. The serialization instruction belongs to the existing
Planner system prompt; it changes no argument value, semantic choice or coverage rule.
This prevents an early optional field from making later-needed fields unreachable
under a decoder that enforces property order. Schema/Host and semantic qualification
remain separate: a parseable complete object does not establish correct Goal coverage.

The result's
leading eligible safe-read Activities may start under immutable Responsibility refs.
The Host carries the admitted turn's language through the same provider request metadata
used by canonical dispatch. Successful, failed, refused and timed-out provider results
are terminal Evidence, not competing Plan revisions. Their disappearance from scheduled
Work cannot alone stale a planning snapshot; Goal changes, competing commits and explicit
cancellation retain their existing guards.
An earlier held Activity also holds later reads to preserve ordering. Other Activities
remain prepared. GA attaches canonical Goal IDs. A UMI-derived canonical Plan adopts its
prepared tasks; a later Planner explicitly reuses or cancels named prepared tasks.
Omitted prepared tasks remain visible to later planning for their Goals, without dispatch
authority. Preparation is volatile Runtime state, not durable Memory or execution Evidence.

Retained Runtime Work and same-turn provisional Work share the bounded
`existing_work_activities` Planner input. Each item exposes one stable Activity
identity and its immutable Capability/argument/ownership/timing projection. A retained
request may be reused as part of a subset, together with new steps. Omission leaves
Work unchanged. `cancel_activity_ids` explicitly selects cancellation/replacement;
Runtime cancellation additionally binds exact request IDs, original Plan ID/fingerprint,
and every owning Goal. Provider-global cancellation must not widen a Planner delta to
unselected Work. Completed requests remain Evidence and are never replayed by reuse.

Planner re-entry may repeat from meaningful state changes while Responsibility remains
open. A user update may require UMI/GA before planning; provider Evidence, failure,
timeout, dependency readiness, or another trusted Work/Situation event can reactivate
Planner directly with the already-canonical Goal. Ordinary progress churn is filtered,
and an open Goal may wait passively without an always-running LLM.

Effectful work is different. Physical motion, object manipulation, writes,
message sending, media effects, and other committed side effects remain behind
the applicable canonical planning, confirmation, authorization, resource, and
provider-safety barriers. Sufficient understanding may allow cognition,
clarification, safe preparation, refusal, or another harmless branch to advance,
but it is not execution authorization.

The same principle applies to optional presentation work. Mechanical validation
and acoustic realization of an SC-owned Communicative Activity must not become
a barrier to already-authorized work. Social
Attention is considered only when a concrete semantic primary human-observable
Activity exists: for example greeting, telling a joke, walking, singing, handover,
or show/play behavior. Vocal/Activity execution lanes, Vocal Expression modes,
Capability/provider requests, and transport objects describe realization only and
cannot create a Primary-Activity identity. Internal cognition or evidence arrival
cannot create a decoration opportunity by itself. Presentation
failure remains local and must not reopen User Meaning Interpretation, planning, or another
semantic reviewer. Runtime qualification should measure
at least the time to the first meaningful reaction and the time to the first
useful result separately; reducing one must not hide a long unnecessary critical
path in the other.

Example:

```text
existing Goal: go out for dinner tonight

user: "Will it rain heavily in Chongqing today?"

User Meaning Interpretation
  `-- Responsibility: provide today's Chongqing weather
      bindings: location=Chongqing, time=today
      relationship: new/reference existing dinner Goal as context

independent UMI-result fan-out
  |-- Social Cognition (highest request priority)
  |     `-- useful, grounded acknowledgement or silence; retain delivery history
  |-- Planner
  |     `-- exact weather acquisition Work; no authored speech
  `-- Goal Association
        `-- canonical weather Goal and its relationship to dinner

Trusted Capability Runtime
  |-- join Work to canonical Goal, then authorize the exact provider request
  |-- bind that same request ID to the weather Goal task-list view
  `-- provider -> trusted observation

trusted observation + canonical Goal relationships
  -> Social Cognition -> evidence-qualified answer
```

SC acknowledgement may overlap GA and Planner work. Provider execution still
requires canonical Goal binding and the existing authorization barrier. SC may
independently react to later Work/Evidence/Situation events; it does not require
another UMI invocation for every communication.

### 3.1a Logical concurrency is not fair compute scheduling

The concurrent UMI-result branches above are semantic/readiness concurrency, not a promise
that one GPU gives GA, Fast, and Deep equal physical compute at every instant. Equal/fair
service is specifically the wrong target when it lets continuity or deliberation block the
first meaningful foreground reaction. Human attention is selective: foreground cognition
may temporarily dominate central inference while unrelated lower-priority cognition yields
and later resumes.

Chromie carries this only as provider-neutral operational compute class metadata.
SC precedes UMI, then Goal Association, then Planner; deliberative Work and
background consolidation follow. These are request priorities within the selected engine.
UMI still produces one authoritative result and independently fans out to SC, GA and Fast.
On RTX 5090, primary UMI uses Gemma 4 12B on Basalt. Deep UMI and the other
reasoning roles share a Gemma 4 12B SGLang instance. Each role owns its request context.
The mapping expresses relative scheduling intent, not semantic authority and not fixed raw
provider integers. A runtime/provider adapter may translate it into SGLang, vLLM, or another
engine's priority/preemption controls. Ollama may record the class without being able to
honor it. No scheduler may inspect user content and no compute class may alter the typed
UMI/GA/Planner transaction.

Accordingly, Goal Association remains logically concurrent but is not on the critical path
to an eligible independent SC acknowledgement. During leased vocal delivery, the
RTX 5090 Host pauses SGLang generation through voice release. New foreground
input can revoke the lease. The lease targets SGLang and leaves Basalt available.
Actual preemption/resumption, whole-turn quality and speech latency require
retained evidence. See
[Accelerator Telemetry and Latency Evidence Gates](ACCELERATOR_LATENCY_EVIDENCE.md#foreground-priority-inference-runtime-candidate-qualification).

### 3.1.1 Progressive conversational continuation

A simple turn has three legal fast conversational outcomes:

```text
complete enough now  -> complete_response -> normal closure after delivery
useful but tentative -> provisional_response -> Responsibility stays open
not useful/safe yet  -> silence/progress -> wait for deliberation or Evidence
```

`provisional_response` is not progress wording. It contains a real answer with an explicit
lower epistemic stance. It is allowed only when current bounded context independently
supports that answer and consequence policy permits tentative externalization. If a pending
Capability result is materially needed to know whether the answer is true, only prospective
progress or silence is legal until that Evidence returns.

The provisional decision may authorize one bounded continuation tied to the exact
Responsibility and presentation Activity. Runtime/Host may schedule that continuation
through the existing continuation/readiness mechanism but cannot choose its semantic
content. No recurring timer or open-ended thought loop is created. The continuation ends
when it produces a current semantic result; further cognition requires a new material
state/user event or another explicitly authorized bounded continuation.

The current result is reconciled against `InteractionContext.already_spoken` and exact
Interaction-Ledger delivery state by the same ordinary communication authority. Semantic
results are `silence`, a still-needed additive delta, intentional repetition, `repair`, or `retract + repair`.
Pending unheard speech may be superseded rather than verbally repaired. Delivered speech
remains append-only history. Host prevents duplicate delivery of the same Activity/submission;
text equality alone cannot suppress a new SC communicative Activity. Related same-turn speech facts
remain visible across sibling Goals without expanding the exact re-entry Goal/Work scope.

### 3.2 General Progress inside the Continuous Mind baseline

The implemented readiness paths establish one general invariant: a piece of
progress may advance when its own meaning, dependencies, risk, and authority are
sufficient, without waiting for unrelated cognition. The broader Continuous Mind
synthesis is now recorded in
[Goal-Driven Cognitive Architecture](GOAL_DRIVEN_COGNITIVE_ARCHITECTURE.md#414-continuous-mind-synthesis--compressed-architecture-baseline).
It deliberately does not introduce one runtime manager or persistent DTO for
each cognitive term.

The target Mind state is small: Stable Mind, unfinished Responsibility represented
canonically by Goal, selective Memory, and a bounded live Situation. Situation is
soft, revisable, mostly reconstructable cognitive state rather than another
authoritative fact store. Evidence/Interaction Ledger, existing Progress/Plan/
request/execution/outcome artifacts, and provider capability/runtime truth remain
the grounding/action substrate around that Mind state.

The executable turn state machine in this document records committed milestones;
it must not be mistaken for a wall-clock cognition pipeline. Meaningful new
Evidence may revise Situation, make an open Goal actionable, invalidate a Work
assumption, complete a responsibility or leave it open, or justify deeper cognition. The
reaction may be none, deterministic/local, fast, slow, or overlapping fast
progress plus slower reasoning. Open Goals wait for relevant state change rather
than being polled by a background thought loop.

When Situation or Goal meaning changes, existing downstream Work is reconsidered
for semantic compatibility rather than blindly invalidated by version mismatch.
Compatible Work survives; incompatible Work is revised, superseded, cancelled,
or replanned. Historical Evidence, trusted execution/outcome records, and already
delivered speech are never rewritten; correction proceeds forward.

The same separation applies to lifecycle. `planning`, `waiting_for_user`,
confirmation, `scheduled`, `running`, retry/recovery, provider failure, and
timeout are Work/runtime conditions. They are not the target Goal lifecycle
truth. An `ExecutionOutcome` records what happened in execution; a Goal closes
only through Responsibility reconciliation against its current meaning and trusted
evidence. A terminal Goal is not reopened by later conversation: a correction of a
closed outcome becomes a new Goal related to it.

Some later sections still describe the currently implemented Task/Goal lifecycle
projection using workflow labels such as `waiting`, `recoverable`, `failed`, or
`timed_out`. Those descriptions remain implementation evidence, not the final
ontology. The first cleanup slice in the Roadmap separates that runtime Work
state from canonical Responsibility state; `STATUS.md` remains authoritative for
what has actually landed.

Before adding new runtime state, first map the behavior onto Goal, General
Progress, Interaction Ledger/Context, CanonicalPlan, ExecutionOutcome, Memory,
Capability/provider state, and bounded live Situation projections. A new
first-class concept still requires an independently necessary lifecycle or
authority that those owners cannot express without information loss.

### 3.3 Person-authored turn and Situation-driven wake are different ingress

A persistent social Mind needs cognition that is not always caused by a person issuing a
turn. The architecture therefore distinguishes two sources without creating two Minds:

```text
person speaks to Chromie
  -> Gateway admission
  -> UMI Responsibility / WHAT
  -> ordinary Core cognition

trusted scene / person / interaction state materially changes
  -> source-specific adapter
  -> trusted Situation revision (+ exact audience when resolved)
  -> CognitiveOpportunity
  -> Social Cognition decides relevance / silence / exact interaction
```

The second path is not a hidden synthetic user message. It does not pass through UMI unless
a real later person-authored turn arrives, and it must not manufacture a Goal merely to fit
an existing Planner API. A Goal-free opportunity represents only "this may now be worth
thinking about". It can yield no Activity, continued observation, or a low-consequence
self-initiated Communicative Activity grounded in Situation provenance. If an actual
unfinished Responsibility or effectful HOW emerges, normal Goal/Planner/authorization
boundaries apply from that point.

Relational/situational salience is part of the same bounded semantic cognition, not a
Runtime policy table and not another model owner. Stable Mind, disclosure-safe
relationship/shared-experience Memory, current Situation, current audience, and actual
Interaction history may make one state change more relevant than another; the model reasons
about those facts together. Host code does not map `arrival`, `routine`, `busy`, relationship
labels, or other domain terms to `local|fast|slow`. There is still no periodic prompt asking
"what should I do now?" and no ambient semantic polling loop: cognition starts only from an
admitted trusted Situation revision. Family dominates ordinary data because it is Chromie's
primary living context, not because the runtime switches into a family mode.

Runtime still computes a transport-independent Situation signature for correlation and
delivery context. It excludes turn/revision/source-event identities but includes the exact
trusted audience because audience changes can legitimately change privacy and wording. The
signature is not a semantic decision or Evidence. Delivery-qualified Interaction history is
passed to the model so it can decide whether a prior response makes new speech unnecessary;
Host retains only exact mechanical duplicate-delivery protection.

The source-neutral Goal-free ingress now accepts one already-trusted source plus typed current
interpretations and optional exact `audience_refs`. It performs no person recognition,
relationship inference, audience guessing, scene semantics, or social classification. Those
remain source-specific adapter responsibilities below the Situation boundary.

The first Goal-free source slice is now implemented. `SituationRevisionObservation` and
`CognitiveOpportunity` may carry no Goal IDs only when an exact Situation digest and trusted
source provenance remain bound; the opportunity also carries bounded subject/source refs.
`orchestrator.runtime.situation.apply_goal_free_situation_opportunity(...)` admits that typed transition into
the same Core without fabricating a UserTurn or UMI/Goal state. `/social-cognition`
uses the shared interaction-planning contract; the old dedicated Situation endpoint
and DTOs are removed. SC may return silence, verbal acts or eligible wordless social
expression. Local readiness uses no model; unresolved Fast may delegate once, and
slow readiness directly uses the same Deep scope. Missing Deep reports failure;
complete decisions have no second review and Deep cannot recurse. All provenance,
subject, identity, delivered-repair and candidate checks precede Memory writes.
A newer source revision suppresses an older in-flight reply and Memory decision.
Source-specific scene/person/social adapters and target qualification remain open.

## 4. Gateway-to-Core contract

The Gateway emits a versioned `UserTurnEnvelope`. It is the only canonical
input object for a new Core turn.

Signal fidelity and semantic confidence are separate. ASR confidence/input usability
is Gateway evidence about what signal was captured; it may inform later cognition but
is not a confidence score for what the user meant. User Meaning Interpretation and Goal
Association own semantic judgment independently from that input-quality evidence.

Required fields:

- stable `turn_id`, `session_id`, and `conversation_id`;
- channel and receive timestamp;
- immutable original input;
- normalized input and language hint;
- bounded input-quality evidence;
- `ReflexOutcome`;
- an attention finding;
- source- and freshness-aware context references;
- one admission disposition.

The envelope deliberately excludes:

- ordinary Goal meaning or Goal IDs;
- Goal-Interpretation route/intent labels;
- selected Agents, tools, skills, or capabilities;
- a plan or authorization;
- an execution claim;
- response text.

An admitted envelope enters User Meaning Interpretation directly. The resulting
`CoreInterpretationResult` carries Responsibility evidence only and is converted into a
typed `CognitiveWorkRequest` for Goal Association and subsequent planning. No route/intent
compatibility projection is created or reconstructed on the maintained path. Suppressed, unusable, and reflex-only
envelopes cannot enter ordinary Core cognition.

The exact `original_input.text` is projected once and without truncation into the primary
UMI prompt. `CognitiveWorkRequest.source_turn_provenance` then computes a compact read-only
projection from the same envelope for GA and Planner; it is not another persisted copy.
The projection preserves the exact text and Host-verifiable digest while omitting the full
Gateway envelope. Planner receives the source turn ID, text digest and provenance
authority with the exact text; pre-GA Fast names UMI Responsibilities, while canonical
Fast/Deep names final Goals as WHAT authority. Visibility does not move
semantic authority: UMI owns current-turn WHAT, GA owns longitudinal association and
canonical Goal continuity, and Planner owns HOW from accepted Responsibilities/Goals. A
downstream mismatch is fail-closed evidence, not permission to reconstruct missing WHAT.
The complete outcome can own query details without duplicate classified bindings.
Planner may copy a required non-numeric string only when it occurs literally in both
its owning outcome and original source, or satisfies the existing typed grounding
contract. This check establishes provenance, not semantic correctness of the mapping.
Counts, measurements, activation and field-specific Goal updates retain typed evidence.

## 5. Goal understanding and planning

User Meaning Interpretation emits provider-neutral contextual Responsibility evidence, including
the proposed relationship to supplied Goals and bounded unresolved meaning interpreted
against any pending clarification. It does not create planning InformationGaps. The same
result starts GA, SC and Planner Work independently. The Planner owns execution-input
resolution; GA alone commits Goal relationships, and SC alone authors interaction.

```text
UserTurnEnvelope + shared context -> UMI
  -> GA canonical commit
  -> independent SC communicate / silence
  -> complete Planner Work
  -> exact Responsibility-to-Goal binding and immutable Plan validation
  -> required communication join, authorization and resource-aware scheduling
  -> correlated execution / playback Evidence and scoped cognitive re-entry
```

The one Planner produces a `CanonicalPlan`. User Meaning
Interpretation contributes provider-neutral Responsibility evidence; it does not author
response wording, Work, a Primary-Activity contract, Plan steps, execution lanes,
realization, exact Capabilities, executable arguments, or readiness flags. Whether
work or fresh Evidence is still needed is a Planner judgment over canonical Goal state,
current Evidence, and current Capability truth. Planner owns HOW; Goal
Association owns only canonical Goal continuity and commit. Planner model reasoning
then chooses semantic Work/Primary Activities, Plan steps, parameters, ordering, and
per-goal prospective outcomes. Deterministic
code checks schemas, capability
availability, source-effect bounds, resources, confirmation requirements, and
forbidden low-level controls. Validation cannot invent missing meaning or
rewrite the plan into a nearby action. Two mechanical normalizations are the only
changes to a Planner-authored Plan (`agent/app/planner_fast_validation.py`, recorded
as repairs): an Activity repeated identically, down to its `activity_id`, is kept
once (`drop_repeated_identical_activities`); and after validation, duplicate
Activities of one idempotent, side-effect-free Capability with the same Responsibility
ownership and the same effective arguments (after declared defaults) are collapsed to
one, with `depends_on` references to a removed twin redirected to the retained one
(`collapse_redundant_idempotent_read_activities`). Effectful, non-idempotent or
differently-argued Work is never touched.

The Planner owns complete bounded capability work. A terminal Plan whose
Goal grounding, exact Capability, arguments, deterministic safety/authorization, and
confirmation policy validate may commit directly to Trusted Capability Runtime
(Value Judgment gates only owner-listed reviewed effects); no reviewer stands between.
A contract/grounding failure stops that path and is never repaired by another planner.
Genuine ambiguity in Responsibility meaning belongs to Deep Goal Interpretation before
planning; the Planner may not repair or reinterpret it. Capability Work begins only
after the terminal Planner result has canonical Goal grounding and full validation.
A purely mechanical Planner DTO/schema failure may be regenerated once under the same
semantic meaning; a planning-grounding/coverage rejection is terminal and must not
trigger another semantic pass. A confidence number alone neither permits a bypass nor
requires another pass, and it never authorizes an effect.

### 5.1 One Mind: stable cached prefix plus bounded live projections

All cognitive stages belong to one Chromie Mind; separate model calls do not
create separate personalities or semantic authorities. Prompt/context projection
is therefore both a latency boundary and an identity-consistency boundary.

The Mind has a low-churn **stable layer** and high-churn **live projections**.
The stable layer contains owner-controlled state that normally changes only by a
deliberate configuration/content revision:

- Chromie's identity and self-concept;
- personality and interaction/expression style;
- worldview and values; and
- concise hard-boundary principles covering safety, authorization,
  evidence-truth, semantic authority, and strict prohibitions.

Where supported by Ollama/model serving, this stable layer should be arranged as
a reusable prompt prefix so prefix/KV caching can avoid repeatedly evaluating the
same Mind text. Cacheability is an execution optimization, not a new semantic
authority: changing the owner-controlled Mind invalidates the relevant cached
prefix. Identity/style remains relevant across cognition. Worldview and values
are also stable and cacheable, but a bounded role should reason over only the
portion it needs rather than receive a large active instruction burden merely
because the text is stable.

The live layer is projected by responsibility:

- Gateway Attention receives ingress/attention evidence and only the bounded
  interaction context required to decide admission; it does not need the full
  Goal graph or capability catalog.
- User Meaning Interpretation receives the admitted turn, bounded recent dialogue,
  active/recent Goal and Task progress, discourse focus, and enough capability
  semantics to recognize what kind of progress is being requested.
- Goal Association receives the richer Goal/Task/discourse view needed to decide
  continuity, reference, modification, relationship, or genuinely new work.
- The Planner receives the resolved Work plus only relevant exact Capability
  candidates, schemas, dependencies, resource/confirmation facts, and current Evidence.
- Planner state re-entry receives the existing Responsibility/Goal, bounded Situation,
  actual queued/running/terminal Work, exact Host-bound Evidence, already-delivered
  interaction delta, compact Stable Mind, and the exact originating wording as read-only
  source provenance. The request text and semantic projections remain restricted to the
  affected Goal subset, so whole-turn source wording cannot reintroduce a sibling. It may
  establish a word-free communication Need or genuinely new Work, but result contents cannot infer a new Goal or
  repeat the terminal Activity.
- Rich context reaches the one Planner as live context (Goal relationships, relevant
  long-term memory, environment, capability state, trustworthy evidence); its stable
  Mind prefix remains the same owner-controlled identity, worldview, values, style, and
  principles. Deliberate "should I act" reasoning belongs to Value Judgment.

Dynamic domain knowledge is not part of that stable layer. "Do not intentionally
harm a person or perform clearly prohibited conduct" may be a concise persistent
principle; answering whether a specific act is legal in a particular jurisdiction
requires current legal information to be acquired through the information
capability path with source and freshness evidence. The same rule applies to
weather, news, prices, schedules, current policies, and other externally changing
facts.

This projection rule applies to prompt design as well as data structures. The
stable Mind should be cache-friendly rather than re-tokenized as turn data, while
large history, catalog, evidence, memory, and world-state payloads remain dynamic
and are supplied only when the receiving cognition actually needs them.

## 6. Delegation model

Chromie uses manager-owned delegation:

```text
Core
  -> Agent/tool/Skill request A
  -> Agent/tool/Skill request B
  -> ...
  <- structured result A
  <- structured result B
  -> Core outcome reconciliation
```

Specialists may be implemented as Agents, tools, memory providers, or
Soridormi skills. Their implementation category does not change the contract.

Effectful requests and any request used directly as canonical Goal-completion
evidence remain bound to:

- the admitted turn;
- canonical plan ID and fingerprint;
- canonical step ID;
- one or more source goal IDs;
- exact skill identity and version;
- the exact canonical arguments and execution timing;
- the full committed SHA-256 identity of a versioned, non-empty declared output
  schema and bounded observation limits;
- timeout, cancellation, confirmation, and idempotency policy.

A bounded read-only acquisition that is allowed to start before canonical Goal
resolution is the narrow exception to the plan-first correlation shape, not to
evidence integrity. It must still retain the admitted turn identity, exact
capability and version, exact normalized arguments, committed output-schema
identity, provider/result provenance, cancellation/idempotency policy, and
timestamps. It may satisfy later canonical work only after deterministic exact
correlation establishes that the later Plan requested the same operation.
Otherwise it remains unused turn-scoped evidence and cannot complete a Goal or
silently replace the canonical request.

Independent work, physical or not, may run concurrently only when it has no
dependency and its capability and resource contracts allow it; otherwise Runtime
serializes it. A specialist
handoff is an implementation detail; it never transfers ownership of the user
conversation or final answer away from the Core.

## 7. Execution outcome contract

Execution results return through a versioned `ExecutionOutcomeBundle`. It is
constructed by deterministic joins over the immutable plan, committed
requests, and trusted `CapabilityResult` or provider evidence. It is never inferred
from generated speech.

The bundle contains:

- `outcome_id`, `turn_id`, and `interaction_id`;
- canonical plan ID and fingerprint;
- one evidence record per planned effectful request;
- exact plan-to-request correlation over step, skill, arguments, timing, and
  source goals, followed by exact request-to-result/trace correlation over
  request, skill/version, provider, trace, and timestamps;
- terminal status, a schema-validated bounded `ModelObservation` or explicit
  observation-unavailable state, reason, trace, and timestamps;
- one reconciled outcome per canonical goal;
- explicit missing or `not_run` results;
- aggregate status derived from the per-goal outcomes;
- separately identified provider postcondition evidence.

An absent result is `not_run` or unknown, never success. If cancellation
propagates before per-request terminal evidence is returned, the host
conservatively records each affected committed request as `cancelled` with an
unknown-start diagnostic rather than asserting it never ran. An unknown or
uncommitted runtime result fails exact reconciliation; only a result for an
explicitly committed `auxiliary_plan_activity` request may be excluded.
Pre-action speech and auxiliary Social Attention decoration do not satisfy an effectful
user goal. Provider postcondition evidence such as `safe_idle=true` may support
a safety claim, but does not by itself prove every requested goal completed.

Exact correlation/schema validity proves evidence integrity, not every higher-level
claim's sufficiency. Where a Goal depends on a factual postcondition, the registered
capability/evidence contract may require claim-specific observation classes,
provenance/trust domains, freshness/validity, or corroboration. Provider declarations
say what can be observed; owner-reviewed policy says what is sufficient; trusted
Runtime checks it mechanically. Qualified factual state feeds existing Fast/Deep,
Goal/Planner, or Reflection paths and does not create a third routing/trigger system.

Per-goal outcomes retain distinctions among:

- `completed`;
- `partial`;
- `failed`;
- `refused`;
- `timed_out`;
- `cancelled`;
- `not_run`.

Exact per-goal and per-step statuses are always retained. `partial` is used
only when completed work and unresolved work coexist. Heterogeneous outcomes
with no completed work aggregate conservatively as `failed`; that aggregate
does not erase the underlying `refused`, `timed_out`, `cancelled`, or `not_run`
records.

### 7.1 Specialist output and model-observation boundary

Before delegated work can be committed, its registered capability or provider
manifest must declare a versioned, non-empty output schema. An absent schema,
`{}`, or an unconstrained accept-anything object is not a valid declaration. A
capability with no domain payload still declares an explicit unit-result schema
with its terminal status and evidence fields. At plan-to-request commitment, the
host stores the full SHA-256 identity of the canonical output schema in a
closed, validated `CapabilityRequest` field; it does not copy the raw schema into
request metadata. At closure, the current trusted `CapabilityDefinition` schema is
usable only when its digest exactly matches that commitment. A missing
commitment, missing definition, changed or invalid schema, or an empty schema
produces `schema_unavailable` with a bounded reason and exposes no provider
payload. This also keeps Soridormi capabilities whose compatibility catalog omits an
output schema fail-closed.

Raw Agent, tool, memory, and provider output never enters a model prompt
directly. The trusted host first validates correlation and schema, then creates
a `ModelObservation` through a deterministic projection that:

- includes only allowlisted semantic result fields;
- enforces configured byte, character, item-count, nesting, and context-budget
  limits;
- redacts credentials, secrets, sensitive values, and provider-internal data;
- excludes binary payloads and raw motor, joint, actuator, torque, controller,
  bus, and other low-level robot fields;
- treats prompt-like text in tool output as untrusted data, never authority;
- records schema identity, provenance, validation status, and explicit
  truncation or redaction flags.

Only that bounded observation may reach Core reconciliation, replanning, or
SC-authored result communication. The retained audit record preserves the validation and
projection decision plus a content digest under the evidence-retention policy;
it does not make raw secrets model-visible. Schema failure, projection failure,
or an empty required observation fails closed with the typed `ModelObservationStatus`
(`schema_unavailable`, `schema_invalid`, `too_large` or `sensitive`; only `available`
reaches cognition as a payload).
Trusted terminal status may still be recorded, but the Core cannot invent the
missing payload or make a claim that depends on it. A provider's declared
non-completion (for Soridormi `completed: false` with a summary, such as a
resource or recipient the scene does not show) is evidence like a completion: the
adapter keeps only the declared fields, so the observation validates and the
reason can be said; the full provider payload stays diagnostic metadata.

## 8. Outcome reconciliation and speech contracts

Outcome reconciliation is a Core stage after execution. It:

1. verifies plan, step, request, and goal correlations;
2. updates goal state atomically with trusted evidence;
3. compares observed outcomes with goal success criteria;
4. decides whether each goal is completed, waiting, recoverable, failed,
   cancelled, or needs a bounded replan;
5. reactivates Planner with one immutable, version-consistent
   Goal/Evidence result bundle.

Streaming changes scheduling, not authority. Raw model-token deltas, partial JSON,
private reasoning, and incomplete sentences are not speech contracts and must never
reach TTS. In maintained cognitive apply, User Meaning Interpretation does not author speech.
The first early speech contract is a typed Social Cognition Communicative Act; the
Planner authors no words.
The Host may schedule that Activity as soon as its provider-free claim/effect boundaries,
turn correlation, cancellation generation, and Vocal transport contract validate; it
need not wait for Goal Association or unrelated later response fields. Goal
Interpretation and Planner have no parallel early-speech contract beside SC's Activity.

Current-turn Communicative-Act reuse is correlated by the exact speech-event
ID together with its turn, structured stage, purpose, commitment, source Goal
IDs, canonical Plan identity/fingerprint, delivery role, claim types, and
completion-claim restriction. An event created before
Goal Association remains explicitly unbound; the Host does not invent Goal or
Plan provenance after delivery. Once an event is Goal-bound, a later response
stage cannot reassign it to unrelated canonical Goals or a different Plan.
Generated or scheduled state is not delivery evidence; only playback-started or
completed state satisfies the audible act. A ResponseStage may reference a
pending event without synthesizing a duplicate, and Runtime may fulfill that act
once if the referenced event becomes `not_delivered`. Text equality is checked
only to preserve event payload integrity. Independent result, failure,
limitation, clarification, confirmation, progress, and completion stages retain
their own delivery obligations.

Speech registration, playback events and the Ledger preserve SC's original
`truth_stage`, any batched `truth_stages`, and `progress_kind`. Playback changes
delivery status, never those semantic facts. Reusing an Activity identity cannot
upgrade a pre-evidence receipt into a grounded answer or result. Missing historical
stage metadata remains unknown; it is never inferred from successful playback.

Cross-lane awareness is transported through the append-only `Interaction
Ledger`. Existing owners append only typed facts they are qualified to observe:
playback owns audible speech, Cognitive Runtime owns Goal/Plan decisions, the
Trusted Capability Runtime owns committed provider work and auxiliary-Activity
results, and `ExecutionOutcomeBundle` closure owns trusted Activity and
provider-backed Vocal outcomes. No entry edits or upgrades another owner's
evidence.

Before Goal Association, bounded continuity remains available to User Meaning Interpretation and
Planner. First, Gateway-admitted user turns are published immediately as accepted
dialogue history; this preserves references across overlapping turns without creating a
Goal or Task. Second, recent session events form volatile Interaction Context for Goal
Interpretation, Planner, and Goal Association. User Meaning Interpretation receives that
dialogue together with compact active/recent Goal and Task/progress projections.
Goal Association receives the richer bounded Goal/Task/discourse view. Within one
conversation, Goal Association is serialized at its semantic-state boundary; a
later association refreshes continuity after the association already occupying that
boundary commits. Refreshed dialogue is causally cut at the current admitted turn,
so later speech can inform a follow-up but can never flow backward into an earlier turn.
After canonical Goal IDs exist, Runtime projects only Interaction Ledger events
bound to those Goals plus explicitly unbound SC Communicative Activities from the same turn. The
Planner and other later cognitive stages receive the bounded
Goal-scoped projection to decide the
still-needed delta. Scheduled speech remains distinct from audible speech,
committed work remains distinct from terminal evidence, and a speech event can
never become execution or completion evidence.

The maintained result-scheduling contract distinguishes result evidence from
speech scheduling. Dedicated safety/control evidence may deterministically
pre-empt current output; an ordinary progress or result stage remains ordered
until an appropriate speech opening; internal-only evidence updates Goal/task
state without creating a speech stage. A newer ordinary turn or output-only
barge-in may invalidate already-playing or obsolete queued audio, but it cannot
make an independent Goal's later evidence-bound result stale. Only explicit
scoped cancellation, supersession, or a Core-authorized semantic interruption
may suppress that future result obligation.

### Goal meaning inheritance

UMI authors current WHAT. GA authors its relationship to canonical Goals. A new GA
model Goal contains only `source_responsibility_refs`, `related_goal_ids` and
`supersedes_goal_ids`, without a model-authored `description` or parameter table. The Host directly copies the one referenced UMI outcome
into canonical `description` and `success_criteria`; no second wording decision occurs.

For `modify`/`clarify`, `requirement_changes` identifies a target Goal, zero-based
`replace_requirement_indices` in its supplied `success_criteria` and current UMI source
refs. When criteria are absent, the retained description is one opaque requirement.
Empty indices add requirements; unselected entries remain. Only a complete current UMI
outcome may replace a whole requirement. Unsupported/incomplete meaning is not repaired
by Host concatenation or GA prose. `updated_description` is forbidden.

Retained typed `binding_changes` are an internal conservation contract, not
permission for the current UMI to author parameters. A new intent-only correction
that would leave incompatible old typed fields must use an explicitly sourced
replacement Goal. Internal binding selectors require exact retained source values. Overlapping paths, unavailable sources, conflicting named values,
out-of-range requirements and changed modalities reject; modality replacement uses the
existing explicit new-Goal/supersession contract. Requirement selection remains GA's
semantic responsibility; exact reference/field validation is not a proof of model quality.

The Agent materializes `goal_update.by_goal_id`, containing the supplied canonical Goal
fingerprint, selected indices, source turn identity, copied Responsibilities and binding
selectors. The Goal-state owner repeats validation against actual state before committing
description, success criteria, semantic fields and provenance together. The description
joins effective criteria for display; Planner receives the full criteria and Goal fields.
`metadata.requirement_sources` retains each effective requirement's accepted UMI record,
qualified by turn, or explicitly identifies a retained Goal/version when older stored
state has no UMI record. It never invents historical UMI provenance. `goal_revision_history`
retains each replaced Goal snapshot and its source update under existing Goal retention,
deletion and persistence rules. Existing resource identity, related/superseded Goal refs,
Work, progress and Evidence remain unless their owner explicitly changes them. A stale
or malformed update rejects atomically; it does not authorize another semantic repair call.

Both candidate-aware and no-candidate GA still use one primary invocation and the existing
mechanical DTO-repair policy. Candidate requirement context is lossless within its budget;
only exact duplicate text is omitted, and overflow fails explicitly. Full `merge`/`split`
state transactions remain unimplemented and reject. No new Memory store or Runtime queue
is introduced by this contract.

### 8.1 Pre-execution speech

For effectful work, the pre-execution response contract is prospective. It may
acknowledge the understood request, ask for confirmation or clarification,
state that a validated action is about to begin, provide a state-validated
progress update, or explain refusal/unavailability. It must not claim that a
tool found a result, an action completed, the robot is safe, or a user goal was
satisfied. Speech such as "I'm starting" requires committed execution state;
planning output alone is insufficient. Committed here means a validated, admitted Plan
that Runtime has released to start once this barrier speech begins playback; the
speech says the action is about to begin, never that it has started.

Pre-execution speech is never execution evidence and never closes an effectful
goal. A Plan carries no `response_text` or Communicative Acts (the Host rejects a
Planner-authored communicative decision); it may carry communication Needs alongside
executable steps when a conversational delta is still needed.
`chromie.speak` does not become a task-plan leaf. Social Cognition uses the Need, the
Plan and Interaction Context to author, reuse, or omit the exact Communicative Activity
according to what is actually new; the Host validates but does not rewrite it. A
non-effectful conversational turn
may move directly to `READY_TO_RESPOND`; its Core-owned answer is final for that
turn and is grounded in the admitted input and any validated context or retrieval
evidence, not in a fictional execution result.

An immediate acknowledgement may claim only hearing or evaluation. A proposal
or confirmation requires a validated plan and the applicable confirmation
state. Speech such as "I'm starting" requires committed execution, and a
progress update requires correlated runtime evidence. Cancellation invalidates
stages that have not begun; speech already heard remains delivery evidence.

### 8.2 Evidence-bound post-execution speech

Successful terminal results are retained as immutable Runtime facts. A result may
reactivate Planner for its exact affected Goals once the existing closure validates
its observation and establishes its committed completion policy. An independently
qualified information result need not wait for unrelated sibling Work. A completed
provider event that still lacks required postconditions waits for dispatch closure;
this includes a single body Capability whose post-execution status is not yet available.
Provider progress and failures retain their existing immediate re-entry. Aggregate
closure still collects the complete result set and provider postconditions; a qualified
sibling cannot claim another Goal's completion or bypass its qualification.

Incremental re-entry carries the original typed `ExecutionEvidence` together with
its source Plan ID and fingerprint in the existing Host-owned context projection.
The completed-Work guard checks that provenance, step/Goal/Capability ownership,
terminal observation and digest against the bounded result and re-entry scope.
A simplified execution-state summary alone cannot establish completed Work. The
scoped historical Plan projection is not a complete Plan to fingerprint again.
No aggregate bundle or sibling terminal state is invented before closure. A Goal's
acquisition guard releases only when all of its source steps are acquisitions with
proved completion. Any unresolved same-Goal sibling keeps that guard closed.

For direct terminal reporting, SC can cover the original pending answer
once its prerequisites are established. When the Planner re-enters and
declares a complete answer instead, its new Need belongs to a different
Plan. Host preserves both identities. For each answered Goal it joins the
addressed Need and played SC act to the Planner's completed dependencies
using the source interaction, Plan ID and fingerprint, steps and Evidence.
An early playback receipt waits for that execution outcome. A later
receipt is checked immediately. Neither receipt can replace the original
planning metadata. The outcome must establish completion, including
required qualifications. A read can support a context-grounded answer
citing the acquired Evidence. An action report requires post-evidence
delivery. Interruption, replacement or an incomplete match gives no credit.
[Regression coverage](../tests/test_planner_staged_progress.py) exercises
both orders.

After terminal results have been joined and every executable Goal reconciled, the Host
reactivates the one Planner with the immutable Goal/Evidence result bundle. The
Planner Goal/Evidence projection marks the completed prerequisite as satisfied
without forcing response-only behavior: Planner may establish an answer or input Need,
author genuinely new follow-up Work, wait, or remain silent. It may not
turn the same terminal Evidence back into a requirement to repeat the
completed Work. Planner, not a deterministic or model-backed post-execution composer,
owns the semantic next-Work / respond / clarify / limitation decision. Social Cognition
owns exact human-facing wording. Planner cannot treat the result as a new user turn,
reassign it to another Goal, or add execution authority; new follow-up Work that uses a
value-reviewed Capability not yet judged in the turn goes through Value Judgment before
it starts (VALUE-JUDGMENT-001). Post-execution Evidence
re-entry uses a dedicated minimal model-facing decision DTO that is deliberately disjoint
from both `CanonicalPlan` and the ordinary Planner model DTO; Host deterministically lifts
that validated decision back into the canonical Planner contract before the normal trusted
validators run. Historical Plan/Runtime envelopes are input provenance, never output
examples. No second model qualifies or repairs the semantic decision. Host validates
provenance and structured claim boundaries; SC owns delivery wording.

The compact re-entry Schema permits new Work when a verified acquisition completed
while its source Plan explicitly retained an unmet Goal obligation, as well as for
the existing recoverable-read path. This permission does not select the next action
or authorize replay of completed Work. A response decision must cite completed Work
Evidence correlated to that same Goal; materialization rejects missing or foreign
correlations instead of silently dropping the completed-Work dependency. The Planner's
structured-argument Schema uses the same Capability-owned `source_entity_type`
realization lookup as its Host validator.

The canonical Planner prompt preserves the request's response-language value for
both single-Goal and multiple-Goal plans. Internal English Goal descriptions,
Capability metadata, or provider results do not change the requested language
of user-facing completion speech. This is part of the same primary invocation;
there is no later translation call.

The final response must:

- cover every relevant goal exactly once;
- distinguish success, partial completion, failure, timeout, refusal,
  cancellation, and `not_run`;
- include useful trusted tool output when present;
- avoid internal IDs and implementation narration;
- make no completion, observation, memory, movement, or safety claim without
  matching evidence;
- treat missing historical evidence as `unknown` unless the relevant collection and
  retention policy establishes complete closed-world coverage; ordinary response
  wording must be able to say that Chromie cannot confirm or rule something out;
- be emitted once for the reconciled interaction.

Only speech with a completed delivery result is added to model-visible
conversation history. The same rule applies to host confirmation and recovery
prompts: a scheduler, provider, or playback-start failure cannot create an
assistant turn that the user never heard. When re-entry follows earlier delivered speech,
the model-facing bounded context must preserve exact delivered Activity identity and
wording so the same communication authority can decide whether new meaning is unchanged,
additive, contradictory, or worth intentionally repeating. Host reuses the same Activity's
scheduled/completed delivery and rejects changed wording under that identity. A new Activity
may carry the same words. Started speech remains pending; interrupted or partially played
speech is retained as such and cannot certify the whole utterance or close its speech Goal.
All chunks must complete, including playback that finishes before Activity registration.
For resolved speech-only Responsibilities needing continuity, with no pending speech
value review, Host projects existing WHAT into UMI-owned answer Needs before Goal IDs
exist. SC's primary result owns covered/pending; an act's function or broader source
refs do not replace that accounting. Once GA supplies fresh speech Goal IDs, Host joins
their complete source sets to fully delivered covered acts. Several acts may complete
one Goal, and separate Goals remain independent. Explicit pending answers cannot hide
a later cognition failure. Unresolved meaning questions retain their existing reply
semantics; receipts do not complete task Work, information Goals or withheld answers.
Playback start remains a separate action-start barrier for a Planner-required
pre-action need or a confirmation prompt (never for optional speech); voice-resource release alone is
not complete-delivery evidence. Deferred delivery preserves the original speech owner
separately from the physical playback session; both remain bound to the same exact attempt.
An interrupted Activity is retained without automatic whole-utterance replay; Planner
may author a new Activity when a repetition or repair is needed.

Delivered post-execution tool speech is retained with a Host-authored
evidence-bound marker plus its source Goal and Canonical Plan IDs. A later turn
may use that bounded user-visible dialogue to interpret or restate the same
terminal Goal, preserving its measurements and conditions exactly. The
verified-tool index alone contains no result facts and cannot authorize a
direct external-fact response; without matching delivered dialogue, the plan
must retrieve exact evidence, perform a fresh read, or escalate.

Post-execution meaning is Planner-owned. Host closure retains trusted Evidence,
Goal/Work updates, and mechanical completion qualification; if Planner re-entry
is unavailable, the Host keeps those facts and emits no invented result sentence.
Failure cannot erase Evidence or turn an uncertain result into success.

### 8.3 Recovery is ordinary post-Evidence planning

### Restart revalidation is fresh cognition, not Work replay

When durable task storage restores an unfinished Goal, the Host marks its prior
Runtime binding `runtime_revalidation_required`. The previous request IDs, provider
state, confirmation, and Plan are not current truth. For Goals recorded by the
current runtime, the durable record also keeps only the exact Goal-scoped Goal
Interpretation Responsibility provenance needed to recover the original WHAT.

After service readiness, if a restored Goal has a prior provider-backed Capability
binding, the Host obtains a fresh provider/catalog projection. Only then may it
create `CognitiveOpportunity(trigger=provider_state)` and re-enter the same Planner
with the durable Goal, original Responsibility provenance, and fresh provider
truth. Planner decides whether to produce new Work, establish a communication Need, wait, or remain
silent. The old Plan is never dispatched. Once Planner has successfully consumed
the fresh state, the stale request/Plan binding is invalidated before any newly
planned Work is recorded. Missing original Responsibility provenance or unavailable
fresh provider truth fails closed and leaves the Goal recoverable for a later user
turn; the Host does not reconstruct or guess a replacement Responsibility.

Effectful Work produced by this re-entry still obeys Value Judgment
(VALUE-JUDGMENT-001: a reviewed Capability not yet judged in the turn is judged before
it starts; one already judged reuses its verdict) and the normal confirmation
boundary. Internal provider-state cognition cannot auto-confirm a body or other
confirmation-requiring effect; if fresh Planner Work requires confirmation, the
normal Confirmation Dialogue is staged again against the newly planned request.

A recoverable embodied failure is not a Host-created child plan. Runtime records
the exact failed Activity and bounded provider-declared recovery facts
(`recoverable`, `retryable`, or `failure_class`) as Evidence. Those facts are not
a retry recommendation or authorization. The same Goal/Work/Situation snapshot
then re-enters Planner, which may choose a retry, a different Activity, a
clarification, waiting, or no new Work.

Any new effectful Activity authored by Planner receives ordinary fresh request
identity and must pass the same confirmation, Runtime validation, and Soridormi
preflight/safety boundary as every other physical Activity. Completed sibling
Work remains completed and cannot be replayed merely because a different step
failed. Host does not synthesize retry Plans, retry request IDs, or recovery
confirmation wording.

## 9. Stop, cancel, and emergency input

A stop command is both input and control:

```text
receive stop input
  -> create stable turn identity
  -> revoke stale approvals synchronously (scope-dependent; see below)
  -> begin deterministic cancellation before model work
  -> for embodied emergency, dispatch the dedicated Soridormi E-stop contract
  -> retain ReflexOutcome and provider cancellation evidence
  -> reconcile affected goals as cancelled, recoverable, or uncertain
  -> only when the turn also carries residual meaning admitted to the Core,
     optionally speak one concise evidence-grounded acknowledgement
```

A pure stop or emergency command bypasses cognition entirely, so nothing speaks:
the stop itself is the response. Its receipt and any failed or unavailable E-stop
evidence are retained in the conversation record; there is currently no fixed
spoken warning for an unverified pure E-stop.

The Gateway and host implement this recognition and control path
deterministically; no LLM decides whether to send, delay, override, or resume
it. When the stop's scope revokes a pending approval, it is revoked before the first
await: an `embodied_motion` stop revokes the whole token when any confirmed request is
motion-bound or cannot be classified, broader scopes always revoke it, and
`output_only` or `media_output` (for example "stop talking") preserve it. A following turn
cannot cancel an active protective-reflex lifecycle. Recording and final
response never delay stopping. A later semantic stage may clarify what was
affected, but it cannot undo the stop or silently resume work.

The first operational phase dispatches output invalidation, scoped runtime
cancellation, and dedicated E-stop work concurrently, with safety operations
scheduled before audio teardown. A blocked playback/device lock therefore does
not delay the runtime cancel or E-stop dispatch. Dispatch failures, provider
cancel failures, and E-stop evidence stay separate; safe idle still requires
its own trusted Soridormi postcondition.

`global_emergency` additionally cancels every unfinished host interaction
workflow, including preflight work that has not registered a runtime request.
That host sweep still runs if scoped runtime dispatch fails, preventing an
older interaction from starting after the emergency turn. The cancellation
receipt preserves the interaction-qualified host task requests.

Cancellation is bound to execution scope, not to whichever goal happens to be
most recent in memory:

- `output_only` selects speech-output requests in the bound interaction;
- `embodied_motion` selects requests whose trusted capability definition
  declares a physical-motion effect;
- `current_interaction` selects every unfinished request in the foreground
  interaction;
- the runtime-level `specific_goal` contract requires exact authoritative goal
  IDs, committed plan ID, and fingerprint, and selects only structured
  skill/effect requests wholly owned by those goals;
- `global_emergency` selects every unfinished runtime request, cancels every
  unfinished host interaction workflow, and additionally dispatches the
  dedicated Soridormi E-stop path for embodied execution.

The trusted runtime applies a scope to both running and queued work. It records
running cancellation separately from `cancelled_before_start`, leaves completed
work unchanged, and returns the selected request, interaction, and goal IDs.
Independent unselected work continues; existing sequencing, dependency, and
required-delivery barriers still apply. Selected non-interruptible work and
provider cancellation failures remain explicit unknown/not-stopped evidence. A
request shared by targeted and untargeted goals is a deterministic scope
conflict, not permission to cause an unreported collateral cancel.

The host now reconciles every fixed-reflex receipt through Conversation State in
one transaction. Exact request bindings close a Goal only when all of its
remaining committed work is proven cancelled. Domain-limited cancellation may
leave a Goal `recoverable` with unaffected work still pending; provider failure,
non-interruptible work, an unselected request under a broad scope, or a
Host-preflight cancellation with unknown start state produces
`cancellation_uncertain` instead of a false success. `output_only` may stop
pre-action speech without changing the embodied Goal whose execution request was
not selected. The receipt, request statuses, remaining request IDs, scope
widening, and uncertainty reasons stay attached to the Goal and its pending
execution record.

The confirmation dialogue normally owns one token for a whole staged response.
Fixed reflex scopes remain conservative: `output_only` preserves that token,
while a motion stop revokes the whole token when any confirmed request is
motion-bound or cannot be classified safely. That synchronous revocation is
committed with the broad runtime receipt in the same Conversation State
transaction, so Goal state and confirmation records cannot independently claim
different outcomes. Named `specific_goal` cancellation of a Goal in a pending
multi-Goal confirmation revokes that token as a whole after the cancellation
evidence and Goal-state transition commit. The host creates no narrowed child
plan, replacement confirmation wording, or "continue the rest" sentence; the
cancellation Evidence re-enters the Planner, which decides what still-open
sibling Work should happen next and stages a fresh confirmation if that Work
needs one. A request or plan step shared by targeted and preserved Goals is not
separable and fails closed.

For non-urgent named cancellation, Goal Association identifies the target Goal
IDs; the Core resolves semantic Goal IDs only.
The trusted host maps those IDs to the exact active interaction, committed plan
ID and fingerprint, then dispatches `specific_goal` to Trusted Capability Runtime. Goal state
is mutated only after the host validates one exact receipt for every
execution-bound target, including selected requests and any stale, shared-owner,
non-interruptible, provider-failure, dispatch-failure, or provider-widening
evidence. The validated target cancellation, coaffected Goal transitions, and
confirmation-token revocation are committed through one Conversation State
transaction plus a compare-and-swap of the prepared token without an intervening
await. State-only Goals may close without runtime dispatch. If runtime/provider
cancellation was attempted but receipt reconciliation or durable Goal-state
commit cannot be verified, the user-facing result is explicitly uncertain; the
host must not claim the action never started or the Goal was cancelled. Current
Soridormi motion cancellation is global-domain, so a specific physical target
may widen to `embodied_motion`; every coaffected request and Goal is retained in
the receipt and reconciled rather than reported as exact isolation. A coaffected
sibling whose responsibility stays open becomes `recoverable`, and the same
cancellation Evidence re-enters the Planner for it from its retained Goal
provenance, so the Planner decides whether to resume, re-plan, or report it.

Goal-owned cognitive speech now carries source Goal IDs and exact plan identity
into its runtime request. Unfinished speech can therefore participate in named
cancellation. The maintained local output provider owns a shared playback
resource, so provider cancellation may widen a target to `output_only` and
abort all coaffected pending or active output; the receipt records that
widening. Already completed or already heard speech cannot be retracted.
Likewise, `embodied_motion` remains scoped to the host execution ledger. Only
`global_emergency` independently dispatches the dedicated Soridormi E-stop for
motion outside or stale relative to that ledger.

Recognizing an emergency-stop phrase and entering generic cancellation is not
proof that a dedicated Soridormi E-stop ran or that the robot reached safe
idle. For embodied motion, Soridormi alone owns controller-level stop/E-stop
execution and the resulting safe-state postcondition. The host must use that
dedicated contract for an embodied emergency; generic task cancellation is not
a substitute. The current host dispatches the dedicated E-stop, retains success, failure, or
unavailable evidence in the cancellation receipt, and atomically reconciles
ledger-bound Goal cancellation separately from the safety postcondition. A Goal
may be cancelled while `safe_idle_verified=false`; this records the user's
cancelled work without inventing a controller-safe-state claim. The Core owns
any spoken acknowledgement and cannot overrule Soridormi's safety authority. E-stop and safe-idle claims require explicit correlated Soridormi
evidence.

## 10. Failure and loop limits

The loop is bounded:

- at most one mechanical DTO regeneration, and only at a stage whose own contract allows it
  (GA's container repair); the Planner never regenerates and fails closed;
- no same-tier semantic replan budget;
- explicit tool and provider timeouts;
- cancellation propagated through the host and provider;
- no unlimited Agent handoff or tool-call loop;
- no automatic retry of material physical work;
- no final completion claim from prospective planning output;
- ordinary newer turns preserve independent in-flight work rather than
  preempting it;
- no stale final response after explicit control or a Core-authorized decision
  preempts an interaction.

Failures remain attributed to their earliest responsible boundary:

- Gateway/admission;
- goal association;
- Planning;
- deterministic validation or authorization;
- Agent/tool/provider execution;
- outcome correlation and reconciliation;
- final SC communication or delivery.

## 11. Observability

The loop records contracts and decisions, not hidden model reasoning:

- `UserTurnEnvelope` identity, quality, reflex, attention, context references,
  and admission;
- Goal Association and canonical goal IDs;
- planner tier, plan fingerprint, validation, confirmation, and commitment;
- delegated request identities and source goal IDs;
- every execution result and missing result;
- declared output-schema identity and validation outcome;
- model-observation projection policy, size, redaction/truncation flags, and
  content digest, without logging raw secrets or low-level control fields;
- per-goal reconciled outcomes;
- replan, clarification, or terminal decision;
- final response claims and delivery result;
- cancellation and provider postconditions.

The runtime records direct/Fast/Deep path classification and the reason for a
Deep invocation. Session evidence also records TTS request, first PCM, and
playback events, but the qualification trace still needs one correlated
first-valid-speech-commitment boundary plus model queue/evaluation and
contract-repair count/duration before it can support an end-to-end response-
latency claim. Do not infer those missing slices from unrelated timestamps.

One trace should answer: what entered, what Chromie understood, what it planned,
what was authorized, what actually ran, what evidence returned, how each goal
ended, and why Chromie said the final words.

## 12. Implemented boundary and retained contract names

The contract-first loop baseline is implemented:

1. `UserTurnEnvelope` is built and dual-recorded;
2. the Cognitive Gateway projects only admitted envelopes into the Agent-owned
   Goal-Driven Cognitive Core;
3. configured authoritative lanes use Goal Association, canonical planning,
   deterministic validation, and manager-owned delegation;
4. committed requests bind exact plan/step/skill/arguments/timing/schema
   identity;
5. `ExecutionOutcomeBundle` joins results and traces to the immutable plan,
   retains exact per-goal states, and commits them to goal state;
6. bounded schema-validated `ModelObservation` values are the only provider
   payloads visible to Planner post-Evidence Work and SC communication;
7. ordinary overlapping turns retain independent lifecycle identity, while
   explicitly cancelled, superseded, stale-output, or recovery-waiting turns
   retain their evidence and suppress only invalid late final speech;
8. recoverable embodied failures and partially cancelled confirmations re-enter
   the Planner from Evidence; the Host creates no child plan.

The five Gateway responsibilities remain logically distinct even when co-deployed.
The Core uses typed User Meaning Interpretation and `CognitiveWorkRequest` contracts; no
route/intent compatibility projection remains in the maintained path.

The maintained external cognitive endpoint is `chromie-agent`
`POST /cognitive-core/interpret`. There is no `/route` compatibility API or
independent User Meaning Interpreter service.

## 13. Acceptance boundary

Required Level A cases include:

- a direct question becomes one admitted turn and one final answer;
- a mixed-language compound request preserves and covers every goal;
- independent tool results are correlated and summarized once;
- one success plus one failure remains a mixed result;
- a missing provider result becomes `not_run`;
- propagated cancellation with unavailable per-request terminal evidence stays
  `cancelled` with unknown-start diagnostics rather than becoming `not_run`;
- an uncommitted runtime result fails exact reconciliation;
- an absent, empty, or wildcard output schema fails closed before its result can
  become model-visible;
- oversized, secret-bearing, binary, prompt-like, or low-level robot output is
  bounded or redacted before the Core observes it;
- pre-execution speech cannot claim a result, while post-execution speech can
  claim only reconciled evidence;
- a timeout, refusal, cancellation, or stop never becomes completion;
- an unknown goal, step, request, evidence ID, or stale fingerprint fails
  closed;
- final Communicative Activity emits no skill or action;
- an independent ordinary newer turn does not cancel earlier work;
- explicit deterministic or Core-authorized interruption suppresses stale final
  speech only within its effective scope;
- an undelivered confirmation, recovery, or final response does not enter
  model-visible history;
- an embodied emergency dispatches Soridormi's dedicated E-stop contract;
  generic cancellation cannot support an E-stop or safe-idle claim;
- dedicated E-stop and safe-idle claims require explicit correlated Soridormi
  evidence.

Current Level A requirements enforce that a grounded greeting or direct speech-
only answer invokes no Planner and emits one answer; complete bounded
capability work terminates at the one Planner pass when validation accepts it. Runtime latency and physical-audio claims still
require their separately retained target evidence.

Level A and unit tests prove contract behavior only. Provider-backed live-text,
simulator, microphone, and physical-robot claims require their corresponding
retained evidence. Current evidence status is reported in
[STATUS.md](STATUS.md).
