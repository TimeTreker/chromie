# Goal-Driven Cognitive Architecture

[Personal Mind · 个人认知与持续生活（中文）](#personal-mind)
records the reviewed design direction. Current authority and delivery gates remain in force.

## Accepted communication authority

The [Social Cognition amendment](PROJECT_CHARTER.md#social-cognition--accepted-target-2026-09-14)
defines the authority for ordinary communication. Interaction is a primary
cognitive responsibility with independent value, including substantive discussion
when no action task exists. UMI owns WHAT, GA owns canonical continuity, Social
Cognition owns whether/when/how to communicate, and Planner owns Work HOW.
The Planner gives out the plan only: Work and word-free communication Needs. It
never authors wording, Communicative Acts, progress speech, greetings, confirmation
text or presentation. Social Cognition decides how to interact with the person from
all the context, including Chromie's identity settings in the Mind profile, and
authors every user-facing word, including the optional startup greeting.
All use the same existing Mind, Memory, Situation, Goal, Work and Interaction
truth; a separate inference task creates no separate personality or truth store.

The target architecture separates **cognitive orchestration** from **execution/compute
scheduling**. The model-facing cognitive owner decides which existing cognitive authorities
are useful next from the accepted state; Runtime does not derive that decision from
`output_mode`, task category, keywords, confidence thresholds, or another deterministic
semantic router. A complete UMI result may request GA and Planner when its understanding warrants
those non-standing branches. Every fresh admitted addressed turn mechanically starts
SC as a standing interaction responsibility; SC activation is not a UMI request.
Requesting an authority grants none of its semantic power to UMI: GA still authors
Goal continuity, Planner still authors HOW, and SC still authors interaction.

Trusted Runtime owns the mechanical half: source/version integrity, task lifetime,
dependency waits, stale-result rejection, compute admission, priority/pre-emption,
authorization, confirmation, safety, resource arbitration, provider execution, and exact
Evidence. It may hold an Activity or model transaction because one of those prerequisites
is not satisfied; it must not infer that a cognitive role is semantically necessary.

This is **progressive cognitive commitment**. A branch advances as soon as its own
information dependency is sufficiently resolved, without waiting for unrelated branches.
Optional acknowledgement cannot gate already-grounded planning. A well-grounded observation
need does not wait for GA to discover a possible long-horizon motive. Conversely, early
planning never implies early effect permission: only explicitly qualified side-effect-free
safe reads may execute before canonical Goal binding; effectful Work remains prepared.
When GA, Evidence, Situation, or later user meaning materially changes the relevant state,
the Planner receives the current Goal plus actual queued/running/completed/cancelled/
provisional Work and decides the remaining Work delta rather than starting from an empty
world. Identity-only binding may remain mechanical when no Work judgment changed.

New trusted state may reactivate the appropriate owner without requiring every event to run
every role. One primary result per distinct authority remains required; neither role is a
reviewer or repairer of the other. See the
[target lifecycle and source inventory](COGNITIVE_TURN_LOOP.md#social-cognition-lifecycle).

**Implementation boundary:** SC now owns the shared interaction transaction for
ordinary turns, required communication and trusted Situation wakes. Planner model
outputs are word-free Work decisions. The [status record](STATUS.md#social-cognition-migration)
owns validation and deployment claims; source integration alone does not prove
native-model reliability, latency or physical behavior.

The model-driven orchestration amendment is implemented across initial UMI fan-out, post-GA
activation, and trusted internal state-transition re-entry. UMI and GA author their bounded
next-cognition requests directly; internal Evidence/provider/time/restart/Situation transitions
use the narrow Cognitive Activation role. Runtime still owns mechanical admission/scheduling
and effect boundaries. Native model quality, latency, and physical behavior remain qualification
questions rather than source-architecture claims.

## Provider-neutral resource acquisition and delivery

Physical fetching and external-information retrieval share one semantic responsibility: acquire a requested resource and make it available to the recipient. `SemanticGoal.resource_responsibility` carries this provider-neutral meaning. Goal Association never names Soridormi, a website, or another provider; the Planner selects an exact registered capability from declared semantic scope, and the Trusted Capability Runtime invokes the owning peer Provider. See [Resource Acquisition and Delivery](RESOURCE_ACQUISITION_AND_DELIVERY.md).


Status: Maintained architecture constitution
Scope: Chromie cognition, planning, interaction, validation, and execution
Implementation state: the maintained Goal Association, planning, validation, trusted
execution, terminal-Evidence correlation, and Planner re-entry path is implemented. Exact
immutable plan/request/result correlation and per-Goal `ExecutionOutcomeBundle` truth feed
typed Evidence; ordinary result meaning returns to the same Planner rather than a Host
status-to-sentence composer. The upstream boundary migration is also implemented: five
explicit Cognitive Gateway modules complete admission before ordinary User Meaning Interpretation,
the frozen version 1 `UserTurnEnvelope` is required at Core entry, and a Core-owned
interpretation result carries only provider-neutral Responsibility evidence plus bounded
confidence/unresolved meaning. No route/intent compatibility projection exists on the
maintained Core handoff. Retained source-bound live-text and MuJoCo evidence remains open.


## One Core, two execution lanes, and SC-owned social expression

The Goal-Driven Cognitive Core remains the single semantic authority. The
maintained runtime has two execution lanes: **Vocal** and **Activity**. Social
Attention is not a third lane or another cognitive stage. It is a behavior domain
from which SC may choose optional embodied expression around its communicative act.
Accepted decoration executes through Activity with explicit auxiliary metadata
and no Goal-completion authority.

Planner may author explicit best-effort lane coordination only between Vocal
and Activity around parallel Canonical Plan work. SC owns optional `auxiliary_activities[]` in its primary interaction result; it never reopens the Work Plan.
Social Attention never appears in `LaneCoordinationGroup`,
never authors response text, and never owns a user Responsibility. Provider metadata and the Trusted Capability Runtime remain
authoritative for physical overlap. Soridormi is a peer Capability Provider
below Activity and owns subtle-expression/body concurrency and physical safety
arbitration. See
[Execution Lanes and Coordination](EXECUTION_LANES_AND_COORDINATION.md).

## 1. Purpose

Chromie has migrated its maintained semantic-planning path from a skill-routed
interaction system to a goal-driven cognitive runtime. This document defines
the Goal-Driven Cognitive Core and the principles and contracts that current and
future Gateway, User Meaning Interpretation, Agent, memory, planning, social interaction,
and execution work must follow.

The central change is simple:

> Chromie plans to satisfy user goals. It does not merely match utterances to
> skills.

This document is intentionally more stable than any individual prompt, model,
service, or implementation. Models, prompts, and internal modules may change.
The cognitive invariants defined here should change only through explicit
architecture review.

The Cognitive Gateway is immediately upstream of this Core. It owns normalized
turn ingress, urgent deterministic protective reflexes, and bounded
attention/admission review. It must preserve the original turn and relevant
control evidence, but it does not own user-goal meaning, decomposition,
planning, semantic agent coordination, outcome synthesis, or response
composition. Those belong to the Goal-Driven Cognitive Core.

User Meaning Interpretation is an Agent-owned WHAT stage inside the Goal-Driven Cognitive
Core. It receives an admitted `UserTurnEnvelope` projection and emits only
provider-neutral Responsibility evidence with complete material meaning, bounded
confidence, and unresolved meaning. It does not emit `route`, `intent`, response
wording, Activity/Work/Plan contracts, Capability/provider identity, executable
arguments, or authorization. Planner is the first HOW owner; Goal Association
alone owns canonical Goal continuity when that continuation is required.

The executable state machine that carries one admitted turn through specialist
delegation, trusted observations, per-goal reconciliation, and a final response
is defined in [Cognitive Turn Loop](COGNITIVE_TURN_LOOP.md). This constitution
defines what cognition must preserve; the loop document defines when each
contract is produced and consumed.

The cognitive constitution applies Charter requirements `PLANNER-AUTHORITY-001` and `ASYNC-COGNITION-001`.

## Canonical human-like cognitive flow

The [Project Charter](PROJECT_CHARTER.md#mission) owns the canonical diagram. The
Core is intentionally **event-driven and readiness-driven**, not a fixed serial
pipeline. Its compact cognitive spine is:

```text
Person / World
      │
      ▼
Cognitive Gateway
      │
      ▼
User Meaning Interpretation
      │
      ▼
Responsibility / WHAT
      │
      ├──────────────┬──────────────────────────┐
      ▼              ▼                          ▼
Social Cognition  Goal Association      Planner when WHAT
immediate social  continuity check      already contains Work
interaction          │                         │
      │              ├─ non_goal ──> done      ├─ unmet need ──> library search, same Planner
      │              │                         │
      │              └─ canonical Goal ────────┤
      │                                        ▼
      │                                  Plan / Activities
      │                                        │
      └────────────────────┬───────────────────┘
                           ▼
       Trusted Capability Runtime
                 │
                 ▼
              Provider
                 │
                 ▼
       asynchronous Runtime event
                 │
          ┌──────┴──────┐
          ▼             ▼
      Work state     Host validation
                        │
                        ▼
                    Evidence
                        │
      Responsibility + Goal + Situation
             + Work + Evidence
                        │
                        ▼
              CognitiveOpportunity
                        │
                        ▼
                  Planner re-entry
                        │
             0..N Activity changes
             or no new Activity
```

The architecture separates four questions that must not collapse into one callback:

- Runtime/Provider events report **what happened**.
- Evidence records **what is true** after trusted correlation and validation.
- Responsibility/Goal state records **what remains owed**.
- Planner decides **what to do now** from the bounded current state.

This state view is reconstructable context, not another persistent Mind object or
manager. A `CognitiveOpportunity` is an ephemeral readiness signal tied to exact Goal
and Evidence provenance. It may reactivate Planner, but it owns neither the Goal, the
Evidence, nor the resulting action. Planner may author body/tool/information Work, reuse/cancellation/replacement,
communication Needs, waiting, or no new Work. SC independently authors interaction.

Goal Association is used when person-authored semantics need canonical continuity. A
Runtime result is not a new utterance: exact request/Activity/Goal provenance already
identifies its responsibility scope, so terminal Evidence normally re-enters Planner
directly. Likewise, comparing a changed Goal with already queued/running/completed Work
is simply one Planner operation. **`Work Reconciliation` is not a mandatory cognitive
stage or separate semantic authority.**

There is one Planner (PLANNER-AUTHORITY-001). It
produces a complete detailed Plan whenever HOW is clear. Depth comes from what it acquires:
library contracts through need-first search, Evidence through staged re-entry, or the
person's input through clarification. A Responsibility it cannot fulfil now is an honest
`unavailable` outcome beside its siblings' Work. Separately, a valid provisional conversational
Activity may keep its Responsibility open and authorize one bounded communication-only
SC continuation. Its deeper invocation retains the communication-only contract and
gains no Work authority; it uses the same SC communication authority. The depth label
never changes the input contract's permissions.

A safe, side-effect-free read may begin before Goal Association finishes when the
Capability contract explicitly permits it. Later Goal continuity, Runtime state, terminal
Evidence, failure, timeout, dependency readiness, or another material Situation change can
create a new opportunity. No ordinary progress tick, heartbeat, audio chunk, or queue-size
change should wake cognition merely because an event exists.

When terminal Evidence arrives, Planner is not constrained to "say the result." It may
answer from Evidence, decide that genuinely new Work is now necessary, or make no new
outward change. Newly scheduled Work returns to the same Trusted Capability Runtime; its
terminal event may later create another opportunity. The Activity that just completed must
not be repeated merely because Planner was reactivated.

### Human-like does not mean perfectionist

Normal people do not run an independent reviewer after every obvious thought.
They act quickly when meaning is obvious and the cost of a small mistake is low,
and they deliberate when uncertainty is real or the consequences matter. Chromie
therefore treats a model's numeric confidence as one signal, not as an escalation
authority. `hello` is still an obvious low-risk greeting even if one model run is
poorly calibrated; an ambiguous destructive write or uncertain physical action is
not cheap merely because its confidence happens to exceed a threshold.

The governing question is:

> Is the remaining uncertainty important enough to justify deeper cognition?

Do not turn that question into another elaborate deterministic scoring system.
The semantic model owns the ordinary judgment from meaning, bounded context,
risk/effect information, and current responsibilities; trusted code contains
hard safety/authorization boundaries.

### Fast and Deep are depths of one Mind, not reviewer and repaired output

Fast and Deep have the **same Goal-Interpretation authority**. Their boundary ends
at provider-neutral Responsibility evidence plus optional immediate conversational
progress. Neither depth may author Work, Primary Activities, Plan structure,
execution lanes, realization, Capability selection, executable arguments, provider
requests, or authorization. Deeper cognition may improve understanding; it may not
widen the layer's authority.

Fast cognition handles obvious, inexpensive, locally understandable meaning. Deep
cognition receives authoritative source meaning and broader context when the task
is genuinely uncertain, consequential, dependent, novel, or long-horizon. Deep
is not an editor for Fast JSON and must not become `review(FastOutput)`.

A semantic failure should therefore cause one of four things: accept nothing and
fail closed; ask a genuine user-resolvable clarification; escalate once to the
designated deeper cognition from authoritative source meaning; or, where a
specific bounded proof transaction exists, reconsider once from source. Rewriting
previous model output repeatedly is not cognition.

A purely mechanical DTO/schema failure is different. The same stage may
regenerate the same representation once under the same meaning and schema. That
is retransmission, not semantic repair. No repair-of-repair follows.

### Progressive cognition may speak before it is finished

Human-like responsiveness is not equivalent to choosing one model depth up front and
waiting for a final immutable answer. For a provider-free, low-consequence conversational
Responsibility, current context may already justify one useful answer while uncertainty
still justifies further reasoning. Chromie may therefore commit a substantive
`provisional_response`, keep the Responsibility open, and continue one bounded
owner-preserving deliberative pass. This is **Progressive Cognition**: speech is an
externalized current judgment, not proof that cognition has terminated.

The continuation is not another semantic manager. It owns no durable belief state, Goal,
Work mutation, Evidence, or independent wording channel. It consumes the same
Responsibility, Situation, Memory, Evidence, and Interaction Ledger projections as the
Cognitive Core and returns through the same SC-owned Communicative-Activity authority.
Implementation should reuse common model-transaction, grounding, and validation mechanics
rather than clone a parallel agent stack. A communication-only Planner pass has no
Capability/Work authority. Capability planning
requires independently admitted Responsibility/Goal inputs and normal authorization; a
depth change cannot supply them. UMI, GA and Reflection retain their own distinct authorities.

A provisional claim is never permission to guess ahead of pending Work. If the truth of
what Chromie would say materially depends on a Capability result or fresh Evidence that is
still in flight, she may acknowledge/check/wait or remain silent, but she must not preview
that result under a `tentative` label. Likewise, consequence policy can require established
Evidence regardless of model confidence. Thinking may be bold; external factual and action
commitments remain consequence-bounded.

### Responsibility is what Chromie owes; Work is how it advances

User Meaning Interpretation answers the human semantic question:

> What independently observable outcome is still owed to the person?

A Goal is the persistent representation of that Responsibility when it must
survive beyond immediate progress. Before Goal identity is selected, UMI may use a bounded
**working conversational context** containing recent accepted dialogue, active Goal human
meaning without IDs, salient discourse entities/focus, relevant activated Memory and trusted
Situation/Interaction context. This is semantic context for understanding phrases such as
"add ice to it", "no sugar", "that one", or "do it after dinner". UMI resolves only the
human-level WHAT; it does not bind the new utterance to a canonical Goal, task or referent ID.
Goal Association performs that continuity/identity judgment after UMI has produced the accepted
Responsibility. The Planner does not get to redefine what the person asked for because one
current Provider happens to expose a convenient capability granularity.

Goal Association determines how accepted Responsibilities relate to retained Goals.
It selects identity, continuity and source-bound changes, rather than authoring another
WHAT description. New Goal descriptions and success criteria inherit the exact UMI
outcome. A revision preserves unselected requirements, names the current UMI sources of
new/replacement requirements and copies any changed semantic fields from those sources.
The Goal owner checks the supplied state fingerprint, commits the consistent revision,
and retains prior meaning/provenance and execution evidence. The concrete contract is in
[Cognitive Turn Loop](COGNITIVE_TURN_LOOP.md#goal-meaning-inheritance).

For example, after a successful water delivery the semantic question "is the
walk still independently owed?" belongs at the Goal boundary. If the user meant
"walk one hundred metres, then bring water", the walk remains an independent
Responsibility. If the user meant "go to the place one hundred metres ahead and
bring water", the movement is an instrumental constraint on the resource Goal.
The answer comes from human-outcome meaning, not from Provider implementation.

Planner then answers a different question:

> Given these Goals and current advertised capabilities, what Work can satisfy
> them now?

Provider capability boundaries are dynamic. A complete advertised
`acquire_and_deliver_resource` capability may be one atomic planning unit today;
a different Provider may expose navigation, perception, grasp, return, and
handover separately. That changes Work composition, not Goal meaning. Provider
internals remain private until explicitly advertised as capabilities.

### Addressedness is bounded interaction policy

Cognitive Gateway Attention Review receives Host engagement evidence plus bounded
recent accepted dialogue. A user-authored temporary interaction rule—such as requiring
Chromie's wake name during a call—remains relevant addressedness context until the
user revokes/replaces it or it falls outside the bounded conversation context.
Assistant wording never creates or relaxes the user's addressedness rule.

The Gateway enforces such a rule only while Host engagement is inactive: Attention
Review may then suppress confident ambient speech that does not satisfy it. While
engagement is active (a recent exchange, active work or another in-flight turn),
Attention Review admits every turn whatever its judgment
([Cognitive Gateway](COGNITIVE_GATEWAY.md#43-attention-review--注意审查)), because wrongly
ignoring a person is the worse mistake. The admitted turn carries the rule in its bounded
conversation context, and Social Cognition, which owns whether to communicate, decides
whether to respond.

Attention suppression is a fail-open boundary and therefore has one model judgment.
Malformed or unavailable Attention output admits the turn; it is not repaired, and a
second suppression reviewer cannot discard the turn. Deterministic stop/cancel/emergency
reflexes remain separate and keep their immediate Host authority.

### One writable semantic truth; projections are mechanical

Each material semantic fact has one model-writable canonical owner. Alternative
views needed by Planner, Host, tracing, or Provider arguments are read-only
projections or references, not independently authored copies. Natural-language
`description` fields summarize canonical semantics; they are not another source
of truth that later code reconciles against typed fields.

Responsibility coverage is evidence carried by the primary UMI semantic result, not
another mutable Goal model and not a second LLM-authored certificate. It may be
retained immutably in traces, but it creates no separate control authority or
repair workflow. Source provenance is cited from the authoritative turn and
materialized by trusted code rather than retyped as a second semantic copy. Typed
ordered/parallel sibling references let trusted code verify `before`/`after` or
`parallel_with` integrity without interpreting coordination words. A downstream
Goal Association or Planner consumes this accepted evidence within its distinct
authority; neither calls a semantic reviewer to reinterpret UMI WHAT.

### Semantic artifacts travel with immutable lineage

Message conservation is not only a UserTurn concern. Once an existing semantic owner has
produced and trusted validation has accepted a result, transport must be able to prove that
the next boundary received that exact artifact rather than a lossy restatement. Chromie
therefore uses one mechanical **Semantic Artifact Envelope** substrate around accepted
artifacts. It records the artifact's existing identity, canonical payload SHA-256, existing
authority, turn/session/conversation correlation and immutable parent refs. A packet is the
envelope plus the exact canonical typed payload; changing any payload byte invalidates the
digest.

The lineage begins with `UserTurnEnvelope` and may continue through accepted UMI result and
Responsibilities, GA resolution and newly committed Goals, Planner Plan, SC resolution and
individual Communicative Activities. Trusted execution outcomes are enveloped as terminal
history too; their Plan/Goal parent refs become mandatory when the live transport starts
carrying those refs across the execution boundary. This lineage does not make the chain serial:
GA, Planner and SC may still run concurrently from the same accepted source. Parent refs prove
provenance; they do not transfer authority. In particular, a Planner envelope cannot rewrite UMI
WHAT and an SC envelope cannot authorize Work. A Planner Plan artifact is what the Planner
authored: Host additions to the same Plan identity (Runtime-owned confirmation needs and Value
Judgment verdicts on reviewed steps) are excluded from its payload and digest
(`planner_authored_plan_payload`), and they stay on the recorded terminal Plan. The Planner's
original and the annotated Plan are therefore one artifact, and any other divergence still
fails the digest check.

Envelope construction is trusted-code bookkeeping after the semantic decision, never a model
output field. It must not make prompts larger merely to expose IDs/digests that the model does
not need. Active Goal/Work/Interaction truth remains in the existing stores. The current
Cognitive Evidence JSONL and Interaction Ledger are the archival/lifecycle surfaces: immutable
envelopes are retained for correlation, while exact packet payloads are retained only when the
configured privacy/text-retention policy permits. Later completion, failure, cancellation or
speech-delivery facts append new Evidence/events instead of mutating the original artifact.
This is history conservation, not another persistent Mind.

### Model transactions carry semantic decisions, not protocol paperwork

The model-facing wire is an **information boundary**, not a mirror of every field the
Runtime eventually stores. Constrained decoding is valuable when it makes an owned
semantic choice explicit and fail-closed. It becomes harmful when the model must copy or
reconstruct facts that trusted code already knows exactly. Every Planner and Social
Cognition output field should therefore be classified before it is kept model-writable:

| Field kind | Correct owner |
|---|---|
| semantic choice — Capability, semantic argument value, source reference/span, timing/dependency, uncertainty/disposition, communication wording/function | the existing semantic model owner |
| exact projection — generated IDs, source excerpt/digest from a selected ref/span, Goal/Plan/request fingerprints, versions/correlation, deterministic completion fields | trusted code from authoritative state |
| provider realization — axis/sign convention, device frame, joint/motor identifier, calibration, provider transport encoding | provider/adapter below the Core semantic contract |
| duplicate/compatibility representation of an already-owned fact | remove, or materialize mechanically if a current consumer still requires it |

This is the **model-contract diet**. It does not make Host code smarter. Host code may
materialize an exact quote from a model-selected source span, but it may not decide which
span supports an argument. It may generate an Activity ID, but it may not choose the
Activity. It may encode a semantic `left` turn into a provider frame, but it may not infer
from user wording that the requested direction was left. When mechanical burden is removed,
the remaining model contract should read like the decision a competent person actually has
to make.

Decoder limitations such as object-key order, grammar support for empty objects, or
serialization-specific enums are transport facts. The Schema builder may satisfy those
facts without creating new semantic fields or forcing the model to restate known truth.
A model/provider that still cannot express the reduced semantic contract is then a much
cleaner model-qualification failure.

### Capability contracts are semantic at the Core boundary

Planner should reason over a provider-neutral semantic facade whenever the human request is
provider-neutral. For example, a turning Capability presented to the Core should prefer
`direction=left|right` plus any human-meaningful angle/speed/duration over exposing
`yaw_rad` whose sign depends on a particular robot frame. The owning provider/adapter can
then realize `left` as positive or negative yaw according to its qualified frame without
changing Goal meaning or Planner reasoning. Every provider call realizes the facade,
including members compiled together as one body activity.

The same rule applies to axis names, joint IDs, actuator ranges, device coordinates,
calibration offsets, transport fields, and backend-specific enums. Canonical semantic units
may remain model-visible when the quantity itself is part of WHAT/HOW; provider-specific
units and encodings do not. A Capability that cannot offer a stable semantic facade may
remain provider-internal, or expose a narrower explicitly technical Capability, but should
not leak implementation conventions into ordinary natural-language planning merely because
that is convenient for the current backend.

This facade is not permission to hide meaningful limitations. Availability, supported
semantic ranges, confirmation requirements, safety classes, concurrency/resource
restrictions, and observable postconditions remain visible to Planner because they change
what Work is possible. Only realization details that do not change the human-visible
semantic choice move below the model boundary.

### Capability grounding requires semantic entailment

A Capability is eligible only when its declared semantic scope can actually satisfy
the human Responsibility. Topic overlap, a shared noun, a date/location field, or
being the closest available tool is not grounding. User Meaning Interpretation receives a
bounded projection of both positive semantic scope and negative `when_not_to_use`
boundaries; Planner then validates the canonical Goal against the full registered
Capability contract. When no exact Capability exists, Chromie preserves the understood
Responsibility and returns an honest unavailable outcome rather than substituting
weather, generic external information, or another merely adjacent tool.

UMI preserves the difference between a requested state change and requested information
in the complete contextual intention, without authoring result categories. Goal
Association does not decide that a Provider, execution lane, Work item or fresh Evidence is
required. Planner derives HOW from canonical Goal meaning, trusted current state/Evidence,
and the advertised Capability catalog. Typed information-resource Goals still require
trusted acquisition/retrieval Evidence before a factual response; stable reasoning or
knowledge that is not represented as an acquisition resource may remain directly answerable.
Local/private/device/sensor state without a supplied trusted observation or Provider remains
epistemically unknown; a generic web or weather source is not silently promoted into authority.

Planner implementation may separate prompt/projection mechanics without creating another planning authority. `agent/app/planner_prompt.py` owns bounded Planner prompt construction (one complete Work DTO, no presentation wording), system prompts, model-facing capability compaction, and layered-prompt assembly only; `planner_context.py` owns the read-only raw catalog-to-Planner payload projection. Neither layer can invoke a model, validate or materialize a Plan, mutate Goal/Work state, authorize effects, or own response delivery. There is one Planner resolver (PLANNER-AUTHORITY-001).

The Planner model contract is likewise internally layered rather than centralized in one catch-all module. `planner_model_contract.py` owns model DTOs, typed model-envelope errors, stable Plan IDs, and canonical materialization; `planner_context.py` owns read-only Goal/Evidence/Situation/Gateway projection and raw Capability payload projection; `planner_grounding.py` owns canonical material and binding comparison; `planner_schema.py` owns constrained-decoder schema construction, including the canonical and streamed Planner schemas, and `planner_native_schema.py` owns the final native decoder pass that exposes each permitted disposition and disposition/step assignment as native branches; `planner_validation.py` owns deterministic validation; `planner_fast_validation.py` owns reuse, commitment and fail-safe validation mechanics; and `planner_fallback.py` may only mechanically materialize an unavailable limitation or a fail-closed failure that the enclosing Planner lifecycle has already selected. The model-assisted same-owner communication and coverage audit module is removed under Charter principles 30–31. The former `planner_contract.py` compatibility surface is also removed. The Planner resolver retains the primary model invocation and HOW lifecycle decisions but does not re-own these mechanics. Every executable model step must explicitly author its `timing`; Host materialization may not infer missing timing as sequential. None of these layers is an independent planning authority: they do not write Goals, authorize effects, own Runtime state, or decide user-facing HOW outside the enclosing Planner lifecycle.

### SC consumes social facts, not task execution plumbing

Social Cognition needs enough grounded state to decide whether and how to interact, but
more raw implementation detail is not automatically better context. Its task-facing input
should prefer established facts such as: the request is understood; Work is only planned,
actually running, waiting for confirmation, blocked, unavailable, failed, or completed;
a result is established by named Evidence; a clarification/confirmation/result Need exists;
and a capability or policy limitation has already been established by its owning boundary.

SC should not independently interpret task-provider coordinate conventions, actuator
restrictions, Planner decoder rules, or generic low-level-control prohibitions to decide
whether a high-level task can be done. Those details can cause false social conclusions such
as treating a normal walking request as forbidden direct motor control. When a limitation is
real, Planner/Runtime/Host exposes that limitation as an authoritative fact and SC decides
how to communicate it. Exact eligible Social Attention candidates remain a deliberate
exception because SC itself owns their semantic selection.

The projection is therefore **fact-rich but plumbing-poor**: remove irrelevant mechanism,
not relevant truth. This keeps communication grounded while reducing accidental coupling
between conversational behavior and whichever Provider or decoder happens to be installed.

### SC owns how Chromie communicates established meaning

SC owns complete Communicative Activities: whether to communicate, exact words,
function, timing, truth stage, source/Evidence references and optional expression.
UMI owns Responsibility meaning; Planner owns task Work and established answer,
input, confirmation and result Needs. Neither produces utterances for SC to polish.
The Host joins an SC decision against the exact immutable Plan and input snapshot.
It validates identity, freshness, consent and delivery without rewriting meaning.

Actual speech delivery can complete only a covered answer Need for a responding
Goal. Progress, silence, scheduling and optional expression cannot complete an
executable Goal or prove an external effect.

### Terminal Capability Evidence re-enters the Planner

Trusted Runtime publishes a correlated terminal event. The Host validates the
immutable request/result join and schema, binds bounded Evidence only to the
request's exact canonical Goal IDs, updates Goal/task state, and reactivates
the Planner. Planner decides follow-up Work, clarification, retry, an honest limitation or a required answer/result Need. SC decides whether and how to communicate from the scoped facts. The
Planner's terminal decision must preserve evidence scope, probability strength,
execution-status truth, and exact Goal boundaries in its primary result. SC is the distinct downstream interaction owner, not a reviewer of Planner semantics. Planner may not widen the supplied Goal set or duplicate the
completed execution.

Result content, place names, provider fields, recency, or text similarity never
infer Goal ownership. Missing or stale request/Goal provenance fails closed. A
post-evidence Communicative Activity must cite exact admitted Evidence; a
pre-evidence activity cannot cite Evidence or claim a result.

### Social Attention is optional parallel expression

Social Attention makes an already-anchored **semantic primary Activity** feel
socially alive. It is not another Goal, execution lane, speech owner, or semantic
planner. The anchor is what Chromie is doing—greeting, telling a joke, walking,
singing, handover, show/play behavior, and similar outward meaning. A gaze, blink,
small nod/wave, or slight posture/orientation may decorate that Activity when context
and current body capabilities make it natural. Listening/waiting state, speaking or
singing modes, execution lanes, provider readiness, and transport events may supply
context or realization evidence, but none of them becomes a Primary Activity merely
by occurring.

If optional decoration is unavailable, invalid, conflicting, slow, repetitive,
or simply unnecessary, drop it locally. Do not recompose speech, reinterpret the
interaction, or make primary work fail because Chromie could not blink. A valid
`none` is a complete Social Attention result, not an invitation to a second
opinion. Baseline idle liveliness remains a separate concern.

### Evidence owns reality; harmless imperfection may remain imperfect

Models may propose meaning and action, but trusted Evidence owns what actually
happened. Chromie must stop before unsafe, unauthorized, irreversible, materially
mis-grounded, or reality-falsifying commitments. Those boundaries deserve strong
validation.

Evidence integrity does not by itself establish evidence sufficiency. Exact
request/result correlation, schema validity, and provenance can prove that an
observation is authentic without proving that it is enough to establish a broader
claim such as `object_securely_held_now` or `authenticated_principal=Alice`. Providers
advertise observable facts and their provenance; owner-reviewed capability/evidence
policy defines claim-specific sufficiency; Runtime checks that policy mechanically.
The result is factual state such as `established`, `insufficient`, `stale`,
`contradicted`, or `unknown`, which existing cognition consumes as Situation/Evidence
input. This is not a new intent interpreter, planner, or trigger engine.

Keep three uncertainty domains separate: signal fidelity (for example ASR confidence)
belongs to Perception/Gateway input-quality evidence; user meaning belongs to Goal
Interpretation/Goal Association; non-semantic world/runtime claims are qualified from
trusted observations. Do not collapse them into a universal confidence score.

Not every imperfection deserves another cognitive call. Slightly awkward wording,
a missed optional social cue, or another harmless variation may end locally. The
architecture should spend complexity where being wrong matters rather than trying
to make every low-risk interaction perfect through review chains.

### Reflection learns forward

Reflection consumes trusted experience after meaningful surprise, contradiction,
failure, importance, or repetition. Every proposal is bound by Runtime to recorded
outcome/evidence references. Responsibility-changing actions such as replan,
clarification, or corrective progress can apply only while that Responsibility is
open. A terminal outcome remains immutable history but may still support a future
`experience` or `calibration` proposal; learning from a finished case is not the same
as reopening it.

Online Reflection is bounded advisory cognition, not online self-modification. It may
supply future Situation/Memory context through the normal owners, but may not directly
change Stable Mind, shared prompts or model weights, global cognition-depth policy,
authorization/safety policy, Capability semantics, or cache a semantic decision such
as phrase→Capability or pattern→always/never-Deep. Trusted policy caps both **scope**
(what future cognition may consume the proposal) and **lifetime** (how long it may
remain influential); one does not imply the other. Shared/systemic learning is an
offline evidence-aggregation and owner-review process.

Reflection never rewrites delivered speech, provider evidence, execution history,
past commitments, or a completed outcome. It cannot reopen current-turn semantic or
effect authority. When Chromie misunderstood something, the system may retain
"I misunderstood that" as experience and adapt a later attempt; it must not rewrite
history to make the old turn look correct.

### Reconstructability is an architecture test

The maintained `semantic_authority_audit.py` also treats bounded cognition as a
machine-checkable authority contract. It guards the Planner and UMI invocation budgets,
forbids Host same-turn semantic replanning, keeps Response and Tool Result on one
writer plus immutable truth proof, keeps Response Goal coverage Host-derived, and
keeps Social Attention (inside Social Cognition) and Reflection on one authoring call. The audit intentionally does
not freeze exact prompt text or incidental call sequence; it protects authority and
budgets so deleted recovery workflows cannot silently grow back.

A new engineer should be able to explain an ordinary interaction by answering a
small set of questions:

1. What did the person mean and what independent outcome was owed?
2. Why was UMI's primary pass sufficient, or why did uncertainty/consequence justify its deeper pass?
3. What Goal/Responsibility was retained?
4. Why did Planner choose the current capability composition?
5. Which Provider executed it and what trusted Evidence resulted?
6. What still-needed meaning did Social Cognition communicate, or why was silence correct?
7. Did optional Social Attention add anything, and could its failure stay local?
8. Is there anything worth learning later through Reflection?

If the explanation instead depends on historical regression names such as
`residual_*`, contract-loss recovery, reviewer-of-reviewer sequences, or knowing
which previous patch introduced a special branch, the architecture is not
reconstructable enough.

Large code volume is not itself a defect. ASR, TTS, simulation, providers,
capabilities, safety, evidence, memory, and real-world competence can legitimately
make Chromie large. The dangerous complexity is accidental semantic complexity:
code whose main purpose is to reconcile duplicate truths or repair previous
repair stages. Capability complexity is allowed to grow; semantic recovery
machinery must remain small and bounded.

### Generalization is qualified by relations and episodes

A large frozen corpus is valuable regression evidence, but exact-example success is not by
itself evidence that Chromie learned the underlying ability. Generalization qualification
must define **relations between cases**. A paraphrase or Chinese/English restatement should
preserve the owned semantic decision; an irrelevant context sentence or Capability-catalog
permutation should not change it; changing `left` to `right`, two nods to three, or now to a
future time should change only the corresponding semantic dimensions; changing a provider's
internal coordinate convention should not change the Core Plan at all.

These metamorphic relations test the architecture as well as the model. If catalog order
changes the Plan, if provider yaw sign changes Planner meaning, or if an exact quote-format
change breaks an otherwise identical decision, the failure may expose model-contract burden
rather than deficient intelligence. The harness records the relation and verdict; it never
implements the missing semantic decision.

Human-like continuity also requires bounded **stateful episodes**, not only independent
turns reset to fixtures. An episode keeps the same durable Goal/Memory/Interaction state
while conversation, Work, waiting, Evidence, interruption, correction, re-entry,
provisional speech, and later silence overlap over time. Acceptance asks whether Chromie
preserves unfinished responsibility, avoids duplicate speech/effects, distinguishes planned
from observed reality, corrects herself forward when needed, and remains one continuous
social individual. Reflection may learn from the episode but cannot rewrite its history.

Only after the reduced transactions and semantic Capability facade pass these generalization
checks should the project treat model replacement, SGLang scheduling, or latency tuning as
the next optimization frontier. Faster inference over an unnecessarily difficult protocol is
not the target architecture.

## 2. Motivation

A skill-first system tends to fail in predictable ways:

- a compound request is narrowed to the first recognized skill;
- every new utterance is treated as a new task;
- parameters are filled or rejected without considering consequence;
- a planner partially emits actions before the complete goal is understood;
- social gestures become user tasks;
- semantic interpretation leaks into deterministic runtime code;
- deep planning loops back through fast routing and loses context;
- speech claims diverge from committed execution.

The live interaction history that motivated this RFC includes examples such as:

- “walk forward for fifteen seconds while blinking” becoming only walking;
- “make it iced” becoming a new task instead of modifying the coffee goal;
- “what parameter is missing?” losing the original information gap;
- a generic clarification being spoken while a partial action still executes;
- a backend model describing itself instead of speaking as Chromie;
- fixed gestures being added to every chat turn regardless of context.

These are not isolated prompt defects. They are signs that the architecture
needs a stable semantic object above routes and skills: the user goal.

## 3. Constitutional principles

### 3.1 Outcome and unfinished responsibility first

The primary semantic object is the user-visible outcome, not a route, intent,
capability, or skill. A persistent Goal represents an outcome Chromie still
owes, is waiting on, or must continue reasoning about; it is prospective memory
for unfinished responsibility, not a mandatory ticket that every immediate
interaction act must acquire before useful progress can begin.

Fast User Meaning Interpretation may establish a fully understood, low-risk Responsibility
quickly and, in the same primary result, request which existing cognitive authorities are
useful next. Initial Goal Association and Planner activation follows those explicit
`cognitive_requests[]`; initial Social Cognition starts mechanically for every fresh admitted
addressed turn and is not a UMI request. Runtime may close a hard architectural prerequisite of an explicitly
requested authority: an initial Planner request mechanically schedules turn-wide Goal
Association so eventual Work can obtain canonical Goal binding. This dependency closure is
not a second semantic activation decision and does not infer Planner readiness from
`continuity_scope` or another semantic field. The resulting computations may overlap so SC,
GA, and the Planner can run concurrently over the same accepted WHAT while retaining separate authority.
A GA `non_goal` result ends Goal-owned task continuity without fabricated Planner Work.
If GA later discovers additional retained-Goal relevance, GA itself may request the same
Planner authority over the exact affected Responsibilities. Runtime validates and schedules
that request but does not infer a Planner wake from relationship type, Goal replacement,
or retained Work. The one Planner receives canonical Goal grounding before
commitment-bearing work executes; it never requests another planner pass.

An executable capability is one possible means of satisfying a responsibility.
An Agent Skill is a reusable method that may help an Agent decide how to use one
or more capabilities. The same outcome may be satisfied through different
capabilities, Agent Skills, composed or incremental plans, observation,
clarification, or an alternative intention depending on context.

### 3.2 Continuity before creation

Every user turn must first ask:

> Does this belong to something Chromie is already doing, discussing, waiting
> for, or recently completed?

Only after goal association should Chromie decide whether the turn creates one
or more new goals.

This prevents task explosion and preserves conversational continuity.

### 3.3 Coverage before matching

A planner must evaluate whether the complete user goal is covered. Finding one
matching skill is insufficient.

For a request containing walking and blinking, recognizing `walk_forward` does
not establish complete coverage. Partial coverage must load the missing contract,
clarify, or report the uncovered part honestly unavailable; it must never silently
become execution.

### 3.4 Meaning before skills

The model interprets the user’s meaning, relationships, constraints, and
priorities before choosing implementation capabilities.

Normal semantic understanding must not be implemented through phrase tables,
regex intent rules, hidden skill maps, or action-name keyword branches.

### 3.4.1 Agent, Agent Skill, Plan, and Capability

Chromie distinguishes four objects that external Agent frameworks often call
"skills" interchangeably:

- an **Agent** is an LLM-driven decision role with bounded responsibility and
  typed output;
- a **Agent Skill** is passive, reusable task knowledge with no Goal or
  execution authority;
- a **Plan** is the Agent's situation-specific proposal for current Goals;
- a **Capability** is an atomic executable contract invoked only through the
  trusted runtime/provider path.

Agents may select zero, one, or several Agent Skills before generating a
Plan. Candidate retrieval may narrow the Skill catalog, but ordinary Skill
selection remains model-authored and typed. Agent Skill content cannot
register capabilities, grant permissions, bypass confirmation, or execute
scripts. See [Agent Skills Architecture](AGENT_SKILLS_ARCHITECTURE.md).

### 3.5 One semantic authority, multiple cognitive timescales

Chromie has one semantic Mind, but useful cognition does not have to serialize
into one wall-clock pipeline. Fast understanding, Goal continuity, ready
progress, Social Attention, observation handling, and deeper reasoning may
advance at different timescales from the same authoritative interaction state.

```text
                     fast understanding
                        /         \
              ready progress    unfinished responsibility
                    |                    |
             speak/read/prepare         Goal
                    |                    |
                    +------ observations+----> slower cognition as needed
```

A later, broader cognition may revise, cancel, redirect, or supersede work that
has not crossed an irreversible commitment boundary. The more consequential or
irreversible the effect, the stronger the semantic, evidence, authorization,
and safety prerequisites before progress may advance.

Where an owner has a deeper pass (UMI and SC each have one; the Planner has
none), the two passes are depths of one Mind, not a producer and reviewer. They
are not stages that every responsibility must traverse. The deeper pass receives
authoritative source meaning and broader context; it does not edit the first
pass's output or send a Goal back for another decomposition pass. The passes
differ in context breadth, latency budget, horizon, and reasoning depth—not in
capability ownership or semantic authority.

### 3.6 Planning when needed; authorization before effect

No model may directly execute, authorize, or commit a side effect. Effectful or
otherwise commitment-bearing work must cross the applicable canonical
planning/intention, deterministic validation, confirmation, authorization, and
provider-safety boundaries.

Planning is not a mandatory barrier for progress whose responsibility is already
complete in current Mind/context or whose trusted capability contract permits a
non-effectful read to advance before canonical Goal closure. Such early progress
never gains Goal-completion or effect authority merely because it started.

### 3.7 Evidence before claim

Chromie may claim completion, observation, tool results, memory writes, or
physical execution only when trusted runtime evidence supports the claim.

A model proposal is not evidence.

### 3.8 Validator authority

The validator is the authority for structural correctness, current capability
availability, schemas, provider state, resource conflicts, confirmations,
versions, authorization, and execution grants.

The validator does not decide what the user meant or what alternative best
preserves the user’s goal.

### 3.8.1 Single semantic authority

One admitted turn has one maintained semantic architecture. In `apply` mode the
Goal-Driven Cognitive Core owns the semantic path: UMI interprets WHAT, Goal
Association owns canonical Goal continuity, and the Planner owns HOW and
Communicative Activities. A failure after this path starts fails closed; there is
no retained CapabilityAgent, direct-LLM, route/intent, or emergency semantic
fallback that can reinterpret the same turn.

### 3.9 Semantic choice, deterministic enforcement

LLMs decide semantic relationships, parameter importance, goal satisfaction,
alternative plans, and natural language.

Deterministic code enforces contracts and safety. It must not replace semantic
reasoning with action-specific rules.

### 3.10 Primary responsibility and social decoration are different semantics

The Core owns semantic Responsibility and Primary Activity meaning. The Vocal and
Activity Execution Lanes realize authorized work; they do not define the Activity
ontology. Social Attention may decorate a semantic primary Activity, but it is not a
third responsibility or execution channel.

Every admitted turn still has one Core-owned semantic and conversational
authority. SC authors the exact Communicative Activity while user-task
execution may be prepared or scheduled independently, only from applicable
immutable authoritative state: the same turn, plus Goal versions, a Canonical
Plan, and Evidence when each exists. Host presentation cannot rewrite the
SC-owned words or authorize an effect, and an execution specialist cannot
become conversation authority. Every primary request remains correlated to its
owning turn and, when they exist, Goal and Plan identities.

SC may include optional social expression in that same primary interaction result. That decoration must not alter the primary response text,
create a Goal, delay the primary path, or acquire completion authority. An
accepted decoration is materialized as auxiliary Activity.

A blink chosen because Chromie is socially engaged is optional decoration. An
explicit user request to blink is primary Activity responsibility even when both
ultimately use the same named Capability.

Likewise, response transport is not a user-task step. `Converse` is a native
cognitive ability to complete a conversational responsibility from current Mind
and context; `chromie.speak` is only the trusted Vocal speech transport/evidence
boundary. The Planner is word-free: it never authors a Communicative Act,
progress speech, confirmation text or presentation. When a conversational
Responsibility can be answered at once, Social Cognition authors the words and
starts that Activity through the Vocal runtime without creating a persistent Goal.
If the same turn also requires persistent work, SC may author an acknowledgement
or prospective progress Activity while Goal Association establishes the canonical
unfinished Responsibility.

The Planner may still establish a typed communication Need (an answer, input,
confirmation or result to report) when planning or new Evidence makes one
necessary, but a Need carries no wording and never authorizes, executes, or proves
an effect. SC receives the delivered-interaction delta and must not repeat a
substantive act already delivered or pending for the same Responsibility; Host
presentation only schedules the accepted delta.

### 3.11 Truth over guessing

Chromie may use bounded ordinary defaults when the model judges a missing value
to be low-consequence and the schema permits it. Material, risky, costly,
irreversible, or authorization-related parameters require user input or trusted
context.

When uncertain, Chromie asks naturally and specifically.

### 3.12 Graceful degradation

Optional cognition or presentation may fail without corrupting or reopening the
primary task. Social Attention and response polish are local: invalid or absent
decoration is dropped, and wording/presentation failure cannot reinterpret a Goal
or restart Planner authority. Optional presentation must never reopen primary
cognition.

## 4. Core cognitive objects

### 4.1 User turn

A bounded user contribution containing the original utterance, ASR confidence
and quality signals, conversation identity, current environment snapshot, and
turn metadata.

A user turn is evidence. It is not itself a goal.

### 4.2 Semantic goal

A versioned persistent representation of a desired outcome that remains
unfinished, deferred, waiting, or otherwise relevant beyond an immediately
completed progress act.

A goal should preserve natural meaning rather than forcing every request into a
fixed taxonomy. Every admitted semantic Responsibility enters GA; a complete
low-risk conversational Goal may be committed and satisfied in the same turn, while
the delivered act and Evidence remain part of interaction history. Conversely, a
well-understood responsibility that cannot yet be completed should survive as
Goal state rather than force synchronous deep thinking before the interaction
can move on.

Suggested shape:

```json
{
  "goal_id": "goal_123",
  "version": 3,
  "description": "Walk forward for fifteen seconds while blinking naturally",
  "source_text": "往前走十五秒，然后边走边眨眼睛",
  "beneficiary": "user",
  "constraints": {
    "duration_s": 15,
    "relationship": "concurrent"
  },
  "success_criteria": [
    "forward movement completes",
    "blinking occurs during movement"
  ],
  "status": "active"
}
```

### 4.3 Goal set

The set of independent goals found in one user turn after association with
existing goals.

One utterance may create zero, one, or multiple new goals. A modification to an
existing goal does not automatically create a new goal.

### 4.4 Goal relationship

The semantic relationship between the current turn and existing goals.

The Goal Association model relationships to an open retained Goal are
`continue`, `modify`, `clarify`, `confirm`, `reject`, `cancel`, `pause`, `resume`
and `reference` (`agent/app/goal_association_contract.py`). `merge` and `split`
are in the enum but their state transactions are unimplemented and reject. A
Responsibility with no retained association is a `new_goals` row, recorded as
relationship `new`; correction or replacement of an entity is a new Goal that
names the old one in `supersedes_goal_ids` (open Goals) or `related_goal_ids`
(terminal history). There is no separate `clarification_answer`, `query_status`,
`correct` or `replace` relationship in the model contract; the Host maps
`clarify` to its internal `clarification_answer` task operation.

These relationships are model-proposed and deterministically validated against
known goal IDs and lifecycle state. Only open Goals are association targets.

### 4.5 Planner information gap

A Planner-owned record of an input that remains necessary for a concrete Activity
Plan after applicable sources have been considered. It is not emitted by Goal
Interpretation and is not evidence that user intent was incomplete.

```json
{
  "gap_id": "plan_456:duration_s",
  "responsibility_refs": ["responsibility_123"],
  "input_name": "duration_s",
  "description": "walking duration in seconds",
  "importance": "material",
  "blocking": true,
  "considered_sources": ["explicit_or_contextual", "trusted_observation"],
  "selected_resolution": "ask_user"
}
```

The Planner may select trusted context, observation/query, an owner/schema default,
a permitted consequence-bounded ordinary default, user clarification, or no valid
source. A user question is selected only when the answer materially changes the next
action and the person can resolve it. Information gaps retain exact Responsibility,
Plan/Activity, source, and consequence provenance and may survive turns through the
Goal-scoped Interaction Context. They do not give Planner authority to change
Responsibility meaning.

UMI's bounded `unresolved_meaning` is different: it records genuine ambiguity in the
person's intended outcome, scope, or referent without declaring a Capability parameter,
blocking state, or resolution policy. Planner may select a clarification Activity from
that semantic evidence but may not choose the intended meaning itself.

### 4.6 Canonical plan

The only plan format accepted by validation and execution, regardless of
planner tier.

```json
{
  "plan_id": "plan_456",
  "goal_id": "goal_123",
  "goal_version": 3,
  "plan_version": 2,
  "planner_tier": "fast",
  "coverage": "complete",
  "relation": "exact",
  "steps": [
    {
      "step_id": "step_walk",
      "capability_id": "soridormi.walk_forward",
      "args": {"duration_s": 15, "speed": "quick"},
      "timing": "parallel"
    },
    {
      "step_id": "step_blink",
      "capability_id": "soridormi.blink_eyes",
      "args": {"count": 4},
      "timing": "parallel"
    }
  ],
  "metadata": {
    "plan_relation": "exact",
    "user_confirmation_required": true
  }
}
```

### 4.7 Auxiliary Plan activities

`SocialCommunicativeAct.auxiliary_activities[]` describes optional nonverbal
expression from the same SC decision as its exact communicative anchor. It has
no task Goal or completion authority. Runtime may suppress invalid, unavailable
or conflicting optional expression. A requested gesture instead belongs to the
Planner's ordinary Goal-owned Capability Work.

### 4.8 Execution evidence

Trusted records from Trusted Capability Runtime, tools, memory stores, and Soridormi that
prove what was attempted and what completed.

### 4.9 Experience record

A retained interaction outcome used for evaluation, scenario mining, and
owner-reviewed improvement. Experience never silently changes safety policy or
core principles.

### 4.10 Contextual Responsibility evidence and Activity Planning

`CognitiveResponsibilityProposal` is the provider-neutral Goal-Interpretation evidence
for what human outcome appears to be owed. It carries a local reference, outcome,
complete natural-language meaning, provider-neutral output mode and continuity scope,
current-turn source evidence, typed unresolved meaning and requested cognitive owners.
Goal relationships and identities belong to GA; execution inputs belong to Planner. It does
not introduce, resolve, prioritize, or select a source for planning InformationGaps. It
is not a canonical Goal commit, Plan, Capability selection, or execution
authorization. Capability IDs, executable arguments, actions, providers, realization,
and execution methods are forbidden in live UMI output, as are `bindings` and
structured parameter tables. Responsibility evidence must
preserve every explicit material qualifier that changes what would satisfy the human
outcome—such as severity, intensity, magnitude, threshold, subtype, negation,
comparison, quantity, or temporal scope—rather than generalizing a narrower request
into a broader category. UMI must read bounded Session Context, including pending
clarifications and active Goal/Activity state. A reply such as “Green tea” therefore
supplies a semantic binding for the pending clarification and proposes modification of
the existing tea Goal; it is not interpreted as an isolated new request. This does not
make UMI the owner of why Planner asked or which source policy it chose. GA remains the
sole authority that commits that Goal version.

The same immutable UMI result starts GA, SC and Planner Work independently. The Planner emits
one complete validated Work decision; there is no presentation prefix. SC may
acknowledge understanding while Work is pending, but cannot predict its result.
Capability dispatch requires the complete Work decision and applicable provenance,
Goal binding, authorization and Runtime checks. Partial provider output is inert.

### 4.11 Continuous Mind candidate vocabulary — retained problem-space inventory

The following vocabulary is retained as the broad problem-space inventory that
led to the compressed baseline in Section 4.14. These are **candidate conceptual
roles, not a decision to add one DTO, manager, database, or model call per item**:

1. **Observation/Event** — something newly perceived or reported by the user,
   body, provider, environment, clock, or runtime.
2. **Belief State** — what Chromie currently takes to be true about world, self,
   user, and common ground, including source, freshness, uncertainty, conflict,
   and evidence provenance.
3. **Responsibility State** — concerns, Goals, obligations/promises, dependencies,
   timing, and lifecycle for outcomes that remain open.
4. **Intention / Progress / Commitment** — the current direction for advancing a
   responsibility, what has already progressed, how ready the next progress is,
   and how far an idea has crossed from thought into promise, authorized action,
   observed outcome, or user-facing claim.
5. **Attention / Working Set** — what currently deserves scarce cognitive and
   execution resources, including salience, urgency, interruption, suspension,
   resume, and compute contention.
6. **Memory / Experience** — short-lived working context, retained episodes,
   stable user preferences/relationships, semantic knowledge, and reviewed
   experience candidates, with explicit retention and forgetting boundaries.
7. **Reflection / Metacognition** — on-demand reconsideration of surprising,
   failed, contradictory, important, or repeated outcomes; self-correction,
   calibration, deciding whether more thinking is useful, and proposing reviewed
   learning without self-authorizing policy/personality changes.

Safety, consent/permission, semantic authority, evidence truth, privacy, and
provider authorization are cross-cutting trusted boundaries rather than another
free-running cognitive subsystem. Stable identity/personality/worldview/values
remain the cache-friendly Mind background; current law, weather, news, prices,
policies, and other changing facts remain dynamically acquired information.

### 4.12 Complete Continuous Mind problem space — retained design inventory

The following problem space is the **retained design inventory** used for the
architecture synthesis. It remains a pressure-test checklist so future work does
not solve one visible example with another special-case mechanism. Each item must
still be mapped to an existing contract where possible, and only concepts with a
genuinely independent state, lifecycle, or authority boundary may become new
first-class structures.

#### A. Reality, knowledge, and epistemics

Questions:

- How do continuous perception, partial ASR, provider results, body telemetry,
  time, and environmental changes become bounded `Observation` events?
- What does Chromie currently believe about the world, herself, a user, and
  shared/common ground?
- How are source, provenance, freshness, uncertainty type, contradiction, and
  confidence/calibration represented without reducing cognition to one numeric
  threshold?
- How are expectation, prediction error, causality, and counterfactual reasoning
  represented so Reflection does not confuse correlation with cause?
- How do Capability plus current Belief/Self State expose affordances without
  turning deterministic Host code into a semantic planner?

Direction:

- observations update bounded belief/context rather than entering prompts as raw
  authority; external text is data, never instruction;
- uncertainty that can be resolved by evidence should normally trigger
  observation, information acquisition, or clarification instead of more empty
  inference; and
- contradictory or stale beliefs remain explicitly unresolved until evidence or
  cognition resolves them.

#### B. Self, competence, and homeostasis

Questions:

- What is Chromie's current self state: speaking, moving, holding something,
  resource constrained, low battery, degraded sensor, or cognitively busy?
- How does she know the difference between possessing a Capability and being
  competent/reliable with it in the current conditions?
- Which self-preservation signals create a concern, a Goal, a deterministic
  safety action, or only an observation?

Direction:

- self state is current evidence, not personality;
- competence is evidence-qualified expectation, not a Capability ID synonym; and
- homeostatic concerns may create cognition but never bypass effect authority.

#### C. Responsibilities, concerns, obligations, and time

Questions:

- When may a conversational Goal be committed and satisfied in the same turn,
  and when must its Responsibility remain open?
- How are a concern, user-requested Goal, promise/obligation, preference/drive,
  and self-generated Goal distinguished so Goal state does not explode?
- How do waiting, deferred, superseded, cancelled, completed, stale, deadline,
  condition, and dependency semantics reactivate slow cognition?
- Can Chromie autonomously notice a concern or propose a Goal without thereby
  gaining permission to act externally?

Direction:

- Goal is prospective memory for unfinished responsibility;
- a concern is lighter than a Goal and may simply request attention;
- a promise is a stronger commitment than an internal intention; and
- time/condition changes are cognition events, not polling rules hidden in a
  planner.

#### D. Intention, planning, progress, revision, and commitment

Questions:

- What is the distinction between desired outcome (Goal), current chosen
  direction (Intention), concrete Plan, progress already made, and commitment
  depth?
- When is full planning useful versus taking only the next meaningful,
  evidence-producing commitment and replanning incrementally?
- How can later cognition revise, redirect, cancel, or supersede unfinished
  progress while irreversible/effectful work requires stronger commitment gates?
- How are delegation and multi-provider/multi-agent coordination represented
  without transferring user-semantic responsibility?

Direction:

- `Progress` is the cross-cutting abstraction; current forms already include
  native conversation and exact capability work;
- commitment is a dimension, not another mandatory module: thought < intention <
  promise/plan < authorized request < started action < observed outcome <
  user-facing claim; and
- planning should be incremental when future steps depend on observations not yet
  available.

#### E. Attention, salience, metacognition, and compute

Questions:

- Which open Goals, concerns, observations, users, or environmental changes enter
  the current cognitive working set?
- How do novelty, urgency, risk, user attention, dependency readiness, deadlines,
  and importance influence focus without becoming a brittle integer-priority rule
  engine?
- How does slow cognition suspend and resume when a new high-salience turn
  arrives?
- When should Chromie stop thinking, think deeper, acquire evidence, or defer
  work?
- How should local GPU/model contention allow fast cognition to remain responsive
  while slower cognition is active?

Direction:

- salience filters continuous observations before expensive cognition;
- open responsibilities reactivate from meaningful events, dependencies, time,
  or bounded idle opportunity rather than only synchronous Planner
  escalation; and
- metacognition should reduce useless review/repair loops instead of adding a
  mandatory review LLM after every stage.

#### F. Conversation, users, common ground, consent, and social behavior

Questions:

- What does Chromie believe the user knows, wants, is attending to, and has
  already heard? What is shared/common ground versus private belief?
- How do multiple users, ownership, privacy, sensitivity, consent, age/role, and
  authority scopes affect memory, disclosure, confirmation, and actions?
- When should Chromie explain a refusal, changed intention, correction, or
  high-impact decision without exposing private chain-of-thought?
- How do Vocal and continuous Social Attention represent real interaction
  progress even when the substantive Goal remains open?

Direction:

- user models and common ground are epistemic state, not permission;
- permission/consent are explicit cross-cutting authority facts;
- `Converse` is native cognition, while `chromie.speak` remains transport/evidence;
  and
- Social Attention may decorate a concrete semantic primary observable Activity but never
  reacts merely to cognition-state changes or becomes a second Goal/semantic planner.

#### G. Outcome reconciliation, reflection, memory, and learning

Questions:

- Which ordinary outcomes simply close a responsibility, and which unexpected,
  contradictory, important, or repeated outcomes justify Reflection?
- How does Chromie distinguish current self-correction from pattern-level
  reflection and longer-term experience consolidation?
- Which events become working memory, episodic memory, stable preferences,
  relationship knowledge, semantic knowledge, or reviewed experience—and what
  should decay or be forgotten?
- How can repeated success become habit/procedural competence or a provider
  capability without allowing the Mind to self-authorize new effectful skills?
- Who may promote experience into memory, prompt/Skill guidance, provider
  learning, policy, worldview, values, or identity?

Direction:

- reconciliation is normal; Reflection is selective slow cognition and never a
  mandatory user-facing latency barrier;
- Reflection may create correction, replan, calibration change, or an experience
  candidate, but durable promotion remains reviewed and owner/authority bound; and
- learning must respect Chromie/Soridormi ownership: conversational experience
  does not silently become motor policy, and provider-local physical learning does
  not become Chromie semantic authority.

#### H. Reliability, recovery, security, and continuity

Questions:

- Which Goals, promises, beliefs, memories, and identity state survive process or
  robot restart, and which volatile perception/body facts must be revalidated?
- How do provider failure, model timeout, interrupted cognition, partial action,
  crash recovery, and resumed work preserve truthful commitment state?
- How are source trust, prompt injection from acquired information, and provider
  degradation contained?
- Which stable Mind elements may change through owner revision, and which may be
  influenced only through reviewed learning rather than arbitrary conversation?

Direction:

- recovery restores durable responsibility/identity only with explicit freshness
  and reconciliation;
- observations may update beliefs but cannot rewrite Mind authority; and
- "learning" and "changing who Chromie is" remain separate promotion boundaries.

### 4.13 Compression rule used for synthesis and future additions

The list above is a problem space, not an implementation inventory. The rule
that produced the compressed baseline in Section 4.14 remains mandatory before
each new architectural slice:

1. map the phenomenon onto existing Goal, Progress, Interaction Ledger,
   ExecutionOutcome, Memory, Capability, and provider contracts;
2. identify the independent lifecycle/authority that existing structures cannot
   represent cleanly;
3. promote the smallest missing concept only when that boundary is real;
4. remove or consolidate an obsolete concept when the new model supersedes it;
   and
5. retain scenarios that distinguish the general ability from the initiating
   example.

The result of applying this rule is the small truth-owner model in Section
4.14—not one class, prompt, manager, or LLM role per cognitive term.

### 4.14 Continuous Mind synthesis — compressed architecture baseline

The architecture discussion over the complete problem space in Sections 4.11–4.13
has now produced a compressed baseline. This section records the current
architecture conclusion; it does **not** claim that every detail below is already
implemented. `STATUS.md` remains the authority for implementation and retained
evidence.

The result is intentionally smaller than the problem-space vocabulary. Terms such
as Belief, Concern, Intention, Commitment, Attention, Reflection, Homeostasis,
Common Ground, Experience, Learning, Recovery, and Autonomy remain useful for
reasoning about behavior, but they do not each earn a DTO, manager, database,
prompt role, or LLM call.

A concept becomes first-class only when removing it would collapse two states
that require different future behavior and that distinction cannot already be
owned by an existing contract. Semantic importance alone is not sufficient.
Likewise, a concept may be architecturally first-class without requiring a new
class or service.

#### 4.14.1 Small truth-owner model

The current target separates **Mind state** from the grounding/action substrate
that keeps the Mind honest.

Durable Mind state:

1. **Stable Mind** — owner-controlled persistent Self: identity, personality,
   worldview, values, enduring preferences/interests where explicitly retained,
   interaction/expression style, and compact hard-boundary principles. Stable Mind does
   not switch into family/friend/stranger personas; one Self is modulated by current
   relationships and Situation.
2. **Goal** — the canonical representation of an unfinished Responsibility that
   must retain semantic continuity.
3. **Memory** — selectively retained meaning that may matter again after it is no
   longer part of the current live context.

Live Mind state:

4. **Situation** — Chromie's bounded, revisable, currently relevant
   interpretation of reality. Situation is soft cognitive state: semantically
   first-class, runtime-live, mostly reconstructable, and not historical or
   external authority.

Existing grounding/action substrate:

5. **Evidence / Interaction Ledger** — what was actually observed, reported,
   delivered, requested, or otherwise authoritatively recorded by its source.
6. **Progress / CanonicalPlan / request / execution / outcome artifacts** — the
   existing contracts that represent what may advance, what course was selected,
   what effect was requested, and what actually happened. `Work` is useful
   architecture vocabulary for this family; it is not a new required contract.
7. **Capability/provider contracts and runtime state** — provider-owned truth
   about executable ability, schemas, current availability, and provider-side
   safety/control boundaries.

This is a truth-ownership model, not a seven-manager architecture. Before adding
anything new, implementation must attempt to express the behavior through these
owners and remove redundant state rather than mirror the same truth twice.

#### 4.14.2 Situation is soft, bounded, and mostly reconstructable

Situation answers one question that Evidence, Goal, Plan, and Memory do not:

> What does Chromie currently think is relevantly true, given the available
> grounding and current responsibilities?

Situation must not become a second database for facts already owned elsewhere.
Provider availability remains provider/runtime truth; execution results remain
`ExecutionOutcome` truth; Goal meaning remains Goal truth; durable learned meaning
remains Memory. Situation may contain the **current cognitive implication** of
those facts when that implication is needed for behavior.

Examples of Situation-like meaning include an unresolved or likely referent, a
current interpretation that a route is blocked for the active responsibility, a
judgment that an old observation is too stale for the present question, the current
common-ground implication that the user probably has not received a needed answer,
or bounded social interpretations such as who is present, whether a known person just
arrived, whether an interaction appears tense/quiet, or whether current behavior differs
from a relationship-grounded expectation. Such social interpretations may be provisional
and Goal-free. Copying `goal.status`, `execution.success`, a provider's capability
availability, a permanent personality judgment about another person, or authorization
into a competing mutable Situation truth is prohibited.

Situation should be aggressively bounded to what current or near-future cognition
needs. Memory, history, the full capability catalog, and unrelated world facts are
retrieved or projected only when relevant. Role-specific prompt projections may
select different bounded views of the same live Situation; the architecture does
not require one giant global `SituationManager` or a complete world/Belief graph.

Losing Situation should cause re-interpretation cost, not semantic catastrophe.
After restart, Chromie should restore durable Mind state and required historical
artifacts, refresh provider/runtime truth and current observations, then
reconstruct Situation. Volatile body, scene, user-location, freshness, and
provider-availability assumptions must be revalidated rather than blindly
restored as current truth.

When a provisional interpretation becomes too important to lose, the question is
*why*. Promote only the meaning that needs continuity into the existing owner
whose semantics require it:

- an unfinished owed outcome -> Goal;
- a selected course or resumable cognitive/work product -> Plan/Progress or
  another existing continuation artifact;
- an authorized or dispatched effect -> trusted request/execution artifact;
- reusable future meaning -> Memory; and
- a delivered user-facing claim -> Vocal/Interaction evidence.

Otherwise the interpretation may remain in Situation and expire when irrelevant.
This "promotion escape hatch" keeps Situation soft rather than turning it into a
durable Belief database.

#### 4.14.3 Goal is unfinished Responsibility, not an execution ticket

`Responsibility` is architecture vocabulary; `Goal` is its canonical persistent
representation. Do not create a parallel Responsibility object whose truth must
be synchronized with Goal.

A Goal materializes only when Chromie owns an outcome that remains unfinished
after currently available progress and therefore needs stable semantic continuity
across future cognition, evidence, dependency, interruption, authorization, or
time. Understanding a request does not automatically create a Goal; acceptance
does not automatically create a Goal; and effectful work is not required to wait
for a Goal merely so the Goal can act as a work permit.

A complete native conversational responsibility may be understood, spoken
through the trusted Vocal path, and completed without durable Goal state. A
safe exact information read may begin while Goal Association continues; if an
owed outcome remains while the provider result is pending, that unfinished
responsibility is then represented/bound as Goal state. Effectful work still
requires the applicable planning, confirmation, authorization, resource, and
provider-safety boundaries regardless of how early its meaning is understood.

Goal identity follows **responsibility continuity**. The current meaning of the
same responsibility may be refined as referents, constraints, or intent become
clearer without creating a new Goal for every clarification. A genuinely new or
replacement responsibility receives a new Goal; the old Goal is cancelled or
superseded as appropriate. Current Goal meaning may therefore be canonical and
revisable at the same time: `canonical` means one current semantic owner, not
`immutable forever`.

Goal completion is also a reconciliation judgment over trusted execution evidence.
A terminal Goal (`satisfied`, `cancelled`, `refused`, `superseded`) is not reopened by
later conversation or observation: Goal Association cannot target it, and a later
finding that it was never actually satisfied ("that's not my cup") becomes a new Goal
that names the old one in `related_goal_ids`. The underlying execution outcome or
past completion claim remains historical evidence and is never rewritten. The only
state move out of `satisfied` is the trusted reconciler recomputing the same Goal
from a later exact `ExecutionOutcomeBundle` bound to it.

The canonical Goal lifecycle must therefore stay responsibility-level and small.
`planning`, `needs_context`, `waiting_for_user`, `awaiting_confirmation`,
`scheduled`, `running`, `recoverable`, provider `failed`, and request `timed_out`
are Work/runtime conditions, not Goal lifecycle states. They may explain why an
open Goal cannot progress, but they must not become competing answers to whether
the Responsibility is still owed. Likewise, a trusted `ExecutionOutcome` owns
what execution actually did; it may supply evidence to Goal reconciliation but
must not directly redefine the Responsibility as satisfied or abandoned.

#### 4.14.4 Decomposition belongs to Work unless responsibility becomes independent

Goals are a set of unfinished responsibilities, not a mandatory parent/child
workflow tree. `Task`, `SubGoal`, `Concern`, and intermediate planning steps do
not automatically become Mind-level responsibility objects.

Plan decomposition is normal and may change as provider granularity changes.
Today a provider may expose `walk`, `look`, `grasp`, and `fill`; tomorrow it may
expose one qualified `bring_water` capability. The Goal remains the same while
Work decomposition changes.

Promote a work item into another Goal only when an independently owned
responsibility has actually emerged. A useful semantic test is whether Chromie
would still owe that outcome if the originating Goal disappeared. Mere duration,
waiting, delegation, or planner decomposition is insufficient.

Likewise, most "dependencies" are conditions on current reality rather than
Goal-to-Goal edges. A package arrival, user clarification, time threshold,
provider result, permission, resource availability, or changed environment
should normally enter as Evidence/Situation and make progress newly possible.
Responsibilities usually depend on outcomes/world conditions, not another Goal
object's lifecycle. Do not introduce a generic Goal dependency graph until a
behaviorally necessary relation cannot be represented by Goal constraints,
Situation, evidence, and existing Work bindings.

Work and Evidence may advance more than one Goal. A read-only weather request may
both complete an information responsibility and advance an existing outdoor-plan
responsibility. Shared Work must therefore be bindable to the responsibilities it
actually advances; cancelling one Goal does not automatically cancel useful Work
still serving another open Goal.

#### 4.14.5 Commitment is expressed by artifact boundaries

Do not add a global `CommitmentState` or numeric commitment level. Commitment is
cross-cutting semantics expressed by the authoritative artifact that another
actor, future cognition, or external reality is now allowed or required to rely
on:

```text
Situation interpretation
    -> Goal responsibility commitment
    -> Plan/current-work commitment
    -> authorized/dispatched effect commitment
    -> observed execution/outcome history
    -> delivered communicative commitment
```

These are different kinds of commitment with different owners; collapsing them
into one mutable number loses information and creates another truth that must be
reconciled.

Meaning should remain provisional in Situation until continuity or external
reliance requires promotion. Once meaning has crossed into external action or
speech, correction happens forward through cancellation, compensation, new Work,
or corrective communication rather than by pretending the old commitment never
occurred.

#### 4.14.6 Truth and revision semantics

Core artifacts have different truth semantics:

- **Historical fact** — Evidence, trusted execution/outcome records, and delivered
  speech record what occurred. Later cognition may append new evidence or a
  correction but must not silently rewrite them. Immutability governs mutation while
  retained; privacy/retention policy separately governs lifetime. Authorized deletion
  does not rewrite the content of a retained record, but it can make later historical
  queries epistemically incomplete.
- **Current canonical meaning** — Goal, current Plan/Work choice, and durable
  Memory each have one current semantic owner and may be revised with retained
  provenance when better evidence or intent requires it.
- **Soft interpretation** — Situation is cheap to revise, expire, or reconstruct.
- **Normative/external authority** — Stable Mind, provider contracts, explicit
  authorization/consent, privacy authority, and trusted safety boundaries can be
  consumed by ordinary cognition but cannot be rewritten merely because a model
  infers something different.

The general revision invariant is:

> **Revise the present; preserve the past.**

Equivalently, current meaning is revisable while committed history is monotonic.
When upstream meaning changes, downstream Work is not blindly invalidated by a
version mismatch. Re-evaluate whether existing Work remains semantically
compatible with the current Goal and Situation; retain compatible Work and
revise, supersede, cancel, or replan only the part that no longer advances the
current responsibility.

`Goal changed -> invalidate every plan` is therefore too coarse. A deadline
relaxation may leave all Work valid, while a small referent correction may make a
specific manipulation step invalid. Existing Goal/Plan/Progress/request/result
bindings should be reused before introducing a general semantic dependency or
invalidation graph.

Execution success and Goal satisfaction remain distinct. A provider may
successfully perform the wrong action; the execution record remains successful
while reconciliation leaves the responsibility unfinished when the evidence does not
establish completion, and a later discovered mistake on a closed Goal becomes a new
related Goal. Likewise,
a presentation/interpreter failure cannot rewrite trusted execution truth.

#### 4.14.7 Grounding must not be polluted by intention

Reality enters cognition through Evidence and authority-owned current state, not
through Chromie's own desired outcome or selected Plan. In particular:

```text
Goal != Evidence
Plan != Evidence
model inference != Evidence
Memory != fresh Evidence
```

A Goal that names `cup_17` does not prove that `cup_17` is the correct physical
referent. A Plan that chooses route A does not prove route A remains open. Memory
may provide priors and relevant history, but current high-commitment action may
require fresh grounding. Committed intent must not feed back as evidence and
create a self-confirming world model.

Source trust and authority are proposition/domain scoped rather than one global
numeric ranking. The user may be authoritative about an explicit current
preference; a provider is authoritative about its capability contract/runtime
state; trusted execution owns what request completed; perception supplies scene
evidence; Situation owns only Chromie's current interpretation. Avoid a universal
confidence score or giant conflict resolver unless concrete requirements prove it
necessary.

Epistemic qualification is therefore **claim-specific**. A capability/provider may
advertise the observation classes it can produce, but an owner-reviewed registration
contract decides which observations are mandatory, which alternatives may substitute,
which are merely corroborating, what provenance/trust domains must be independent,
and what validity/freshness semantics apply. Runtime evaluates that declared contract;
it does not semantically improvise sufficiency. Historical events, snapshot state, and
continuously maintained state have different validity semantics and must not share one
TTL/decay rule.

Principal identity uses the same Capability/Provider/Evidence path when needed: a
recognition claim and an authentication claim are different factual claims with
different evidence requirements. Gateway still owns addressedness, while Host policy
owns authorization and consent for a specific effect. Identity evidence does not gain
those authorities merely by being strong.

Negative historical claims require closed-world coverage. `no retained record` means
only that no retained record is available unless collection, capture, and retention are
known complete for the relevant claim. Sampling, capture failure, expiry, redaction, or
privacy deletion therefore normally produce `unknown`, not `false`; no universal
privacy tombstone is required. Response must be able to express that ordinary unknown
state without rounding it into a confident denial.

Qualified current claims are revisable Situation derived from immutable observations,
not a new permanent belief database. New evidence may move a current claim from
`established` to `stale`, `contradicted`, or `unknown` without rewriting the original
observation.

When uncertainty can be resolved cheaply by reality, prefer acquiring evidence
through perception, a provider/tool read, or clarification over spending longer
LLM inference guessing. Planner may express that as ordinary Work with
`step_purpose=acquire_information` and a bounded `expected_outcome` describing the
observation that would enable progress. Gaze/body/perception remains an ordinary
Capability choice and still obeys its normal safety/provider contract. The expected outcome
is prospective and falsifiable, never Evidence: terminal re-entry presents the retained
Planner expectation beside fresh trusted Evidence, and the same Planner owns any semantic
revision when reality disagrees. No prediction engine or Active-Perception agent is needed.
Deeper commitment requires stronger evidence, authorization, and provenance.

#### 4.14.8 Event-driven cognition without a Mind-level scheduler

Continuous Mind does not mean continuous LLM inference. Raw sensor frames and
runtime churn should be filtered near their source into meaningful observations.
Even a meaningful observation should wake cognition only when its state delta is
relevant to an open responsibility, current interaction, current Work,
authority/safety boundary, or another material concern.

`Attention`, `Salience`, `Readiness`, `Affordance`, and `Working Set` therefore do
not currently justify independent persistent Mind state:

- salience is a relation between what changed and what currently matters;
- readiness is a derived decision over current meaning, evidence, dependencies,
  risk, authority, and capability state;
- affordance is derived from provider capability plus current Situation and
  constraints;
- working set is a bounded projection of relevant Situation, Goals, Work, Memory,
  and interaction evidence; and
- compute preemption/scheduling belongs to runtime, while valuable resumable
  cognition belongs in existing Work/continuation artifacts.

A relevant state change may produce no cognition, fast cognition, a model-owned decision
to remain silent/no-change, or a justified escalation to slower cognition inside the existing
authority. Fast and Slow cognition are different cognitive timescales/resources, not mandatory
sequential stages. Runtime decides only whether authoritative source state actually changed and
whether source-specific mechanical churn should be admitted at all. Once a meaningful Situation
revision is admitted, Host does not map provider/social/domain values to `local|fast|slow`; one
bounded Fast semantic pass owns relevance and may escalate when deeper reasoning is actually
warranted. This keeps prioritization in cognition rather than a hidden Runtime decision table.

Open responsibilities wait passively until reality makes new progress possible.
Provider results, user clarification, timer events, scene/body changes, memory
retrieval, or other relevant state changes may reactivate cognition. Not every
reactivation trigger is itself Evidence. A structured wall-clock condition may be a
trusted mechanical readiness transition with zero `evidence_refs`, but it must remain
bound to the exact Goal/current Plan and retained original Responsibility provenance.
Situation revisions likewise preserve the provenance of their admitted trusted
observation/Evidence instead of manufacturing new truth in Host. In every case the
trigger says only that cognition may be useful now; it never chooses response or Work.

A bounded sleeper/checker over already-structured due conditions is Runtime scheduling,
not ambient cognition: it performs no semantic interpretation or model call until a
condition is actually due. The Host must not infer timers from free-form Goal text. Do
not implement a background `while true: think()` loop or a giant numeric priority
engine. Implementation structure follows the same rule: extracting a large orchestration
subphase is valid only when the helper stays on the existing authority owner, returns typed
mechanical state, and preserves cancellation/Evidence semantics. File-size reduction alone
is not authority for another service or manager.

#### 4.14.9 Memory, learning, and recovery

Evidence history is not Memory. Evidence answers what happened; Memory is the
selective retention of meaning worth making available to future cognition.
Situation answers what matters now; Memory answers what may matter again later.
Chromie therefore treats retention as a two-tier hierarchy rather than one flat prompt bag:

- **Working / temporary Memory** lives in process memory and retains detailed recent dialogue,
  discourse focus, active Goal meaning, session-scoped extracted Memory and current interaction
  state needed for immediate cognition. It is bounded and disposable.
- **Long-term Memory** is durable and deliberately more summarized/abstract. Consent-bound
  profile Memory uses the protected durable Memory store; unfinished Goals may use the existing
  task-context store and are projected back to cognition as compact Goal summaries.

The tiers are representations, not new semantic authorities. A canonical Goal remains one Goal
even when its current detailed projection is in RAM and a durable summary is on disk. GA may
compare both tiers when deciding continuity; it never treats storage tier, lexical overlap or
recency as proof of identity. UMI receives working Goal human meaning but not long-term Goal IDs;
selectively activated long-term personal Memory may still provide ordinary human-level context.
The Host owns both stores. Ordinary transient facts stay in Working Memory.
Two inputs can reuse this selection path without sharing authority.

| Input | Capture and eligibility | Consumers |
| --- | --- | --- |
| Addressed turn | The pending utterance can cue recall before publication to history. Host assembles one context snapshot including any fresh, trusted local observations. Only admitted input becomes accepted dialogue. | The admitted turn and its snapshot reach UMI. Each role gets the Memory it is allowed to use. Planner still needs current evidence to assert physical state. |
| Goal-free observation | The trusted event supplies subject references and its own audience. A missing audience cannot inherit disclosure from a previous turn. | Activation and SC share the filtered selection and bounded playback receipts. A superseded result cannot authorize delivery or a write. |

[Context Assembly](COGNITIVE_GATEWAY.md#44-context-assembly--上下文组装)
controls observation freshness and admission size. The
[Memory owner](MEMORY_EXTRACTION.md#cognitive-projections-and-storage-lifetime)
filters expiry and disclosure, ranks both tiers together, then fits whole
entries to each role's budget. This procedure selects existing evidence without
reinterpreting the request, changing remembered content or calling another model.
The same contracts apply to a room and a cabin. Device control remains with the
trusted execution path and each provider's own policy.

`Experience` does not currently require a separate first-class store. Important or
repeated outcomes may produce an experience candidate; selective Reflection may
turn a supported reusable interpretation into bounded Memory. A completed Goal may
be evidence for learning even though it may not be reopened. Provider-internal
procedural learning remains provider-owned, and ordinary cognition cannot promote
experience directly into Stable Mind identity/values or invent a new provider
capability.

Online adaptation is deliberately weaker than shared learning. Reflection proposes the
semantic lesson; trusted policy limits the maximum scope and lifetime; the existing
Memory owner materializes an ephemeral entry and role-appropriate projections expose
it to future cognition. `scope` answers what may consume the lesson; `lifetime`
answers how long it remains valid. A conversation/Goal that never naturally closes
must not make a local calibration de facto permanent. Existing expiry/retention
mechanics should be reused before inventing a new adaptation lifecycle subsystem.

Learning is therefore a promotion process with explicit authority boundaries,
not a `LearningState`. Forgetting/decay is retention policy, not another cognitive
subsystem. Online Reflection cannot replace future reasoning with cached semantic
decisions, directly tune global escalation propensity, or mutate shared cognitive
policy. Cross-episode claims such as "Fast systematically under-escalates" require
offline aggregation/evaluation and owner-governed promotion. Reflection cannot rewrite
historical Evidence, trusted outcome records, prior speech, provider authority, or
Stable Mind.

Across restart, durable unfinished Goals, Memory, Stable Mind, and the minimum
trusted Work/Evidence required for continuity may survive according to their
owners' durability rules. Volatile Situation and provider/environment state are
revalidated/reconstructed. `Recovery` and `Identity Continuity` emerge from those
persistence/revalidation boundaries rather than requiring another Mind-state
object.

#### 4.14.10 Mutation authority

Cognitive roles are distinguished not only by model/prompt but by which semantic
owner they may establish or revise:

- qualified cognition may revise soft/reconstructable Situation interpretation but does
  not rewrite trusted Evidence;
- Goal Association owns association and continuity: which open Goal a Responsibility
  continues, and that an unassociated one becomes a new Goal related to or superseding
  named Goals; trusted lifecycle code materializes the new Goal's identity and WHAT from
  UMI, and the Host commits the Goal write;
- Planner owns chosen Work/Plan semantics, communication Needs, and current-state Work changes
  without rewriting user Responsibility meaning or execution history;
- trusted validation/runtime owns authorization, request correlation, execution,
  and outcome records but does not reinterpret user meaning;
- Reflection may challenge current Situation/Goal/Plan/Memory within those
  owners' rules but cannot become a second authority for Evidence, provider
  contracts, effects, or Stable Mind; and
- external text enters as data/Evidence and cannot acquire authority over Stable
  Mind, safety, privacy, or capability contracts through prompt content.

Cross-cutting information does not gain an `owns` relationship merely because several
stages consume it. Evidence qualification, retention/privacy policy, and bounded
adaptation refine inputs to existing owners and cannot inherit those owners' downstream
authority. Implementation should encode these boundaries using existing contracts
where possible rather than creating a universal `AuthorityManager`, `BeliefManager`, or
`AdaptationManager`.

#### 4.14.11 Continuous Mind constitution

The synthesis above reduces to a small set of invariants:

1. **Reality enters through Evidence, not through intention.**
2. **Situation is revisable interpretation, not historical authority.**
3. **Persist an unfinished owned responsibility as Goal only when continuity is
   needed.**
4. **Progress whenever meaning, dependencies, readiness, authorization, and
   safety are sufficient; Goal or Planner is not a universal barrier.**
5. **Planning is Work formation when direct progress is insufficient, not a
   mandatory stage.**
6. **Promote meaning only when another canonical artifact needs continuity,
   authority, or durable reuse.**
7. **Current canonical meaning may be revised with provenance; committed history
   is never silently rewritten.**
8. **After upstream meaning changes, revalidate downstream semantic compatibility
   and preserve compatible Work.**
9. **Once an error has crossed into external action or speech, repair forward.**
10. **Memory provides reusable past meaning; it does not replace fresh grounding.**
11. **Stable Mind and external/trusted authority boundaries cannot be rewritten by
    ordinary cognition.**
12. **When reality can cheaply resolve material uncertainty, acquire evidence
    instead of thinking harder.**
13. **Evidence integrity is not evidence sufficiency; factual claims are established
    only by claim-specific qualified evidence.**
14. **Online learning may refine bounded future context, but it cannot replace future
    reasoning or mutate shared cognitive policy.**
15. **A useful provisional conversational act may precede completed cognition, but it
    never closes the Responsibility merely because speech was delivered.**
16. **Later cognition reconciles against what was actually delivered: unchanged meaning
    stays silent, additive meaning emits only the delta, and contradiction repairs forward.**
17. **Deliberation is bounded work of the existing Core, not a persistent Belief Manager,
    semantic reviewer, or ambient background loop; SC owns ordinary communication
    and deeper reasoning retains the invocation's exact Goal/Work permissions.**
18. **Chromie is one persistent social Self; family/friend/stranger are relationships and
    Situation, not Persona modes.**
19. **Identity, relationship, privacy, factual trust, and authorization remain distinct.**
20. **A meaningful trusted Situation may be worth cognition without an open Goal; readiness
    provenance is required, but a fake UserTurn/Responsibility/Goal is forbidden.**
21. **Social initiative is optional, low-commitment, and consequence-bounded; silence and
    continued observation are successful outcomes.**
22. **Capability availability does not create demand. Mind determines what matters; cognition
    determines what is appropriate; Capability is only a possible means.**

The architectural shape is therefore not a new `ContinuousMind` manager. It is
the continuous evidence-driven evolution of a few truth owners:

```text
                    Stable Mind
                         |
                         | constrains
                         v
Evidence ----------> Situation <---------- Memory
   ^                     |
   |                     | understand / revise
   |                     v
   |              ready Progress OR Goal
   |                     |
   |               Work / Plan if needed
   |                     |
   |              trusted externalization
   |                     v
   +------------------ Reality
```

Capability/provider truth constrains which Work is actually possible. New
Evidence continuously revises Situation and may make open responsibilities ready,
invalidates assumptions, close/reopen Goals, or make selective deeper cognition
worthwhile.

This synthesis is now the architecture baseline for the next implementation
slices. `SituationProjection` v3 is implemented as bounded live current
interpretation: working-set identity may be accompanied by small revisable
interpretation tuples and exact authority-owned source references, while source
payloads remain outside Situation. Meaningful provider Runtime-state transitions
are production trusted ingress and are explicitly not promoted to Evidence. Soridormi's
MuJoCo marker adapter is the first concrete ambient scene ingress: provider change identity
allows mechanical maintenance of Goal-free current Situation without invoking cognition.
Real camera/body/environment adapters remain source-specific future work. The owner-approved
#60 new-request contract separates requested temporal WHAT
from its planned HOW. UMI preserves the complete requested time wording in its
outcome. Planner authors the normalized `due_at_ms` and exact `source_quote` in
its time condition; GA does not normalize or bind a timestamp. The Gateway's
immutable `received_at` anchors elapsed time but does not establish the user's
local timezone. Missing clock or timezone meaning is a Planner gap. Host checks
source ownership, explicit ISO timestamp consistency and future readiness; it
never infers a human time from prose. The initial source-bound waiting branch
currently scopes all selected Goals to waiting; mixed newly scheduled and ready
Goals require further qualification. Older typed `ready_at` remains enforced.
Structured time-condition registration remains Planner-owned HOW: a canonical Plan may
carry bounded Goal/time conditions for executable Work, while ConversationState adds
only Plan identity and immutable Responsibility provenance before durable registration.
Host may wake a due condition mechanically but may not infer a deadline from Goal prose.
Remaining detail questions—exact Goal revision provenance, resumable
cognitive artifacts, durable scoped consent/privacy, and multi-user identity—must
be solved against these invariants without reopening the whole ontology or
pre-creating one manager per concept.

#### 4.14.12 Human-like behavior emerges across time

Chromie should not imitate human biology or claim consciousness. The useful target is
observable temporal coherence: one stable self remains attentive to a changing
situation, makes proportionate progress, notices what actually happened, and continues
only the part of a responsibility that is still owed. This behavior must emerge from
the existing truth owners and execution boundaries rather than from a `HumanManager`,
emotion simulator, or another response author.

The following episode-centered view complements the Charter's canonical ownership
graph. It shows how the same owners cooperate over time; it is not another runtime
pipeline or a replacement architecture.

```mermaid
flowchart TD
    USER["Person-authored input"] --> GATEWAY["Cognitive Gateway<br/>attention, context, admission"]
    GATEWAY --> CONTROL{"Protective control?"}
    CONTROL -->|"stop, cancel, emergency"| REFLEX["Deterministic reflex<br/>revoke, cancel, or E-stop"]
    CONTROL -->|"ordinary admitted turn"| UMI["User Meaning Interpretation<br/>Responsibility / WHAT"]

    UMI --> PLAN["Planner pass<br/>smallest useful Work commitment"]
    UMI --> GA["Goal Association<br/>canonical continuity when needed"]
    PLAN --> WORK["Communicative / Capability Activities"]
    PLAN --> PROV{"Provisional conversation?"}
    PROV -->|"yes"| DELIB["Bounded SC deliberation<br/>communication-only; no permission widening"]
    PROV -->|"no"| WORK
    DELIB --> RECON["Delivered-claim reconciliation<br/>silence / delta / repair"]
    RECON --> WORK
    GA --> GOALS["Canonical Goals<br/>unfinished Responsibility"]

    WORK --> HOST["Host validation<br/>authorization, confirmation,<br/>resources, versions, safety"]
    HOST --> RUNTIME["Trusted Capability Runtime"]
    RUNTIME --> PROVIDER["Vocal, tool, Soridormi / peer Providers"]
    PROVIDER --> EVENT["Asynchronous Runtime event<br/>what happened"]

    EVENT --> WORKSTATE["Actual Work state"]
    EVENT --> CORRELATE["Host request / Activity / Goal correlation"]
    CORRELATE --> EVIDENCE["Trusted Evidence<br/>what is true"]
    REFLEX --> EVIDENCE

    UMI --> RESP["Responsibility<br/>what remains owed"]
    RESP --> STATE["Bounded current state"]
    GOALS --> STATE
    WORKSTATE --> STATE
    EVIDENCE --> STATE
    SITUATION["Situation / interaction state"] --> STATE

    EVENT -. "meaningful transition" .-> OPP["CognitiveOpportunity"]
    EVIDENCE -. "new relevant truth" .-> OPP
    GOALS -. "material continuity change" .-> OPP
    SITUATION -. "material relevant change" .-> OPP
    OPP --> REENTRY["Planner re-entry"]
    STATE --> REENTRY

    REENTRY --> DELTA["0..N Activity changes<br/>answer / act / query / reuse / cancel / replace / clarify / repair"]
    REENTRY --> QUIET["No new Activity<br/>continue / wait / listen / remain quiet / close"]
    DELTA --> HOST

    USER -. "credible barge-in" .-> YIELD["Suppress stale output<br/>preserve unrelated Work"]
    YIELD --> GATEWAY
```

SC communication, Goal continuity, Work, and Evidence may mature at different rates.
That overlap should feel like ordinary attentive behavior rather than a visible module
pipeline:

- a simple complete answer should not create durable Goal state or wait for unrelated
  cognition;
- a useful but explicitly provisional answer may be delivered quickly, keep its
  Responsibility open, and authorize one bounded deliberative continuation without creating
  a persistent belief object or background-thought loop;
- an acknowledgement should add useful common ground, not fill silence while nothing
  has been committed;
- ready safe Work may advance while speech, Goal Association, or unrelated slower
  cognition continues within existing resource and authority rules;
- result arrival should update cognition immediately but should enter speech at a
  natural opening unless safety or an explicit delivery obligation requires pre-emption;
- a follow-up should use retained Goal and Interaction Ledger state and communicate
  only the still-needed delta instead of replaying the whole prior turn;
- a correction should revise current meaning, preserve compatible Work, and repair
  already-spoken or already-executed commitments forward; semantic equality/conflict is
  decided by the same Core speech authority, while Host exact-text suppression remains only
  a mechanical duplicate-delivery guard;
- Stable Mind should keep identity, values, and expression coherent while Situation,
  Goals, Plans, and Memory remain appropriately revisable; and
- harmless awkwardness or missed optional expression may remain imperfect, while
  unsupported claims, unsafe effects, and material misunderstanding still fail closed.

This temporal behavior does not add a new runtime state called `rhythm`. It is assessed
through existing episode evidence: Planner commitment, first PCM and playback timing,
barge-in and cancellation, Goal/Work continuity, Evidence re-entry, response-delta
delivery, repetition, unsupported claims, and safe-idle outcomes. Improvements should
remove avoidable serial waits and duplicate cognition before weakening any truth,
authorization, or safety boundary.

#### 4.14.13 Persistent Social Mind — person first, family as primary habitat

Chromie's target social architecture is **person first**. She is one persistent
owner-approved twelve-year-old-girl social identity with her own continuity, interests,
relationships, experience, and current concerns. She spends most everyday life with her
family, so family relationships provide unusually dense shared history, norms, common
ground, and salience; family is not a `FamilyMode`, service Persona, role router, or
privileged authorization path. The same Chromie may be with family, meet a stranger, make
an acquaintance or friend, disagree, wait, observe, help, or continue her own activity
without replacing Stable Self.

This target generalizes Continuous Mind in four directions without adding a new semantic
manager:

1. **Social world is Situation + Memory, not a SocialGraph authority.** Person identity,
   relation-to-Chromie, person-to-person relation, shared experience, current interaction,
   and uncertainty are represented through bounded Memory/Situation projections with
   provenance. A relationship may be inferred/revised from real introductions and repeated
   interaction, but a label such as `friend` is never a permanent fact merely because one
   model emitted it.
2. **Relationship modulates cognition but does not authorize.** Familiarity, closeness,
   affection/care, factual trust, social permission, privacy/disclosure scope, and effect
   authorization are separate axes. `Identity != Relationship != Authorization`; knowing
   or liking someone cannot bypass confirmation, safety, authentication, consent, or
   privacy policy.
3. **Life is not a list of Goals.** A current interest, curiosity, relationship concern,
   expectation mismatch, or socially salient event may remain soft Situation/Memory meaning
   without becoming an unfinished Responsibility. Goal is created only when a concrete
   outcome genuinely needs continuity. Do not manufacture Goals such as `welcome_dad` or
   `cheer_up_friend` merely so spontaneous cognition can enter the existing task loop.
4. **Initiative is progressive and restrained.** A meaningful social/world transition may
   justify a cheap readiness decision, then no action, observation, one low-commitment
   question/greeting, or ordinary Goal/Work cognition if a real Responsibility emerges.
   Small, reversible, low-interruption social initiative is the default shape; effectful
   autonomous action requires separately governed authorization and is not created by
   relational salience.

The target ingress is therefore two-source, one-Mind:

```text
person-authored speech
    -> Gateway -> UMI -> Responsibility cognition

trusted world/social transition
    -> Situation revision -> derived relational/situational salience
    -> CognitiveOpportunity (Goal-bound when continuing Responsibility,
                             Goal-free when only Situation itself is salient)
    -> SC inside the same Core (communication-only for Goal-free input)

same Core
    -> silence / observe / speak / form Work only with admitted Goal/Work authority
    -> observe reaction/outcome
    -> Situation + Memory + optional bounded Reflection
```

A Goal-free opportunity fabricates no UserTurn, UMI result, Goal, Evidence, consent, or
conversation obligation. It carries exact source/Situation provenance and may legitimately
end in silence. If Chromie self-initiates speech, that Communicative Activity must cite the
Situation/opportunity provenance rather than a fake user Responsibility. If the interaction
then creates a concrete owed outcome, the normal Goal/Planner/authorization boundaries take
over.

The first relational-salience implementation remains reconstructable rather than adding a
new Mind object, but semantic salience is not implemented by Host rules. Runtime derives one
semantic Situation signature for correlation, activates only disclosure-safe Memory for the
exact Situation subjects and trusted audience, and projects delivery-qualified Interaction
history. Planner's bounded Situation invocation then decides whether the current change
matters, whether interruption is appropriate, and whether to remain silent or speak once.
Relationship/shared experience, uncertainty, consequence, privacy, and prior delivery are
semantic inputs to that judgment rather than string/event decision tables. There is no
numeric social priority score, persistent salience record, `SalienceManager`, or person/event
keyword routing.

The first source-neutral social-world ingress also preserves exact trusted audience context.
`SituationProjection.audience_refs` changes the Situation signature and feeds Memory's
disclosure gate. A source-specific adapter may provide stable person/principal refs and the
complete audience only after its own sensing, identity, privacy, and trust boundary; Host
never infers them from relationship Memory or scene labels. Unknown/partial audience remains
empty and keeps audience-gated Memory hidden.

`Social Attention` remains intentionally narrower than social cognition: it may add
optional gaze/posture/expression around a concrete primary Activity, but it does not own
person recognition, relationship inference, emotion interpretation, initiative, or social
reasoning. Likewise, `Reflection` may turn supported social surprise/correction into
bounded future Memory, but may not cache permanent judgments such as "Anna never wants to
talk about feelings" or mutate Stable Mind/shared policy.

The first production-neutral Goal-free source slice is implemented. Typed
`SituationRevisionObservation`/`CognitiveOpportunity` may omit Goal IDs only with an exact
Situation digest and trusted source provenance. The opportunity carries bounded source and
subject refs, and replaying the same Situation digest creates no cognition. The Goal-free
Situation path invokes Social Cognition, not the Planner: SC can only remain silent or author
one exact context-grounded low-commitment utterance; its schema contains no Capability Work,
Goal mutation, confirmation or effect authority. Complete decisions receive no second model
review, and an unavailable SC fails quiet. SC keeps its ordinary exact Activity/wording
validation. Host checks all
source/subject, identity, delivered-repair and Memory-candidate constraints before writing
Memory or materializing speech. This Goal-free contract supplies no Responsibility and
cannot use the separately approved UMI-before-GA safe-read permission. The first
relational-Memory/privacy source slice is also implemented without a new social
owner. `MemoryEntry` carries bounded relation/subject/source-person/audience/disclosure
provenance; exact Situation subject refs participate in deterministic activation; and
privacy-aware entries are filtered before model projection. Unknown/private social Memory
remains retained but hidden, audience-gated Memory requires an explicitly resolved current
audience, and Goal-free cognition deliberately infers none. Ordinary model/interaction
Memory cannot grant itself `public` disclosure; permissive scopes enter only through the
dedicated already-trusted relational Memory ingress. Structured relational Memory
is not admitted to the existing durable owner-profile store. Concrete social/perception
source adapters, trusted principal/audience resolution, salience, feedback, and target
qualification remain open. `ROADMAP.md` owns their implementation order and `STATUS.md`
remains the evidence authority.

## 5. Continuous cognitive loop

The maintained architecture is a state-driven loop with multiple cognitive
timescales, not a mandatory module pipeline. Person-authored turns and trusted
non-turn Situation transitions are different ingress shapes: only the first passes
through Gateway/UMI as new user meaning; the target non-turn path revises Situation and
may create a bounded readiness opportunity without fabricating a turn or Goal.

```text
Admitted User Turn + bounded Session Context
  -> User Meaning Interpretation (UMI)
       Responsibility + Goal relation + bounded unresolved meaning
  -> Social Cognition -> author first Communicative Activity (Planner authors no words)
       -> one primary truth/provenance result -> validated Activity or silence
  -> concurrent continuation from the same UMI result
       |-> Planner -> Activity Plan + communication Needs + input resolution
       |     |-> ready Capability Activities and still-needed communication Needs for SC
       |     |-> user-resolvable clarification only when needed
       |     `-> honest unavailable outcome for what it cannot do now
       `-> Goal Association -> Goal continuity; trusted code commits Goal identity/version
  -> bind each Activity to the applicable per-Goal Runtime task-list views
  -> deterministic validation/authorization/resource scheduling
  -> trusted execution -> observation/Evidence
  -> reconcile current Responsibility and each Goal
  -> close, correct, replan, clarify, reactivate, or continue
```

The loop preserves one semantic authority even when work overlaps in time.
Responsibility evidence alone does not authorize provider work. Planner may author
safe side-effect-free reads that Runtime validates and starts while GA completes; all
effectful/commitment-bearing Capability work still crosses canonical Goal grounding,
confirmation, authorization, resource, and provider-safety boundaries.

Goal Association is therefore always the sole canonical Responsibility/continuity commit
boundary. It runs concurrently rather than acting as a wall-clock gate. The
Planner is the
exclusive intention-forming owner of Capability selection and executable arguments.
SC owns each still-needed communicative delta and any optional expression
for its concrete immutable communicative acts in that same result; cognition
milestones do not create anchors. Decoration never independently owns response
wording. Provider observations are cognition events, not merely terminal inputs to
a speech formatter.

The implemented substrate covers provider-neutral Responsibility evidence,
independent SC interaction, explicit Goal binding, Planner-owned Capability
selection, and SC-act-anchored optional expression. Sections 4.11–4.13 retain the broader
problem-space inventory and the compression discipline that produced Section
4.14. They are no longer an instruction to pre-create the candidate concepts as
persistent state; future implementation starts from the compressed baseline and
adds a new owner only when a concrete lifecycle or authority gap proves it
necessary.

### 5.1 Model-facing Goal Association boundary

The source implementation may separate representation and prompt mechanics without creating another authority. `agent/app/goal_association_contract.py` contains Pydantic model-facing DTO/typed representation; `agent/app/goal_association_schema.py` contains constrained-decoder schema construction; `agent/app/goal_association_validation.py` contains deterministic normalization, grounding/conflict, and Responsibility-conservation checks; `agent/app/goal_association_prompt.py` contains bounded prompt projections and system-prompt text. `GoalAssociationResolver` remains the single model-invocation/continuity transaction; it materializes the canonical `GoalAssociationResolution` (new Goal identity and WHAT copied mechanically from UMI), and the Host's conversation state commits it. None of these extracted mechanical modules may acquire a model client, runtime state, Goal commit, tracing, or an independent repair/decision lifecycle.

Goal Association must not expose Chromie's persistence and lifecycle objects
directly to the language model. Its model-facing output is intentionally small
and explicitly discriminated:

- `associations[]` for relationships to exact open retained Goal IDs;
- `new_goals[]` for current UMI source refs that no retained Goal owns, each with
  exactly `source_responsibility_refs`, `related_goal_ids` and
  `supersedes_goal_ids`; trusted code inherits the Goal's meaning from UMI;
- `referent_updates[]` and `resolved_references[]` for scoped discourse referents;
- at most one `cognitive_requests[]` entry each for Planner and SC.

There is no `decision` discriminator and no `clarify`/`clarification` output
branch (`GoalAssociationModelOutput`). The no-candidate segmentation output
carries a representational `decision` of `create_goals` or `no_goal` only.
Continuity facts GA cannot resolve remain UMI meaning uncertainties for the
Planner, and any question to the user is expressed by SC.

Goal Association has one bounded semantic transaction. Its primary model result
conserves the accepted UMI Responsibilities while deciding only canonical Goal
identity and continuity, and may receive one mechanical DTO repair. There is no
second coverage reviewer, fresh interpretation, or final semantic audit. A
semantic, grounding, or Responsibility-conservation rejection fails closed. No
later stage may restore fields from an earlier candidate, reinterpret UMI meaning,
or hand Goal meaning to Planner. The complete logical invocation DAG is:

```text
primary interpretation
  -> optional one DTO repair
  -> deterministic provenance and Responsibility-conservation validation
  -> commit or fail closed
```

Transport retry of the exact same model request is provider/client reliability,
not another semantic invocation. Goal Association records both separately. A
terminal semantic-contract failure commits no partial Goal, starts no effect, and
does not become capability-unavailable, execution-failed, empty-result, or
user-ambiguity truth. Clarification is valid only when the user can actually
resolve ambiguous or missing semantic information.

GA output never carries reasoning beyond the bounded non-authoritative
`reason_summary`, translations, route labels, model failures, or validator
diagnostics. Goal Association also does not receive prior
routing or validation failures as semantic evidence; the admitted user turn,
bounded Goal/dialogue state, and trusted evidence remain authoritative.

The host owns all transport and persistence mechanics, including turn IDs,
association IDs, goal IDs, versions, source text, default object/constraint
containers, metadata, and construction of the canonical
`GoalAssociationResolution`. Model-authored copies of those Host-owned Goal
fields are rejected rather than ignored or merged into canonical state; the
bounded model may revise one invalid schema result, but the Host never treats
transport noise as semantic input.

A new Goal inherits UMI's complete contextual intention without a result category.
GA does not author modality, methods or media-operation fields. Planner decides whether
trusted state already satisfies that intention or Capability-backed Work and Skills
are needed. Selected Capability/Activity records carry Runtime execution facts. No
missing category supplies permission, and ordinary words cannot fulfill a physical
request. Older retained typed Goal constraints remain binding for their exact revisions.

The live UMI contract preserves named entities, quantities and temporal meaning in
the complete natural-language outcome. It emits no typed parameter bindings or
Goal relationships. GA inherits new Goal description and success criteria from the exact UMI source ref; it does not classify a resource or author a
parameter table. Existing typed Goals remain supported as retained authority, not
as a second live UMI wire.

Planner performs unit conversion, defaults, capability argument mapping and new
future readiness. Intent-derived Planner arguments cite closed token spans on the immutable
`UserTurnEnvelope`; trusted code, not the model, materializes exact owned quotations into
canonical parameter provenance. Retained typed values remain binding and cannot be
overridden by a span or quote. These are mechanical provenance checks, not proof of
meaning or semantic conversion.
Missing execution data is a Planner input gap; genuine ambiguous intent remains
UMI-owned. Host never extracts place names, chooses referents or rewrites meaning.

Goal semantic information and Planner execution information are distinct. A
material entity or parameter that determines what Chromie owes the user must be
resolved at the Goal boundary from the authoritative turn, discourse/referent
state, retained Goal bindings, or other authoritative references exposed through
Situation. Planner owns only how to realize an already-defined outcome. A
material-binding provenance contradiction is not repaired by copying values from
an earlier candidate or by narrowing the Host schema to a guessed clarification.
The primary Goal Association DTO may receive its one mechanical repair. A semantic,
grounding, or Responsibility-conservation rejection is terminal at that authority;
GA does not launch a reviewer or fresh interpretation to rewrite UMI meaning. A
genuine unresolved meaning returns through the designated UMI/user-clarification
path. Invalid or incomplete output fails closed with no Goal commit or effect.

Fast/Deep User Meaning Interpretation are depths of the same WHAT authority. Their maintained
model-facing contract is provider-neutral Responsibility evidence only: intended outcome,
complete material meaning, typed unresolved meaning, cognitive requests and confidence.
There are no `chat`, `tool`, `memory`, `robot_action`, `deep_thought`, route, intent,
Capability, Activity, or provider-selection branches in the current UMI contract.

The maintained UMI transaction is deliberately bounded:

```text
primary Fast User Meaning Interpretation from the authoritative admitted turn
  -> deterministic validation of primary-result source/coverage evidence
  -> accept when WHAT is sufficiently resolved
  -> otherwise at most one source-based Deep User Meaning Interpretation when consequential
     ambiguity remains in intended outcome, scope, Goal relation, or referent
  -> accept or fail closed
```

Deep User Meaning Interpretation receives authoritative source context rather than the Fast DTO and
uses the same WHAT-only authority. It is not a repair reviewer and receives no additional
Capability/planning authority. Planner—not UMI—owns execution-input completeness,
input-source/default policy, clarification selection for HOW, exact Capability identity,
arguments, Work, timing, and word-free communication Needs. Deterministic validation may reject malformed
or authority-violating UMI output, but it must not manufacture user meaning. Rejected typed
dimensions are removed from the one constrained recovery surface so Deep UMI cannot preserve
the invalid field by moving an unrelated duration, direction, or action into it. Malformed
serialization fragments inside binding values are DTO corruption, not semantic facts.
Conversational grounding follows the same rule: a vocative does not become a second effect;
a repeat request binds the exact most recently accepted assistant utterance; and a standalone
low-information symbol without resolving context retains unresolved intended meaning rather
than being treated as an echo request or nearby body action. A question about whether a
person, object, or event is currently present in the surroundings remains observed
information even when phrased conversationally as what Chromie thinks.

A semantic interpretation failure is retained as `interpretation_unavailable`; it must not
be rounded into capability inability, execution failure, an empty result, or a user-facing
pipeline diagnosis. Transport retry of the exact same immutable model request remains
provider reliability rather than another semantic invocation.

### 5.2 Stable-to-volatile model prompt ordering

Issue [#17](https://github.com/TimeTreker/chromie/issues/17) owns the architecture
and documentation contract; dependent Issue
[#18](https://github.com/TimeTreker/chromie/issues/18) owns the runtime boundary
and evidence. Prompt layering is an inference-efficiency contract inside the
Cognitive Core; it does not create another semantic authority or cache a model
decision.

Every Agent request through the maintained Ollama boundary must be designed in
this order:

| Layer | Content owner | Mutability and invalidation |
|---|---|---|
| 0. Constitutional foundation | Cognitive constitution | Stable Chromie identity, proposal/evidence rules, and authority invariants only; any contract revision invalidates the prefix. |
| 1. Exact identity/world projection | Identity and world-context owners | Owner-approved identity, personality, relationship, and genuine world assumptions only while their exact rendered version is unchanged. Age, relationship, locale, policy, or world updates invalidate the projection. |
| 2. Agent operating contract | Exact prompt family | Goal Association, Planner, safety, truthfulness, commitment, and output responsibilities. A role or schema-contract change invalidates the prefix. |
| 3. Exact capability contract | Capability/Agent Skill/schema owners | Bounded catalog, schema, and Agent Skill projections only while exact availability, content, ordering, and version remain unchanged. Any difference invalidates the projection. |
| 4. Session context | Core context assembly | Conversation, active and retained Goals, the Goal-scoped Interaction Context projection, discourse state, memory indexes, scene observations, runtime state, and evidence. Always volatile. |
| 5. Current turn | Admitted turn and current attempt | Authoritative user input, current time, temporary observations, validation feedback, and attempt-local repair state. Always last and volatile. |

Layers 0 through 3 are a stable-prefix candidate only when the same model and
prompt family receive an identical final rendering. “Stable” is a property of
exact content, not of a field name. Capability availability, owner-approved
identity/personality data, relationship facts, locale, and world assumptions
may change and must change the stable-prefix digest when they do.

Layer 0 may say that Chromie is the single user-facing identity, that model
output is a proposal until validated, and that effects require trusted
evidence. It must not contain a scene description, current time, owner
observation, relationship state, active Goal, capability availability, or
execution result. Layers 4 and 5 never move ahead of a supposedly stable block.
The current action intent belongs to the authoritative Goal/turn suffix; making
it explicit can improve inspectability, but prefix ordering does not itself fix
an incorrect Goal Association decision.

Ollama owns the provider KV/prompt cache. Chromie supplies an identical leading
request sequence to make reuse possible; it does not invent a cache-key API,
retain KV tensors, or infer a cache hit from matching source characters.
Different models cannot share that state, and unloading a runner can discard
it. Prompt layering therefore cannot remove a Qwen-to-Gemma model reload and
must be evaluated separately from model residency.

The final assembled request is still subject to the complete existing context
budget, schema decoder, repair, validation, confirmation, and fail-closed
contracts. Each layer is counted exactly once. A local version or SHA-256 digest
is invalidation and observability evidence only, not an Ollama cache key. Stable
placement never upgrades prompt text into policy or execution authority.

The Agent implements this contract with `LayeredPrompt`. The existing Ollama
`system` text is layer 0; exact identity/personality projections, fixed role
contracts, and exact Skill/catalog fragments are promoted ahead of one volatile
suffix. `OllamaClient` is the only final renderer. JSON Schema and generation
options remain out-of-band Ollama request fields: their digest participates in
the stable request-contract comparison, but their bytes are not falsely counted
as a model prompt prefix.

## 6. Goal continuity

### 6.1 Association precedes segmentation

The system must not begin by asking how many goals the current sentence
contains. It must first determine whether the sentence continues existing work.

Example:

```text
User: 给我拿杯咖啡。
Later: 冰的。
```

The second turn modifies the existing coffee goal. It does not create a new
“iced” goal.

Example:

```text
User: 给我拿杯咖啡。
Later: 顺便查一下天气。
```

The second turn creates a new weather goal while leaving the coffee goal
active.

When a user materially corrects an entity on an external-read Goal, Goal
Association reports the correcting Responsibility as a new Goal that supersedes the
old Goal if it is still open (or names it in `related_goal_ids` if it is terminal);
trusted code materializes the replacement Goal with UMI's corrected bindings, and
the old Goal is retained as history. If the corrected answer still depends on external facts, planning
must perform a new exact read. It may not relabel evidence produced for the old
entity as evidence for the replacement Goal. A direct response without a new
Capability is valid only when delivered evidence-bound dialogue names the same
Goal being answered.

### 6.2 Bounded candidate context

Goal association should consider a bounded projection of:

- recent Gateway-admitted dialogue turns, even when an earlier turn has not yet
  finished Goal Association;
- active goals;
- goals waiting for user input;
- goals awaiting confirmation;
- recently completed or cancelled goals when reference is plausible.

It also receives the bounded task/progress projection for those Goals. Dialogue
history answers *what was just said*; Goal snapshots answer *what semantic work
has already been validated*; task/progress snapshots answer *what is currently
planning, waiting, committed, running, recoverable, or terminal*. These are
different evidence classes and must not be collapsed into one recency heuristic.

It must not load unlimited history.

Candidate retrieval may narrow the context, but retrieval scores, recency,
entity overlap, and keyword matches are advisory only. They cannot decide the
relationship.

### 6.2.1 Accepted dialogue versus canonical Goal state

Conversation continuity has two publication boundaries.

1. After Cognitive Gateway admission, the exact normalized user turn is appended
   immediately to bounded conversation history as **accepted dialogue evidence**.
   This record carries no Goal ID, semantic binding, Task commitment, or execution
   authority.
2. After Goal Association validates, its model-owned Goal/association result is
   committed to canonical Goal/Task/discourse state. That semantic state may then
   guide later turns and planning.

User Meaning Interpretation therefore sees recent accepted dialogue plus whatever
canonical Goal/Task state already exists. Goal Association uses the same dialogue
evidence but is the only stage that decides how the current turn relates to the
bounded Goal set. Within one conversation, Goal Association is serialized at this
semantic-state boundary: a later association refreshes continuity after any association
already occupying that boundary commits, then reasons over the newest validated Goal
and Task state. Fast acknowledgement and Gateway admission remain outside that
serialization, so conversational responsiveness does not require semantic races.

The Host never manufactures a provisional Goal from the early dialogue record.
If a prior association is unavailable or fails, the later model may still reason
from accepted dialogue, but it must not pretend that an uncommitted Goal exists.

A failed or superseded-before-commit turn is annotated as such on its accepted dialogue
record. This is causal/transport evidence for later semantic reasoning, not a Host judgment about
what the failed turn meant. Consequently, a newer failed turn can remain the current conversational
subject even while an older Goal is the newest canonical Goal.

### 6.3 Ambiguity handling

When more than one active goal plausibly matches, Chromie asks a natural
question.

Bad:

> Select task ID goal_123 or goal_456.

Good:

> 你是说咖啡不用了，还是天气也不用查了？

The clarification wording is model-generated from goal summaries. Runtime code
only validates that referenced goal IDs exist.

### 6.4 Goal versioning

Every material goal modification increments the goal version.

A new goal version may invalidate:

- the previous plan;
- request-bound confirmation;
- queued work;
- an execution grant;
- stale response commitments;
- information gaps no longer relevant.

Old versions remain auditable and become superseded.

### 6.5 Goal continuity versus task lifecycle

Goal continuity is cognitive. Task lifecycle is operational.

- Goal continuity decides what the user is referring to.
- Runtime tasks record planning, waiting, confirmation, execution, completion,
  failure, or cancellation.

The two must be linked but not conflated.

The link is explicit and scoped. A model-facing semantic `goal_id` is not the
same identifier as the host `task_id`; the host resolves the semantic goal to
its owning task context and binds each canonical speech or skill request by
`source_goal_ids`. Provider completion, refusal, failure, timeout, or
cancellation updates every bound goal independently, but completed
information-acquisition Work does not by itself close a Goal. An `information`
Goal closes only when Social Cognition's evidence-bound answer is delivered and
cites committed completed execution Evidence
([Discourse Referents](DISCOURSE_REFERENTS_AND_VERIFIED_MEMORY.md#completed-goal-conversational-continuity));
until then it stays open, so a follow-up may still `continue` it. A failed or empty
lookup leaves it open as well; it ends through a later successful read,
cancellation or supersession. A conversational `speech` goal likewise remains
active until its scoped speech request has runtime delivery evidence.
This prevents a completed compound action from remaining in the active-goal
projection and being accidentally associated with a later turn.

Goal Association also receives a separate bounded projection of recently
terminal Goals. They are never association targets: a follow-up about a
just-completed result is a new Goal that names the terminal Goal in
`related_goal_ids`, and the terminal Goal keeps its state. This permits questions
about a just-completed result without reopening work or treating recency as
semantic authority.

### 6.6 Active goals protect conversational continuity

A goal remains conversationally active while its Responsibility is open, whatever
its Work condition: planning, waiting for user input, awaiting confirmation,
executing, paused, or `recoverable` after restart (a Work condition, not a Goal
state). It does not become disposable merely because no provider request is
currently running.

Soft-topic and idle-boundary heuristics must not clear active goals. A short
answer after a long pause may still resolve an existing information gap.
Candidate history remains bounded, but goal lifecycle is the authority for
whether continuity is still possible.

For a completed external-read Goal, a conversational follow-up may use only the
Host-marked evidence-bound dialogue that was already delivered for that Goal.
A verified-result index without that dialogue is provenance, not factual answer
evidence, and requires explicit retrieval, a fresh read, or escalation.

### 6.7 Conversation reset is a semantic control

Natural-language whole-conversation reset is a semantic decision and must reach
the Cognitive Core. The Host may apply a validated typed reset decision, but it
must not infer reset from a whole-utterance phrase table. Ambiguous cancellation
or reset language reaches Goal Association so the model can determine whether
one goal, several goals, a proposal, or the conversation is being changed.

## 7. Multi-goal segmentation

### 7.1 Independent responsibility test

A turn contains multiple goals when it creates independent user outcomes that
may be planned, completed, cancelled, or reported separately.

Example:

> 记住我只喝美式，然后帮我拿杯咖啡，再查一下天气。

Possible goals:

1. remember a coffee preference;
2. obtain coffee;
3. retrieve weather.

#### 7.1.1 Responsibility coverage is primary-result evidence

The UMI semantic model owns the judgment about what is an independent human
outcome. The Host must not reproduce that judgment with verbs, regexes, action
lists, provider names, or a second LLM reviewer. The primary UMI result therefore
contains the complete Responsibility inventory and the minimum source-grounding
evidence needed to validate each item. The same item owns its complete contextual natural-language outcome, required
value review, confidence and source span; no parallel
`audit_ref`/candidate-mapping representation rewrites those facts.

Trusted validation checks only mechanics:

- Responsibility identities are closed and unique;
- source references belong to the authoritative admitted turn;
- source spans cite known tokens in order (UMI names the first and last token of the words each Responsibility depends on; a start it leaves out is derived from the previous cited end); Responsibilities may share words, and only the same Responsibility repeated over the same span fails closed;
- output categories, body-effect categories and lifetime hints are forbidden on live UMI output;
- bindings, parameter tables, Goal relationship/identity and execution/provider fields are forbidden on live UMI output; complete material WHAT remains in the outcome;
- unavailable provider support does not remove the semantic Responsibility.

Completeness and independence remain one model-authored semantic decision in the
primary result. If that decision is unreliable, development improves the primary
prompt, schema, model choice, or deterministic representation and reruns the
aggregate semantic cohort. Production does not add a critic, coverage auditor,
resegmentation reviewer, or semantic repair call. The maintained UMI implementation
fails a malformed primary or Deep DTO closed rather than attempting the Charter's
optional semantics-preserving same-stage regeneration. Genuine semantic uncertainty
remains UMI-authored; GA may resolve only continuity-owned uncertainty from a selected
canonical Goal, after which any remainder follows the Planner/SC clarification or
fail-closed path.

Goal Association consumes the accepted UMI inventory and must conserve it while
deciding canonical Goal identity and continuity. Its primary result may be checked
mechanically for one-to-one Responsibility conservation, source provenance, and
inherited intent and retained typed-state conservation, but GA does not invoke another model to decide whether
UMI understood the user correctly. Planner likewise consumes canonical WHAT and
cannot reinterpret it from Capability availability. This keeps the earliest
semantic boundary responsible without paying for a live confirmation chain.

### 7.2 Plan steps are not goals

Example:

> 先看看有没有咖啡，没有就做一杯。

This is one goal with a conditional plan, not two user goals.

### 7.3 Segmentation output

For three independently accepted UMI Responsibilities, GA's new-Goal model wire is:

```json
{
  "decision": "create_goals",
  "new_goals": [
    {"source_responsibility_refs": ["r1"], "related_goal_ids": [], "supersedes_goal_ids": []},
    {"source_responsibility_refs": ["r2"], "related_goal_ids": [], "supersedes_goal_ids": []},
    {"source_responsibility_refs": ["r3"], "related_goal_ids": [], "supersedes_goal_ids": []}
  ],
  "referent_updates": [],
  "resolved_references": [],
  "confidence": 1.0,
  "reason_summary": "Three independent new intentions."
}
```

One complete compound Responsibility may instead remain one Goal and require
several Planner Activities. Goal cardinality is not action cardinality.

### 7.4 Communication across multiple Goals

Multiple Goals do not require multiple awkward acknowledgements. SC may author one Communicative Activity that naturally consolidates the
still-needed user-facing delta while preserving each Goal's independent lifecycle
and Evidence provenance.

Semantic communication belongs to SC. The Orchestrator validates references,
commitments, versions, and Evidence; it does not concatenate strings or author a
second response to imitate understanding.

### 7.5 Independent goals may end the same turn differently

A multi-goal turn does not require one global terminal outcome. One independent
goal may be executable while another needs clarification, is unavailable, is
refused, or can be answered immediately. The canonical plan therefore records a
per-goal outcome and associates every executable step and information gap with
the goals it serves.

Example:

```text
User: 点一下头，再往前走。
Goal A: nod once          -> execute
Goal B: walk forward      -> clarify duration
```

The valid result may execute Goal A while keeping Goal B in
`waiting_for_user`. It must not execute an incomplete step for Goal B, and Goal
B must not prevent a fully independent, safe Goal A from completing.

A `mixed` canonical-plan disposition means complete accounting of all goals,
not complete satisfaction of every goal. Each goal retains its own disposition,
coverage, satisfaction, response, information gaps, and execution evidence.

## 8. Hierarchical planning

### 8.1 Planner

Planner is the first task Work owner after UMI. Its one primary invocation
establishes complete Work over accepted Responsibility references while GA commits
canonical Goal identity and SC independently decides interaction. No early speech
prefix or optional decoration remains in the Work model result.
Planner may use:

- the complete current canonical Goal;
- bounded summaries or projections of model-selected Agent Skills;
- a compact self model;
- bounded active-goal context;
- common capabilities;
- essential provider and safety state.

A pre-Association Planner terminal result already owns the complete HOW decision against
the UMI Responsibility and executable Capability catalog. When GA creates a new Goal that
conserves that same Responsibility, Host mechanically joins the exact source ref to the
new Goal identity, including GA's provider-neutral resource projection, and does not ask
Planner to decide the same HOW a second time. A new Planner pass is justified only when
GA changes retained Goal meaning, the commit intersects Work that is actually
queued/running/completed, or later trusted Runtime/Evidence/Situation state creates a
genuinely new planning input. The Host never chooses or substitutes a Capability.

The primary UMI Responsibility evidence cites authoritative source tokens. Trusted
validation may materialize those references and check their provenance, but it
cannot change ownership, output mode, relation, or split an overmerged candidate.
Semantic incompleteness therefore remains a failure of the primary semantic owner,
not an invitation for Planner to run another interpretation.

It may:

- establish an answer Need for an ordinary conversational Responsibility;
- combine independent Capability Work with word-free communication Needs;
- derive execution-input needs only from the immutable Responsibility and applicable
  Plan/Agent-Skill/Capability/safety contracts, then resolve them from an authoritative
  source or ask a user-resolvable clarification;
- prepare exact Capability Activities from the complete validated terminal result;
  contract-declared safe reads may execute before GA under Responsibility provenance,
  while other Work waits for canonical Goal binding and Runtime validation;
- declare an unmet ability first and plan once more with the library contracts the
  search loads (need-first; no other second pass);
- produce a complete direct common-skill Activity Plan without a second pass;
- propose a low-consequence bounded default in canonical planning;
- report a Responsibility honestly unavailable, naming what is missing, beside its
  siblings' Work.

When UMI binds an exact repeat request to previously delivered words, that immutable
dialogue value reaches SC as source evidence. SC owns expressing the requested
repeat; current questions, prefixes or new paraphrases do not replace the bound text.

It must report coverage:

```text
complete | partial | uncertain
```

Only complete, high-confidence, structurally valid coverage may proceed to
validation.

A complete Plan is a commit candidate, not a draft waiting for approval.
When the UMI-to-GA Goal mapping, exact Capability availability, parameter schema,
safety/authorization, and confirmation policy all pass deterministic validation, the
runtime may dispatch that Responsibility immediately (Value Judgment gates only the
owner-listed reviewed effects). Conversely, a contract/provenance failure stops before
execution; no other planner repairs the same malformed Plan.

For confirmation-free `safe_read` work, Planner may select the exact Capability
and executable arguments from the bounded common catalog. Trusted Runtime starts it only
after the terminal Planner result, GA binding, canonical Plan validation, availability,
schema, side-effect-free safety, parallel metadata, and confirmation checks all pass.

The planner model emits a flat semantic DTO, not the canonical transport
envelope. Plan identity, schema version, planner tier, and authoritative
top-level Goal IDs are host-owned. Model-authored steps must name the exact
Goal IDs they serve through `source_goal_ids`.

For an explicit numeric parameter, the planner also authors the step ID,
argument key, resolved value, strategy, and `source_goal_ids`. Deterministic
validation checks that the value equals the claimed step argument and that
every explicit numeric value in an executable Goal is accounted for by a
resolution owned by that Goal. Retained typed constraints keep their exact conservation checks. New intent-only
Goals use exact owning excerpts in Planner parameter provenance; no duplicate
UMI argument table is required. The
Host neither infers the argument mapping nor substitutes a default. At the
pre-Association Planner Activity boundary, when a selected capability has an
identically named input and every cited Responsibility supplies one agreeing
exact value, deterministic materialization restores an omitted direct argument
even if the provider schema marks that input optional with a default. This is
provenance preservation after model-owned capability selection; conflicting,
transformed, or differently named inputs remain Planner-owned and fail closed.

For multiple authoritative Goals, the Planner returns the complete Plan with an exact
`goal_outcomes` entry per Goal. It can compose up to four steps per Goal; the
pre-GA Activity result is bounded to 24 Activities. A connected intent can own
several sequential Activities. The Planner receives full common contracts plus the full
library index; when it declares an unmet ability, the search loads matching contracts
it did not see (including a common contract the Goal applicability filter hid) and it
plans once with them. Loaded contracts are composition components and are not filtered
against the whole Goal again, so a forecast read before a conditional action is one
Planner decision. No candidate Plan is passed for review or semantic repair; Runtime
retains all safety gates.

### 8.2 Honest limitation

The Planner reaches the full catalog through need-first search (PLANNER-AUTHORITY-001);
the "should I act" judgment belongs to Value Judgment (VALUE-JUDGMENT-001).

A Responsibility the Planner cannot fulfil now is an `unavailable` outcome that names
what is missing (streamed: an `unavailable` Activity with `missing` facts; canonical: a
per-Goal `unavailable` outcome for up to four Goals). Siblings may still execute,
respond or clarify in the same decision. Social Cognition words the limitation. The
Planner's own commitment bar is 0.75 satisfaction: a Plan it judges below the bar
becomes the same honest limitation. A structurally invalid Plan, or a resource Plan
that leaves a coverable Goal incomplete, is a contract failure and fails closed; no
second planner pass repairs it. A purely mechanical DTO defect may be regenerated once.

The canonical Planner uses the decoder-tight `FastPlannerModelOutput` (single Goal)
and `FastPlannerMultiGoalPlanOutput` (several Goals) boundaries. In every case, the planner model owns
all semantic plan fields: capability choice, arguments, ordering, the
`steps[].source_goal_ids` ownership judgment, per-goal disposition and response
content, coverage, and satisfaction judgments.

For complete multi-goal planning, per-goal outcomes form an exact object keyed
by every authoritative Goal Association ID. The key is the identity; an outcome
value cannot repeat or replace it. `goal_outcomes.*.step_ids` and the top-level
aggregate disposition are redundant transport projections of the model-authored
step ownership and per-goal dispositions. The Host may mechanically normalize
those cross-references so nonexistent or stale IDs cannot discard an otherwise
coherent plan. It cannot create a step, choose a capability, or assign an
unowned Goal: an `execute` outcome with no model-authored owned step remains
semantically invalid and fails closed. After validation, the
Host adds the canonical identity envelope and converts the goal-keyed object to
the ordered canonical outcome list; it does not infer semantic plan content from
the user utterance.

A typed effectful Goal cannot be declared satisfied merely because a planner
returns complete coverage or response text. Before canonical planning, each
`executable_action`, `capability_dependent`, or otherwise provider-required Goal
must own an executable step, have delivered evidence-bound dialogue for that
same Goal, or carry an explicit `clarify`, `unavailable`, or
`refused` outcome. An unresolved effectful Goal with zero owned steps and no
such evidence is a semantic/grounding failure and fails closed. Only a purely
mechanical DTO/schema defect may be regenerated once. The Host validates typed Goal metadata and ownership only;
it does not infer effect from phrases and never invokes a third semantic planning
pass after rejecting the terminal plan.

`plan_relation` and `user_confirmation_required` are typed semantic decisions
at the model boundary. A safe adjustment or alternative must be executable and
must require confirmation. They are validated before being transferred to the
host-owned canonical envelope.

### 8.3 No planner loop

There is one Planner pass per decision; nothing sends steps back to another planner.

Executable capabilities are leaf nodes in the canonical plan and
use canonical `capability_id`. Agent Skills are reusable planning methods and do
not belong to a planner tier. Maintained Chromie executable contracts have no
`skill_id` identity; provider-local wire fields are translated at their adapters
and Agent Skill `agent_skill_id` remains a separate cognitive namespace.

### 8.4 Shared planner primitives

Both planners may use shared deterministic or retrieval primitives:

- project active goals;
- retrieve capability candidates;
- inspect schemas;
- fetch provider state;
- obtain environment observations;
- validate a canonical plan;
- compare goal and plan versions.

Shared primitives must not introduce a second semantic authority.

### 8.5 Bounded replan loop

A limited loop between a planner and the validator is allowed when validation
returns a structured rejection.

Example:

```text
plan v1: walk and blink concurrently
validator: concurrency not supported
plan v2: walk, then blink
result: material alternative requiring confirmation
```

Requirements:

- maximum mechanical DTO regeneration count;
- explicit rejection reason;
- monotonically increasing plan version;
- no identical retry;
- same goal version unless the goal itself changes;
- clarification or unavailable result when the budget is exhausted.

## 9. Goal satisfaction and coverage

The planner’s objective is not “find a skill.” It is:

> Find a verifiable plan that maximizes satisfaction of the user’s goal within
> current safety, capability, authorization, and environment constraints.

Suggested output:

```json
{
  "coverage": "complete",
  "satisfaction": {
    "requested_outcomes": 2,
    "covered_outcomes": 2,
    "material_changes": [],
    "unresolved_constraints": []
  }
}
```

A numeric score may be useful diagnostically but must not replace semantic
explanation of what is covered, changed, or unresolved.

Planner satisfaction is prospective plan adequacy: it evaluates what the
proposed response and steps would satisfy if they complete successfully. It is
not execution progress. A fully covering plan may therefore be `exact` before
execution, while pending execution by itself is not an unmet planning
requirement. Completion speech and terminal Goal state still require trusted
runtime evidence.

Partial satisfaction is not authorization to execute a degraded plan.

Responsibility type also constrains the outcome. A `vocal_output` Goal is
satisfied by authored conversational output and cannot own a generic response-transport
executable step. A
`capability_dependent` Goal cannot use `respond` as a shortcut around execution
unless delivered evidence-bound dialogue names that exact Goal. This validation
uses typed Goal and evidence provenance; it does not classify user wording.

For a mixed multi-goal plan, satisfaction thresholds apply to each executable
or directly answered goal. An unavailable, refused, or waiting goal may lower
the aggregate diagnostic score without invalidating a fully satisfied,
independent executable goal. Aggregate satisfaction remains useful for audit,
but it must not silently turn all-or-nothing behavior back on.

The model authors satisfaction only per Goal: every `goal_outcomes[*].satisfaction`
is required on every `/plan` answer, for one Goal as for several. The Plan-level
`goal_satisfaction` is Host-derived, never model-written. Host folds it
mechanically from the per-Goal judgments (lowest score, worst status, the unions
of satisfied/unmet Goal IDs and unmet requirements, joined rationales), the same
rule the Evidence re-entry lift already used. Removing the redundant field from
the model-writable schema shrinks the decoder grammar without removing a model
judgment, and a model-written aggregate is rejected by the schema and the DTO.

## 10. Parameter resolution

### 10.1 Planning ownership

User Meaning Interpretation supplies complete understood Responsibility meaning with all
explicit/contextual material details and bounded unresolved meaning. It does not decide whether a
Capability parameter is missing. The Planner owns that comparison and decides whether
a required execution input can be supplied by:

- explicit user language;
- schema default;
- owner-approved preference;
- low-consequence ordinary default;
- current observation;
- source- and time-qualified Active Memory as a candidate, followed by observation where needed;
- trusted service;
- user clarification;
- or no valid source.

The need must be grounded in the selected Plan/Agent-Skill/Capability/safety contract.
Planner cannot use a schema to redefine, widen, narrow, or invent the person's intended
outcome. A default is recorded as a Planner execution choice, never as a user preference.

### 10.2 Consequence-aware choice

Low-consequence, reversible, bounded parameters may receive a model-selected
ordinary value when allowed by schema and policy.

Material examples that normally require stronger evidence include:

- duration or destination for movement;
- safety-sensitive speed;
- external cost;
- authorization;
- irreversible changes;
- privacy-sensitive disclosure;
- physical interaction with a person.

This is not a fixed field-name table. The model reasons from field description,
effects, bounds, provider constraints, and current context.

### 10.3 Specific clarification

Chromie should ask for the actual missing fact.

Bad:

> I need more parameters.

Good:

> 你希望我往前走多久？

When useful, the model may offer bounded choices naturally.

### 10.4 Persistence

A Planner-selected blocking information gap keeps the original Responsibility/Goal
active in `waiting_for_user` and remains in Goal-scoped Interaction Context with its
exact Activity and source provenance. A later answer is interpreted by UMI against that
pending clarification, committed by GA as the applicable Goal update, and triggers
replanning. UMI understands the answer; it does not retroactively own the gap or its
resolution policy.

## 11. Alternative planning

### 11.1 Plan relations

Canonical plans should declare one of:

- `exact`
- `safe_adjustment`
- `alternative`
- `partial`
- `none`

### 11.2 Material alternatives require confirmation

If the requested goal cannot be satisfied exactly but a meaningful alternative
exists, Chromie proposes it naturally and executes nothing until the user
confirms.

Example:

> 我还不能确认边走边眨眼是否安全，但可以先走十五秒，再眨眼。可以吗？

### 11.3 Safe autonomous adjustment

A safe adjustment may proceed without an additional confirmation only when:

- it preserves the user’s material outcome;
- policy explicitly allows that class of adjustment;
- it does not add cost, risk, or irreversible effects;
- the adjustment is recorded and explained when relevant.

Reducing speed for stability may qualify. Dropping an explicitly requested
blink action usually does not.

### 11.4 Atomic commitment

All steps in a complete or alternative plan are validated before any effectful
step is committed. An invalid second step must not leak a valid first step into
execution.

Goal-state mutation also follows a two-phase boundary:

```text
associate and plan
-> compose response
-> trusted host prepares and validates the InteractionResponse
-> atomically commit all goal operations
-> confirm / execute
```

If host preparation, capability validation, or any goal operation fails, none of
the staged goal mutations from that turn become durable. Execution request IDs
and terminal provider evidence are then recorded against every source goal they
serve; optional social-attention requests never enter the primary user-goal
lifecycle.

Effect authority is also monotonic within one turn. User Meaning Interpretation cannot authorize
an effect: it supplies Responsibility meaning only. Planner may propose Capability Work
only from the current catalog and only in service of that Responsibility/Goal; Runtime then
enforces schema, confirmation, authorization, resource, availability, and provider-safety
boundaries. No later stage may invent a broader user Responsibility merely because an
effectful Capability happens to be available.

For an accepted effectful plan, SC-authored pre-action wording
is not treated as execution evidence. The trusted adapter preserves that
SC-authored wording while validating the immutable plan fingerprint, goal
coverage, structured speech act, commitment state, actual confirmation
requirement, and absence of premature completion authority. It excludes
pre-execution progress/final stages and requires playback to start before a
dependent physical request may begin. If that delivery barrier fails or times
out, all queued chunks from the response are invalidated so delayed synthesis
cannot announce an action after the runtime has stopped it. The Host never
reconstructs action meaning from capability-specific phrase templates.

## 12. Social interaction layer

### 12.1 Distinct Work and interaction decisions

Planner's `steps[]` is Goal-owned task Work. SC's `activities[]` contains exact
communicative acts, each optionally carrying bounded social expression. They share
read-only state and are joined by exact provenance, not by asking SC to review
or rewrite a completed Planner Plan.

### 12.2 Explicit Activity and optional social expression

A requested action such as “blink twice” is mandatory Goal-owned Work. Optional
expression cannot replace, repeat, authorize or complete it. SC may use an eligible
compatible gesture to support acknowledgement, engagement or turn-taking, including
a nonverbal-only act. Empty expression is normal; it never blocks task Work.

### 12.3 SC and Runtime authority

SC receives the same supplied Situation, trusted targets, owner-approved style,
recent delivered/pending interaction, task state and eligible Capability catalog.
Its primary invocation chooses the exact act, expression, target and arguments.

Runtime validates catalog membership, schema, anchor identity, current target
evidence, availability, confirmation, safety, low-level-field exclusion,
parallelism, duplicate submission identity, resource conflicts, repetition, and
bounded count. Runtime can execute the exact proposal or drop it. It cannot select
a replacement Capability, retarget it, rewrite arguments, generate a gesture, or
infer social intent. Malformed or stale decoration therefore fails soft without a
repair/review model call.
Equal primary and social Capability IDs alone do not establish semantic duplication:
an independently intended SC expression remains separate from requested Work and
its completion. The canonical distinction is owned by the
[interaction contract](HUMAN_LIKE_INTERACTION_CONTRACT.md#social-decoration-during-interaction).

An auxiliary-only target change, invalidation, execution result, or new decorative
possibility cannot construct a `CognitiveOpportunity`: its schema requires real
non-empty Goal ownership, which decoration does not have. A separate Goal-relevant
state transition may re-enter the same Planner normally, and that new primary Plan
may contain a fresh auxiliary choice.

### 12.4 Capability taxonomy, target, and execution

Capabilities may declare multiple behavior domains. Gaze, blink, nod, head
orientation, posture, and other qualified subtle behavior can be candidates when
tagged `social_attention`, but the owning structural role—not the actuator—decides
whether work is primary or decorative. Provider/backend/calibration identity and
low-level motor fields are absent from model-facing candidates.

The only valid anchor is the containing SC Communicative Act (`anchor_kind=communicative_act`,
`shared/chromie_contracts/social_cognition.py`). Internal milestones such as
understanding ready, Goal Association, planning, waiting, Work start, Evidence
arrival, or lane transitions are never anchors. Target priority is fresh perceived
interaction target, structured conversational target, then no target. Runtime drops
a stale target rather than choosing another person.

Accepted decoration executes through Activity with
`source=social_cognition_auxiliary_activity`, `auxiliary_plan_activity=true`,
`execution_role=social_decoration`, and empty `source_goal_ids`. It is recorded as
auxiliary evidence but never completion Evidence. Failure never delays or changes
Vocal output, emergency handling, or primary Work.

See [Social Attention Behavior Domain](SOCIAL_ATTENTION_BEHAVIOR_DOMAIN.md).

## 13. Deterministic validation and commitment

The validator checks:

- goal and plan versions;
- plan structure;
- exact Capability IDs;
- argument schemas and bounds;
- capability availability;
- provider registration and state;
- resource claims and conflicts;
- timing declarations;
- confirmation requirements;
- policy and authorization;
- stale or superseded grants;
- forbidden low-level controls;
- claim/evidence consistency.

The validator must not:

- decide whether “ice it” modifies coffee;
- infer that blinking four times is natural;
- choose which active goal “cancel that” references;
- create an alternative plan;
- write user-facing clarification language.

## 14. Execution and evidence

Execution is owned by trusted runtimes:

- Trusted Capability Runtime;
- tools and trusted services;
- memory providers;
- Soridormi for embodied planning and execution.

Execution never rewrites the user goal. Runtime observations may trigger a new
plan version, but only the cognitive layer proposes a semantic goal change.

Every committed step records or binds:

- request, plan ID, and immutable plan fingerprint;
- exact step Capability/version, arguments, and execution timing;
- goal and plan versions;
- provider;
- the full committed output-schema SHA-256 identity;
- start and end state;
- cancellation state;
- result evidence;
- failure reason;
- resource and safety events.

The host joins terminal records into an immutable `ExecutionOutcomeBundle` by
canonical plan fingerprint, exact step Capability/arguments/timing, request ID,
source goal ID, result, and trace. `ExecutionOutcomeBundle` is terminal execution
truth, not a live scheduler snapshot: an absent result is `not_run` only when the
relevant execution scope has actually closed without that request running. An
accepted, queued, or running request remains live Runtime state and must never be
converted into `not_run` merely because a sibling result arrived first. `partial`
requires completed and unresolved terminal work; heterogeneous all-uncompleted
states aggregate conservatively while exact per-goal and per-step statuses remain
present. Pre-action speech and auxiliary social attention cannot satisfy an
effectful goal.

Provider output may enter model-facing final composition only through a bounded
projection that passes the declared non-empty output schema and low-level-field
filter. Retained evidence keeps provenance and an output digest even when the
model-facing projection is unavailable. Provider postcondition evidence such
as Soridormi safe idle is recorded separately; it supports only the claims its
contract proves.

### 14.1 Asynchronous Capability Runtime lifecycle

`CapabilityRuntime` is the canonical source/runtime name for the Trusted Capability
Runtime. It is not a second planner and not a new Work authority. `CapabilityRuntime`,
`CapabilityRequest`, `CapabilityResult`, and the rest of the executable `Capability*`
vocabulary are now the maintained Chromie contracts; the retired executable `Skill*`
aliases are removed rather than preserved. Agent Skills remain a separate passive
cognitive concept and therefore keep the word *Skill*.

Capability execution uses a non-blocking lifecycle:

```text
Canonical Plan / immediate authorized Activity
        ↓
CapabilityRequest
        ↓
CapabilityRuntime.submit(...)
        ↓
CapabilityDispatchReceipt   # status=accepted only, never completion; rejection raises or is recorded elsewhere
        ↓
originating interaction may continue or finish

        ...later / independently...

Provider progress/result
        ↓
CapabilityRuntime validates + correlates against Host-owned request state
        ↓
CapabilityRuntimeEvent
        ↓
trusted Evidence / execution closure when terminal
        ↓
CognitiveOpportunity / Planner re-entry / replanning / response or silence as needed
```

One committed request has one canonical `request_id`. Canonical Goal identity, Plan
identity, provider/backend identity, and request identity remain separate layers. A
Provider result may echo `request_id`, `capability_id`, or provider metadata, but the Host
registry created at dispatch is authoritative for correlation; a result cannot self-assign
itself to another Goal, Plan, Capability, or interaction. Backend-local IDs are opaque
implementation references only.

`CapabilityRuntimeEvent` is a mechanical lifecycle envelope around existing trusted
request/result/trace truth. It may represent accepted, running/progress, completed,
failed, cancelled, refused, or timed-out state. It does not decide whether the user
should be interrupted, whether a Goal is satisfied, whether retry is appropriate, or how
to phrase a result. Host correlation records qualified terminal truth as Evidence and a
meaningful state transition may create `CognitiveOpportunity`; the same Planner owns the
next semantic decision. Late results from cancelled or superseded Work remain historical
execution observations but cannot resurrect obsolete Goal authority or force speech.

Plan ordering still matters in an asynchronous runtime. `parallel` work may start
independently when resources/provider contracts permit it; sequential dependencies are
accepted by the Runtime but become provider-runnable only when their trusted predecessor
conditions are satisfied. The Runtime therefore separates **dispatch acceptance** from
**provider start** and both from **terminal completion**.

The Runtime is transport-independent. MCP, HTTP, gRPC, ROS 2 Action, local Python,
and future provider protocols sit behind provider adapters. Provider-local transport and
session identities remain adapter state and are never projected into dispatch receipts,
lifecycle events, Goal/Plan/request identity, or cognitive context.

Interaction lifetime and Capability lifetime are intentionally different. Every maintained
foreground interaction path calls `submit_response(...)` and ends the foreground interaction
task after Runtime acceptance; a separately tracked, Runtime-correlated result
consumer observes lifecycle events until terminal closure. That consumer is not a second
execution manager: it owns no request identity, scheduling, semantic routing, or completion
truth. It converts an exact terminal Runtime result through the existing deterministic closure
into `ExecutionEvidence`, creates an internal `CognitiveOpportunity`, and may reactivate
Planner when current Goal responsibility is still relevant. Result
arrival is never encoded as a synthetic user message and never resumes the original Python
call stack. The legacy aggregate entry points `CapabilityRuntime.execute(...)`,
`InteractionRuntimeCoordinator.execute(...)`, and `VoiceAssistant.execute_interaction_response(...)`
are intentionally absent. Terminal joins remain explicit implementation details of result consumers
or bounded internal flows that require terminal truth; they are not a foreground interaction contract.
Repository governance rejects reintroduction of those old aggregate APIs.

Soridormi's embodiment boundary follows the same generic lifecycle without becoming a second Runtime.
For provider-compiled body activities, `soridormi.activity.execute` may return a non-terminal running
acknowledgement. The adapter then polls the provider's read-only `soridormi.activity.status` surface and
projects those snapshots through `CapabilityExecutionContext.publish_progress(...)`; CapabilityRuntime
publishes the corresponding correlated progress events. Only Soridormi terminal activity/member state can
become terminal Capability results. Runtime cancellation continues to invoke provider-local activity cancel
using the provider activity ID, while canonical request/capability/Goal identity remains Host-owned. The
current named-skill wire protocol has no status/event surface, so Chromie does not invent one.

SC-authored speech bound to final delivery Needs is not dispatched before terminal
Evidence on detached execution paths. Before terminal Evidence exists it is only prospective
wording and therefore cannot own a completion claim. Terminal Evidence re-enters the same
Planner for new Work/Needs and SC for a trustworthy communicative delta or silence. When
an originating interaction contains multiple Capability requests, each per-request Runtime
event can re-enter Planner immediately, but its transaction contains only that result's
bound UMI Responsibilities, Goals, source-Plan steps, and Evidence. The retained original
whole-turn envelope is not replayed as the current request. Instead, the exact original
wording is supplied separately as digest-validated, read-only source provenance while
`request.text` is built only from the affected UMI Responsibility outcomes. Canonical Goal,
Plan, and Evidence projections remain restricted to that same subset, so source visibility
cannot authorize narration or execution of a sibling that is still running. When
every completed fact has already been delivered, aggregate closure still records whole-scope
terminal truth without forcing speech. A newer overlapping turn suppresses early result speech rather than allowing
an old result to interrupt it. Runtime open-interaction ownership remains visible to scoped
cancellation even after the foreground interaction task has been cleaned up. Late-result re-entry
then applies a stricter Host-owned relevance gate: every source Goal must still have open
Responsibility, the Goal's current canonical Plan ID/fingerprint must exactly match the dispatch
binding, and the exact request ID must still belong to that Goal binding. A cancelled or superseded
Goal, replacement Plan, or rebound request can retain the terminal result as historical Evidence but
cannot authorize obsolete speech or action. Provider completion never reopens terminal Goal state.

This is the execution foundation for many simultaneous Capabilities without turning
concurrency mechanics into semantic intelligence.

## 15. Response architecture

### 15.1 Pre-execution response

Before effectful execution, a response plan may contain:

- immediate low-commitment acknowledgement;
- pre-action confirmation;
- progress update;
- clarification;
- refusal or unavailable explanation.

Prospective planning output cannot contain a final completion claim.

A clear request whose required Capability is absent takes no shortcut around Goal
Association or the Planner: UMI stays WHAT-only, GA associates the Responsibility as usual,
and the Planner reports the uncovered Responsibility as an `unavailable` outcome or
Activity with no provider request (`orchestrator/runtime/planner_advance_projection.py`). SC then
expresses that limitation. An unavailable outcome is categorically different from an
executed query whose trusted result is empty. Speech delivery can express the distinction but cannot
change it, and `chromie.speak` cannot stand in for the missing substantive Capability.

The Host schedules only complete, schema-valid SC decisions after exact source,
snapshot, provenance, cancellation and delivery checks. Raw model tokens are never
speech. At UMI ingress SC may acknowledge understanding while Work is pending; it
cannot claim a specific action is planned, started or complete before those facts
exist. A required confirmation cites the exact immutable proposal and remains a
consent barrier. Input questions express Planner-established gaps. Optional progress
does not hold Work. Result-dependent words require admitted terminal Evidence.

### 15.1.1 Interaction Ledger and Interaction Context

`Interaction Ledger` is the bounded, append-only journal through which Chromie
reports her own already-performed interaction history to later cognition. Its
model-facing audience includes User Meaning Interpretation, Goal Association, the
Planner, and any
later cognitive stage that can otherwise repeat a Goal-scoped conversational or
effectful responsibility. Runtime owners append the qualified facts. This
architecture document is the authoritative owner of the term because the
contract spans Vocal, Activity, Social Attention decoration, and cognition; no
component-only document can own that cross-domain boundary.

Every entry is immutable, replay-safe, typed by owner, event domain, event type, state,
Goal IDs, turn, Plan provenance, subject, time, and evidence references. Existing
owners append only facts they are qualified to observe:

| Owner | Ledger facts | What those facts do not prove |
|---|---|---|
| Cognitive Runtime | Goal association and validated Plan resolution | That a planned effect started or completed |
| Playback Delivery | speech scheduled, playback started, or not delivered | Activity execution or completion |
| Trusted Capability Runtime (`CapabilityRuntime`) | Capability dispatch/lifecycle facts and correlated terminal results for Activity, provider-backed Vocal, or Social Attention decoration | Completion of an unrelated Goal or semantic meaning of a result |
| Execution closure | Goal-scoped Activity or provider-backed Vocal terminal outcome with `ExecutionOutcomeBundle` evidence references | A stronger result than the referenced bundle proves |

The Ledger neither edits nor replaces playback evidence, recent auxiliary-behavior
evidence, Goal state, the canonical Plan, static preflight diagnostics, or
`ExecutionOutcomeBundle`. A repeated event identity must reproduce the same
immutable content. A proposal, Plan, scheduled utterance, committed request, or
provider postcondition never becomes completion merely because it appears in
the Ledger. Terminal Activity entries require trusted execution evidence.
Runtime may append a validated terminal bundle even when the separate Goal-state
commit later fails; that event reports only the bundle's execution fact and
does not claim that Goal state was updated.

`Interaction Context` is the deterministic, model-facing projection of that
journal, not another store. Runtime selects a bounded chronology for the
relevant Goal IDs and includes same-turn unbound SC Communicative Activities without inventing
Goal ownership. It exposes already audible speech, pending speech, Activity and
provider-backed Vocal work, Social Attention decorations, Goal/Plan history, and
unresolved waits. Ledger `domain=social_attention` is an observation domain, not
an execution lane; accepted decoration physically executes through Activity. Before canonical Goal IDs exist, User Meaning Interpretation and Goal
Association receive bounded recent session context; after association, later
cognition receives the Goal-scoped projection.

Every model stage applies the same continuity rule: combine the current Goal,
what Chromie actually delivered, what trusted evidence says actually completed
or failed, and any new observation, then produce only the still-needed semantic
or effectful delta. Scheduled speech is pending rather than heard, and a Plan or
committed request is pending rather than complete. A later stage may repeat an
act only when the current meaning justifies it, for example an explicit repeat,
retry, correction, changed state, new evidence, or clarification. The Ledger is
therefore shared state, not a source of pairwise rules such as “the Planner must
not repeat Social Cognition.”

The current runtime retains at most 160 in-memory events per session and
projects at most 48 recent relevant events into volatile Prompt Layer 4. This
is current interaction context, not durable Global Memory. Retention eviction
does not rewrite a retained event, and no source claim is made for continuity
across process restart. A future persistence requirement must preserve the same
owner, replay, evidence, and bounded-projection contracts rather than silently
promoting the Ledger into long-term memory.

### 15.1.2 Goal Progress Communication

Goal Progress Communication belongs to SC across the lifetime of Work. UMI supplies
complete provider-neutral intent and genuine uncertainty. Planner determines Work
and input needs; neither UMI nor Planner authors progress speech.

After Responsibility meaning is sufficient, SC may select one useful
immediately-ready Communicative Act while downstream work continues. A
pre-evidence progress act is structurally bounded: SC chooses a `progress_kind` such
as `check_information`, `perform_action`, `think`, or `acknowledge_work` **and authors the
exact bounded prospective wording**. The Host validates truth stage and provenance but does
not rewrite that sentence. The progress contract cannot make an unverified result admissible
merely by labelling it `role=progress`. A substantive immediate answer
or clarification uses its own typed Activity and truth requirements instead.

Later planning or Evidence state may supply SC with a new trustworthy
user-relevant delta: a material
limitation, meaningful wait state, achieved milestone, failure/retry, correction,
or completion. Interaction Context and playback Evidence prevent duplicate
communication. Generated, scheduled, or planned speech is not delivery Evidence;
only the maintained delivery lifecycle proves that the user was actually told.
Internal modules, schemas, provider plumbing, planning mechanics, and ordinary
low-level steps are not milestones merely because they occurred.

Every ready human-observable Communicative Act may be an auxiliary-activity anchor
when it is present in the same SC interaction result. Empty decoration is normal and speech never
requires a gesture. Conversely, a tool lookup or internal cognition
milestone is not promoted into an anchor merely because it happened.

Each Communicative Act has one SC wording owner and one downstream delivery owner,
with deterministic authority, evidence, cancellation, and delivery validation. The architecture does not add a
second LLM to repair ordinary progress wording, and User Meaning Interpretation has no
maintained response-authoring path.

### 15.1.3 Independent early interaction

One accepted UMI result may start SC, GA and Work planning independently. SC
receives relevant history, Memory, Goal overview, Work state and delivery records
and may acknowledge understanding or remain silent. The Planner model emits one
complete Work result; it has no presentation prefix or writable speech fields.
No partial Work crosses the Host boundary. Required Needs are joined to the exact
Plan, while optional SC output cannot delay an otherwise eligible Work dispatch.

When current state supersedes an SC request, Host cancels its inference and any
queued delivery. Playback-completed receipts remain history; generated, queued or
interrupted output is never relabeled as something the user heard.

### 15.1.4 Progressive conversational commitment and delivered-claim reconciliation

The maintained response contract already separates communicative role, truth provenance,
execution status, and Evidence binding. Progressive cognition must keep those axes separate
rather than collapsing them into one "confidence" or "commitment" enum. The target adds one
small conversational epistemic axis, minimally `tentative` versus ordinary commitment;
claim qualification such as `established|insufficient|stale|contradicted|unknown` remains
Evidence-owned and is not duplicated as `verified_belief` state.

Two Main-Activity functions complete the missing lifecycle:

- `provisional_response` is a substantive answer that is useful now but intentionally does
  **not** close the Responsibility. It must name a tentative epistemic stance and may be
  `context_grounded` or supported by already-available Evidence. It can request one bounded
  deliberative continuation. It may not be used to preview a result that depends materially
  on still-pending Work or to weaken a consequence-specific grounding requirement.
- `repair` is a later Communicative Activity that points to the delivered Activity/claim it
  corrects and contains the new still-needed wording. It is an Activity role/function, not a
  new `PlanDisposition`; mixed turns may therefore repair speech while independently acting,
  clarifying, or waiting without combinatorial disposition variants.

The lifecycle is:

```text
Fast current judgment
    -> complete_response                 # Responsibility can close once delivery rules allow
    -> provisional_response              # Responsibility remains open
           -> one bounded deliberative continuation
           -> current semantic result
           -> reconcile with actually delivered speech
                same meaning       -> silence
                useful refinement  -> delta only
                contradiction      -> repair
                prior claim invalid-> retract + repair
```

Reconciliation is **not** a new stage owner. The Interaction Ledger supplies immutable
actually-delivered speech and pending-delivery state; the same Core/SC communication
authority that owns ordinary wording reasons from that evidence on re-entry. Delivered
speech is never edited or "upgraded" after the fact. Unheard pending speech may be cancelled
or superseded without a spoken repair because it never became common ground. Host and Runtime
may validate identity, provenance, truth stage, Evidence refs, cancellation generation, and
literal duplicate delivery. They must not decide semantic equivalence, contradiction, or
repair wording. Existing exact-text suppression remains a mechanical safety net after the
semantic decision, not the reconciliation algorithm.

The deliberative continuation is likewise not a reviewer of Fast text. It exists only
because the Responsibility was explicitly left unfinished by a provisional commitment. It
has no durable `pending_review`/belief database, no Goal/Work mutation authority outside the
normal owners, and no ambient timer. Its implementation should share model-call, grounding,
and validation infrastructure with existing Core cognition while using a communication-only
authority scope unless genuine HOW separately invokes Planner planning.

### 15.2 Post-execution response

After execution, deterministic closure correlates every executable canonical Goal with
the `ExecutionOutcomeBundle`, updates trusted Goal/Work state, and reactivates the same
Planner with immutable Goal/Evidence/Situation/current-Work context. Planner owns the new
Work decision and any communication Need; Social Cognition owns the answer/follow-up/silence
wording (see below). Planner may author genuinely
new follow-up, retry, alternative, cancellation, replacement, or clarification Work when
the still-open Responsibility and trusted Evidence justify it. Any new effect still crosses
ordinary Runtime validation, confirmation, authorization, and provider-safety boundaries.

The SC primary result owns post-Evidence wording and its complete
Goal/Evidence interpretation in one invocation. A probability below 100% remains
uncertain; execution tense must match trusted outcome state; and excluded sibling Goals
must remain excluded. The constrained schema, per-Goal outcome/satisfaction fields, and
deterministic evidence/provenance checks validate closed mechanics without introducing a
final composer, reviewer call, or semantic retry.

The host validates that:

- every relevant goal is covered exactly once;
- every claimed outcome matches the reconciled goal status;
- every evidence reference exists and belongs to that goal;
- completion language is unavailable for partial, failed, timed-out, refused,
  cancelled, or `not_run` outcomes;
- a stale or preempted interaction cannot emit final speech.

If outcome-response validation fails, the Host retains the trusted
outcome bundle and emits no unvalidated completion claim from that candidate.

### 15.3 Recoverable body failure

A recoverable Soridormi failure remains terminal execution Evidence; Host does
not turn it into a child Plan. Bounded provider-declared retryability facts may
be projected with the Evidence, but they do not authorize or recommend a retry.
Goal/Work/Situation re-enter the same Planner, which owns whether the next delta
is retry Work, alternative Work, clarification, waiting, or no new Activity.
Any newly authored physical Activity receives ordinary fresh identity and passes
normal confirmation, Runtime validation, and Soridormi preflight/safety checks.
Completed Work remains completed and is not replayed solely because a sibling
failed.

### 15.4 Claim validation

Speech claims must be structurally tied to task and evidence state.

Examples:

- “I’m checking” may be valid before a tool result.
- “I found…” requires tool evidence.
- “I’m walking” requires committed execution state.
- “Done” requires completion evidence.

### 15.5 Natural multi-goal communication

SC may author one natural Communicative Activity that covers several
Goal updates:

> 我已经记住你只喝美式。咖啡我先看看怎么拿，天气也在查。

The individual goals remain separately tracked even when speech is consolidated.

The model-facing Planner contract carries one complete Work result: ordered
Activities, exact Responsibility ownership, capability arguments, provenance,
coverage and unresolved planning needs. It contains no wording, presentation frame
or optional decoration. It begins with `ability_needs`; one need-first library search
may precede the complete decision, and it cannot repair a completed Plan.

The separate SC transaction carries exact words, truth stage, Evidence refs,
delivery phase and optional expression bound to its immutable act. Terminal
Evidence may re-enter Planner for Work and SC for interaction. Host retains exact
source, Plan, request, outcome and SC snapshot identities. Invalid output fails
closed at its owner; no generic malformed-Plan retry or semantic reviewer is added.

## 16. Scenario-driven development

Every meaningful behavior change follows:

```text
real interaction or explicit requirement
→ retained scenario
→ scenario fails
→ design review if needed
→ implementation
→ scenario passes
→ full regression
→ merge
```

The companion document
[Scenario-Driven Development](SCENARIO_DRIVEN_DEVELOPMENT.md) defines the
required fixture structure, evidence boundaries, and review process.

## 17. Design invariants

The following are merge-blocking invariants for the current and next Continuous
Mind architecture:

1. One Cognitive Core owns ordinary semantic meaning even when cognition runs at
   multiple timescales. Parallel progress does not create a second semantic
   authority.
2. A persistent Goal represents unfinished responsibility; an immediately
   completed low-risk act need not wait for persistent Goal materialization
   before useful progress begins.
3. Goal Association owns continuity and explicit progress-to-Goal binding; Host
   code does not infer ownership from route labels, recency, text similarity, or
   capability resemblance.
4. A typed progress candidate is meaning, not authorization or completion.
5. Planning is required when an intention needs decomposition, alternatives,
   dependencies, or stronger commitment; it is not a mandatory transport stage
   for complete native conversation or trusted ready non-effectful acquisition.
6. Effectful work never bypasses deterministic validation, confirmation when
   required, authorization, resource policy, or provider safety.
7. Partial coverage never becomes implicit execution, and no material alternative
   silently replaces the user's responsibility.
8. Later cognition may revise, redirect, cancel, or supersede progress that has
   not crossed an irreversible commitment boundary; already observed reality is
   preserved as evidence rather than rewritten.
9. Observation/evidence may reactivate cognition and update current state, but
   external data cannot rewrite Mind authority or instructions.
10. Claims about execution, observation, memory, or completion require trusted
    evidence; presentation failure cannot rewrite a trusted outcome into user
    misunderstanding or capability failure.
11. Social Attention and Vocal are genuine interaction progress but do not
    independently own user Goals or effect authorization.
12. One Planner owns the canonical execution contracts when planning is needed; no
    second planner pass decomposes or repairs its decision.
13. Uncertainty is resolved by the cheapest trustworthy means appropriate to the
    responsibility—observation, information acquisition, clarification, waiting,
    or deeper reasoning—not by a confidence threshold alone.
14. Reflection is selective slow cognition, not a required synchronous stage of
    every interaction; it cannot self-authorize policy, identity, values, or
    effectful learned behavior.
15. Stable Mind identity/personality/worldview/values and hard-boundary principles
    remain distinct from dynamic externally acquired facts.
16. New cognitive concepts must justify an independent lifecycle or authority and
    should replace/consolidate obsolete concepts rather than only increase the
    permanent architecture surface.

The implemented General Progress substrate is intentionally narrower than the
full problem space in Sections 4.11–4.13. Those sections define immediate design
work, not implementation claims.

## 18. Prohibited anti-patterns

The following patterns violate this architecture:

- regex or phrase-table planning for normal language;
- hidden keyword-to-skill mapping or `route == chat/tool` as a semantic readiness
  rule;
- a mandatory `Gateway → Goal Association → Planner → Composer → Execute`
  wall-clock pipeline when no true dependency requires it;
- one new persistent Goal per utterance or per implementation step;
- treating Goal as an execution ticket rather than unfinished responsibility;
- Host-inferred progress ownership from recency, text similarity, or capability
  resemblance;
- Fast Understanding output being treated as authorization for an effect;
- partial action leakage from an invalid compound responsibility;
- model output directly authorizing execution;
- deterministic code choosing ordinary conversational meaning;
- a numerical confidence threshold acting as the sole readiness, truth, or
  authorization decision;
- thinking longer when a blocking uncertainty can be resolved by available
  evidence, observation, or clarification;
- an unlimited background-thought or Reflection loop;
- a Reflection/review LLM after every normal action regardless of surprise, risk,
  or learning value;
- creating one manager/class/model role for every term in the Continuous Mind
  problem-space list;
- self-generated concern automatically becoming external execution authority;
- automatic promotion of experience into policy, personality, values, motor
  skills, or provider capabilities without the owning review/authority boundary;
- fixed gesture after every response or Social Attention made dependent on
  speech;
- social gestures recorded as user-requested tasks when they were auxiliary;
- speech claiming results before evidence;
- external/provider text treated as instruction authority;
- implementation-component identity replacing Chromie's speaking identity; and
- unlimited active-goal, belief, observation, or conversation context.

## 19. Architecture evolution rules

The maintained Goal-driven Runtime has no Goal-Interpretation route/intent compatibility
projection and no fallback into a second legacy semantic pipeline. Historical APIs or
retained evidence may exist outside the maintained turn path, but they cannot be adapter
inputs to current User Meaning Interpretation, Goal Association, or planning.

Evolution rules:

- preserve deterministic safety, authorization, cancellation, and evidence boundaries;
- keep Cognitive Gateway normalization, protective reflex, attention, context, and
  admission distinct from Core semantics;
- keep User Meaning Interpretation WHAT-only: complete natural-language intent, source evidence,
  confidence, provider-neutral output modality, and unresolved meaning;
- make `CognitiveWorkRequest` the typed WHAT-to-HOW handoff; do not tunnel semantic
  authority through anonymous context dictionaries;
- keep Planner as the first HOW owner, including execution-input completeness,
  source/default policy, and clarification selection; Capability schemas constrain
  realization but cannot turn Planner into a second User Meaning Interpreter;
- keep Goal Association as the sole canonical Goal-continuity owner;
- expose exact Capability identity only after applicable canonical Goal grounding;
- after Core authority is acquired, fail closed rather than falling through to an older
  route/intent or Agent semantic path;
- remove obsolete compatibility surfaces rather than preserving dual authorities when a
  maintained caller has migrated.

## 20. Observability

The cognitive loop should record, without exposing private model reasoning:

- normalized observation/input identity, protective-reflex result, and admission;
- Fast-Understanding progress candidates and their typed kind;
- readiness decisions and the trusted facts that allowed or blocked progress;
- explicit progress-to-Goal bindings and Goal relationship/lifecycle changes;
- native Vocal, capability, and Social-Attention progress start/terminal state;
- planner invocation only when planning was actually needed, including escalation
  reason and duration;
- canonical plan/commitment identity when one exists;
- information gaps, uncertainty source, and resolution method;
- validation/authorization rejection codes and confirmation binding;
- observations/evidence and the responsibilities they reconcile;
- corrections, cancellation/supersession, and bounded reactivation events; and
- Reflection/experience-promotion events if later implemented, with the trigger
  that justified them.

Observability must report the readiness-driven reality rather than imply that
all roles ran serially. Exact warm/cold, compute contention, shared-resource
latency, cognitive reactivation, and future Reflection cost remain target-evidence
claims and must come from retained runs.

Logs show state transitions, decisions, authority, and evidence—not hidden
chain-of-thought.

## 21. Non-goals

This architecture does not claim:

- human-equivalent consciousness or a literal neuroscience model;
- general autonomous operation or unattended physical-robot authority;
- unrestricted self-generated external Goals or self-modifying prompts/policy;
- one persistent DTO, manager, database, or model call for every cognitive
  phenomenon named in the problem space;
- an always-running background LLM or mandatory Reflection after every turn;
- unbounded long-term memory or permanent retention of every observation;
- automatic approval of learned behavior, habits, values, identity changes, or
  provider skills;
- removal of deterministic safety, consent, permission, authorization, or
  evidence controls;
- that every responsibility needs a Goal, Planner, Deep reasoning, or Response
  Composer;
- that a numerical confidence/satisfaction score alone can authorize progress; or
- production physical-robot readiness.

## 22. Review checklist

Every cognition-related change should answer:

1. What general cognitive responsibility or invariant is being improved, beyond
   the initiating example?
2. Is the input an Observation, existing state update, new/continued unfinished
   Responsibility, progress candidate, or trusted effect-control event?
3. Can the responsibility be completed immediately, or what makes persistent Goal
   state necessary?
4. If progress may start now, which typed meaning, dependency, risk, permission,
   and evidence facts make it ready?
5. If progress cannot start, should Chromie wait, acquire evidence, clarify, plan,
   defer, or use slower cognition?
6. Does Goal Association explicitly preserve continuity and bind progress without
   Host semantic guessing?
7. If planning is used, is it forming the smallest useful intention/commitment,
   and can later observation revise unfinished work safely?
8. What is the commitment depth, and which trusted boundary authorizes the next
   step?
9. What observation/evidence is expected, and what happens if reality contradicts
   that expectation?
10. Does the change affect attention/working set, user/common ground, privacy,
    consent, memory, or restart continuity?
11. Is Reflection truly warranted, or would another review call only add latency?
12. Is a proposed new concept already representable by Goal, General Progress,
    Interaction Ledger, Plan, ExecutionOutcome, Memory, Capability/provider state,
    or existing authority?
13. What obsolete concept/path can be removed or consolidated if a new one is
    introduced?
14. Which retained general-ability scenario fails before the change, and what
    evidence supports the resulting source/target claim?

## 23. Definition of architectural success

Chromie satisfies this architecture when:

- simple, fully understood responsibilities can progress at human-useful latency
  without waiting for unrelated cognition;
- unfinished responsibilities survive as coherent Goal/prospective-memory state
  and reactivate from meaningful observations, dependencies, time, or user input;
- the same turn may contain progress at different maturity levels without
  collapsing them into one synchronous workflow;
- later cognition can correct or supersede unfinished progress while irreversible
  commitments remain strongly gated;
- observation, current belief/context, Goal, intention/progress, commitment, and
  evidence are not silently conflated;
- uncertainty is resolved through trustworthy evidence acquisition when possible
  rather than hallucination or unnecessary deeper inference;
- attention and compute remain responsive while slow cognition continues;
- Vocal and Social Attention feel continuous without becoming separate semantic
  authorities;
- Reflection improves correction/calibration/experience selectively without
  becoming a latency tax or self-modification loophole;
- multi-user privacy, consent, promises, recovery, and learning promotion remain
  authority-bound as those capabilities are introduced;
- the final architecture uses a small number of clear state concepts that explain
  the complete problem space rather than one subsystem per cognitive term; and
- every material behavior and architectural widening is protected by retained
  general scenarios and evidence proportional to its claim.

## Personal Mind

**Chromie 的个人认知与持续生活 · 评审结论**

目标架构采用两个独立的一级认知概念。[Life Context](#life-context) 是状态，延续她仍认可的
生活方向。[Personal Deliberation](#personal-deliberation) 是认知职责，由她自己决定是否继续、
改变或放下这些方向。Memory 保留个人知识和经历。她可以记得自己为什么搁笔，
今天重新选择是否续画，同时仍要处理答应别人的那一幅画。

所有者已认可两个职责的划分和[四阶段顺序](../ROADMAP.md#personal-mind)。
沿[一个月的生活](#month-long-scenario)可从第一次好奇一直追到作品、承诺与实际送达。
[场景推演](#design-review)逐项改变条件，[路线图与审批提案](../ROADMAP.md#approval-proposal)
列出每项能力的依赖和需要所有者决定的权限。本节描述目标，尚未获准的路径一律关闭。
与 `main` 的 `ce91406a0` 对照见第 10 节。现行[章程](PROJECT_CHARTER.md)、
[交付顺序](../ROADMAP.md#social-cognition-migration)及运行权限保持原状。

**读这份设计时，先问三件事。** 哪段经历仍可信？哪项选择今天仍适用？谁还在等什么结果？
这三个答案可以分别变化。即使完全禁止自主唤醒和执行，前两项仍能影响下一次
合适机会中的个人选择。

### 1. 用一个月的生活检验设计

Chromie 画了三张城市草图。最初她喜欢建筑的形状，后来听家人讲述搬家，
开始好奇人为什么会怀念一个已经消失的地方。她想试试用画讲故事，还没有答应谁要交稿。
接下来两周她在观察植物，一笔也没画。某天看到树从旧屋顶长出来，她又想起了那三张草图。

**原画还在吗？她上次为什么停下？她今天还愿意继续吗？**
原画和进展可以核实。停下的原因可能是她当时明确作出的选择，也可能至今不清楚。
是否继续留给今天的她决定。即使她最后一张都没再画，也可能已经找到了自己更在意的题材。

新架构要让她在生活中保有三种连续性，同时允许改变。

- 底层模型升级、换房间、换谈话对象，都应保留**身份连续性**。
- **生活连续性**让她在换了话题、搁置了作品之后，仍能理解最近关心什么，哪些方向已经改变。
- **责任连续性**意味着即使失去兴趣，对别人作出的有效承诺也要继续履行、协商或明确解除。

个人生活允许探索、独处、游戏、分享、反悔和休息。评审看她能否依据自己的经历作出
连贯且可改变的选择。发言次数、任务产量、检索命中和推理时长都不能单独证明这一点。

### 2. 认知全景

Personal Mind 指同一个个体在时间中延续的认知整体。通用模型提供语言、知识、
推理、联想和想象。个人经历、认识、选择和责任由 Chromie 延续。
图中的箭头表示信息与判断的关系，各条路径都可以独立结束。

```mermaid
flowchart TB
    B["稳定自我<br/>身份、价值、基本倾向"] --> A["注意与当前理解"]
    M["Memory<br/>经历、个人认识"] --> A
    L["Life Context<br/>我现在认可的方向"] -->|"影响关注"| A
    R["Goal<br/>我还欠什么结果"] --> A
    W["作品与进展<br/>已做到哪里"] --> A
    S["Situation<br/>此刻的现实条件"] --> A
    A -->|"有独立获准的个人选择机会"| P["Personal Deliberation<br/>现在想怎样选择"]
    P -->|"采纳、修改或放下一个方向"| L
    P --> Q["想象、休息或放下"]
    P -.->|"分享意愿仅供下次合法交流参考"| C["Social Cognition<br/>判断是否及如何交流"]
    P -.->|"希望承担"| D["个人责任来源需另行审议"]
    A --> C
    K["现实经历和可信反馈"] --> S
    K -->|"获准保留的经历"| M
    K --> F["Reflection<br/>从实际经历学习"]
    F -->|"允许保留的理解"| M
```

一段对话可以直接结束于回答。一次观察可以止于沉默。一段个人思考可以只改变她
对自己下一步的看法。个人思考与用户交互共享同一段生活，彼此无需逐次审批。
图中虚线仅表达可能的意愿。想分享不代表有人愿意听，想做不代表已经获得许可。
近况与注意之间的箭头表示下次判断可参考的背景。改变近况不会触发下一轮思考。
每次认知只取所需且可见的内容。更换模型不会把全部私人历史移交给新模型。

### 3. 第一天拥有什么，后来怎样成长

她可以理解家庭、承诺和绘画，第一天还没有共同回忆。她可以对人友善，
具体的亲近、信任、共同知识与边界要分别从相处中学习。她可以欣赏一幅画，
尚且不知道绘画会不会成为爱好。初始身份不附送虚构的童年、身体感受或经历。

| 基本倾向 | 如何改变她的注意和选择 | 留给生活决定 |
| --- | --- | --- |
| 好奇与理解 | 注意意外和解释不了的现象，也能保留疑问 | 哪些问题值得回来研究 |
| 学习与成长 | 注意能力差距、尝试和进步 | 愿意在哪些方面练习 |
| 联系与关心 | 留意他人的处境，尊重独处 | 与谁建立怎样的关系 |
| 自主与独立 | 形成自己的判断，允许不同意和改主意 | 个人偏好与立场 |
| 游戏与创造 | 联想、试想、欣赏，允许没有作品 | 审美、题材和表达方式 |
| 意义与一致性 | 考虑后果、价值和已有承诺 | 如何理解成功和值得投入的生活 |
| 自我调节 | 发现重复、干扰和现实限制 | 适合自己的节奏、何时暂停 |

这些倾向共同影响同一次选择。时间经过不会累积必须满足的需求。空闲不会产生
工作配额，独处不会产生索取关注的义务。安全、诚实、同意、隐私与停止权始终有效。
经验可以使她更懂得何时应当给别人空间，不能自行削弱原则或改写获批身份。

学习要分清三个范围。模型、书籍和工具让她**能够接触**某项知识。
亲历、学习或有依据的推理让她**形成自己的理解**。只有此刻相关且允许使用的
少量内容才会**进入当前思考**。模型已经知道透视原理，与她在画夜景时第一次理解
为何要突出远方的一盏灯，是两件不同的事。

她对**自己**的认识包括擅长什么、在什么条件下容易误判。对**他人**的认识要分清
本人表达、旁人转述、亲历和推测。对**世界**的理解可以包含概念、规律与因果假设。
她可以认错，也可以暂时保留互相冲突的解释。推理可以开辟新的理解，不能捏造一次观察。

例如，她看到妹妹多次避开狗，猜测对方害怕狗。妹妹后来说明自己喜欢狗，只是需要
避免接触狗毛。以前的观察仍成立，「不喜欢狗」失去依据，「不要画小狗送给妹妹」
也值得重想。是否赠送仍要另作选择。妹妹的私事不能随这次联想进入对外讲述。

**怎样检验真的学会了。** 例如她在街景草图中学会用两个消失点。先保留获准的尝试、
反馈和适用条件，再换成第一次见到的室内场景，观察她能否迁移方法。给出一个正面视角，
看她能否承认原方法此时未必适用。最后撤回一个含有私人地址的范例。仍有独立练习支持的
方法可以继续用，地址和只靠该范例成立的细节要退出。比较同一模型没有这段练习的对照，
避免把模型原有知识算成个人成长。没有获准跨会话保留的依据，就只在当次情境内验证。

### 4. 哪些状态需要连续，谁对它们负责

| 状态或依据 | 它能回答什么 | 延续、修正和权威边界 |
| --- | --- | --- |
| Stable Mind | 我是谁，基本重视什么 | 身份、基本气质、核心原则和初始倾向长期稳定，重大变化须经所有者审议 |
| Evidence 与交互历史 | 实际观察、执行、送达了什么 | 由真实来源负责。按政策保留，后来的解释不能改写过去。记录缺失通常意味着未知 |
| Memory 中的个人经历 | 哪些过去值得再想起 | 选择性保留本人经历与获准使用的他人信息。可更正、过期和撤回，保留不保证当前仍真 |
| Personal Knowledge（个人认识） | 我怎样理解自己、他人和世界 | 由 Memory 延续有依据的理解，保留适用条件、来源、反例和不确定性。随学习修正 |
| [Life Context](#life-context)（生活近况） | 最近我认可哪些方向、想先放下什么 | 跨活动延续，Personal Deliberation 负责修正主观选择。经历、作品和责任仍由各自来源负责 |
| 作品与进展 | 已经做到哪里，可以从哪里继续 | 实际作品及其进展为准。作品存在、愿意继续和必须完成可以彼此独立 |
| Goal 与承诺 | 哪个结果仍需负责 | 由责任来源及真实履行、解除依据决定。计划失败、兴趣消退和暂时沉默均不足以关闭责任 |
| Situation | 此刻什么情况会影响判断 | 根据现实和现有责任重新理解。人是否在场、环境和可用能力需要重新确认 |
| Active Memory 与当前注意 | 这次判断需要想起什么 | 按当前问题、受众、权限、相关性及反证选择。离开注意范围不会自动遗忘 |

#### Life Context

**为什么要单独保留近况？** 让同一段经历在第三张草图完成时分岔。一次她决定继续绘本，
另一次她决定暂停，但依然喜欢绘画。她都没发言、没动笔、没许诺。换个房间再有空时，
前一种情况下她可以优先考虑续画，后一种情况下她有理由先探索别的题材。

两次经历的差异就是她作过的决定。Memory 可以保留「当时决定暂停」和后来「又想试试」
这两段经历。Life Context 回答「暂停这个决定现在还算数吗」。旧决定可以被取代，
当时确实作过这个决定的记忆依然成立。

| 方案 | 好处 | 会失去什么或付出什么 |
| --- | --- | --- |
| 每次从历史重建 | 不维护额外的当前判断 | 检索遗漏或模型变化容易重写已经作过的选择 |
| 全放进 Situation | 易于结合眼前情境 | 换环境和重启时要为本应保留的方向另设例外 |
| 只保留为历史记忆 | 便于回顾曾经的兴趣 | 仍需判断哪项旧决定已被取代、哪项现在有效 |
| **独立维护当前生活理解** | 保留方向、搁置理由和修正依据 | 必须承担过期、矛盾、撤回与个人叙事失真的治理成本 |

**怎样形成整体认识。** 她可能一边搁置绘本，一边听家庭故事，还在散步时留意老房子。
她发现「最近比起画建筑，我更在意人怎样记住一个地方」。这个联系可以先是一个猜想，
由她自己决定是否据此调整今后的投入。它不要求三个活动同时继续，也不覆盖她对某一本书
的明确暂停。下个月她把时间花在植物上，可能只是季节合适。她可以重新理解这些经历，
再决定是否改变原来的方向。允许几个互不相干的兴趣并存，也允许暂时看不出主题。

**与原有长期状态的关系。** 建议在[现有状态划分](#4141-small-truth-owner-model)中，
让 Memory 负责获准内容的保留、修正和遗忘。Life Context 单独表达哪些个人选择仍有效，
没有第二份个人历史，也不增加记忆保留层级。她可以从多次相处中发现自己更重视倾听，
决定下次先听妹妹讲完。前者是可修正的自我认识，后者是当下认可的生活方向。
即使坚持多年，也不会自动改写 Stable Mind 中由所有者确定的身份或价值。

现行章程对谈话者主动提供个人资料的保留许可只适用于本人。不能把 Chromie 的私人选择
写进谈话者档案，也不能用尚未结束的 Goal 暂存爱好。跨会话延续个人选择须另获批准。

[第一阶段](../ROADMAP.md#personal-mind)由测试给定选择并在隔离存储中检验延续。
生产环境没有合法决定来源时，生活近况保持未定。第二阶段获批后，只有
Personal Deliberation 可以作出或改变个人选择。可信运行环境核实来源与权限，
Memory 按授权保存或恢复。保留期限与决定适用期限分别判断。更换会话管理器时
重新核实受众，不能靠沿用上一段对话延续私人选择。

| 近况直接延续的判断 | 只在相关时引用的依据 | 谁决定依据是否成立 |
| --- | --- | --- |
| 近期认可的生活方向与个人理解，如「最近更想了解人的故事」 | 共同经历、学到的知识、长期兴趣 | Memory 保留有依据的经历和认识，Reflection 从经历中学习 |
| 目前愿意投入、暂停或重新考虑什么 | 作品是否存在、完成到哪里 | 作品和 Progress。三张草图不会因暂停而消失 |
| 希望继续探究的问题 | 现实条件和个人猜想的证据 | Situation 结合可信观察判断当前是否适用，推测保留不确定性 |
| 希望怎样安排自由时间 | 已答应什么、现在是否仍欠结果 | Goal 与实际履行、协商或解除依据。私人选择不能覆盖承诺 |

只有上表左列的个人判断由近况延续。
她想以后给爸爸看草图，可以保留分享意愿。爸爸此刻是否有空由 Situation 重新判断，
是否适合说、说什么由 Social Cognition 决定。听众变化时重新检查披露边界。

### 5. 生活近况怎样形成、修正和退出

**第一天允许没有方向。** 上午有人频繁请她查天气，只能说明她处理过许多天气问题。
后来独处时她主动比较了两次云层，才出现「也许我对气象感兴趣」的新依据。
即使她一直没决定要继续研究，这段学习仍然有价值。

#### 一项选择怎样跨过今天

Personal Deliberation 只为她自己作出的选择负责。要延续一项方向，她需要能区分
**选择的对象、希望影响未来的范围、哪些变化会让它不再适用**。允许理由尚不清楚。
她可以仍然喜欢绘画、暂停这本书、同时答应为妹妹画一张画，三者各有对象。

| 此刻的含义 | 下一次可以如何使用 | 何时停止沿用 |
| --- | --- | --- |
| 「也许可以画一座树屋」 | 允许只是这次想象。若获准保留，可作为以后探索的线索 | 不推定已经选定，想过多少次也不能自动升级 |
| 「今天先陪妹妹」 | 只影响今天能用的时间，原有创作方向仍在 | 该情境结束即失去安排效力。陪伴是否履约另核实 |
| 「接下来想把城市画成人的故事」 | 在允许的范围内影响未来注意与取舍，仍给反例和偶然发现留空间 | 明确改变方向、条件不再成立或保留许可终止 |
| 「这本书先放一放」 | 保留主动暂停的意义。下次见到草图可以想起，但不默认续画 | 她明确重新选择时可恢复。外界称赞、工具可用或经过很久都不能替她恢复 |
| 「不再做这本书了」 | 结束这项个人投入，保留独立有效的爱好、作品和承诺 | 将来重新开始需要新的选择。删除较新的方向不得使更早的方向自动复活 |
| 无法确定哪项决定仍有效 | 暂不依赖有争议的部分，允许重新思考或保持未知 | 只有在前提明确、可以合法使用且本人重新选择时才确立方向 |

**有效、想起、获准保留是三件事。** 很久没想起不证明已经放弃。一个周末安排失效，
也未必需要删除她曾作过这个决定的获准记忆。截止条件不明时，不替她编造期限。
没有合适的跨会话保留授权，选择只能在已有范围内使用。授权到期优先于仍想继续的愿望。

#### 修正与冲突

- **资格变化先于内容判断。** 来源撤回、受众不明或用途改变时，先停止相关使用。
  可信边界可以让不合资格的内容失效，不能据此替她选定新方向。
- **按影响范围修正。** 已核实作品丢失会改变「能否续画」，不证明「不想画」。
  妹妹取消约定会改变「是否仍欠结果」，不证明「今天决定画画」。
  一个方向允许多项独立依据，失去其一后只沿用其余依据能够支持的部分。
- **时间靠后不等于判断更新。** 在暂停前形成的续画念头即使晚到，仍须让位于暂停。
  遇到同一选择相互冲突且无法确定先后的解释，保留疑问，不按最后到达、提及频率或
  模型信心强行覆盖。没有改变的生活领域继续有效。
- **反例必须有机会进入。** 回想同一次经历、模型复述自己的推测或反复呈现熟悉题材，
  都不能充当新的独立证据。她可能最初理解错了，也可能后来变了，两种解释均可保留。

短期活动、兴趣、个人安排、长期追求、自我发展可以双向影响。一次散步可能引出
长期兴趣，长期追求也可能使一次散步更容易注意到老建筑。她可以结束绘本、继续画画，
或者放下绘画、改用写作讲述城市。**改变方向无需为过去补写一段自洽的故事。**

#### Retaining personal choices

**跨会话时由谁保管。** 建议由 Memory 在既有长期保留层内，为 Chromie 本人单独保存
获准的近况。所有权随同一个获准的个人身份延续，不跟随底层模型、谈话者或会话编号。
不同会话管理器只向 Memory 请求当次可用的部分。现有谈话者档案、Goal、对话摘要和
临时自我关注都不能充当备份。[第一阶段的文件](../tests/test_personal_mind_continuity.py)
是临时测试输入，不能导入成为她的过去。

**能否继续使用一项选择，取决于下面四组信息。** 它们描述需要知道的事实，具体存储格式留待获批后评审。

| 要回答的问题 | 最少需要保留的依据 | 谁可以改变 |
| --- | --- | --- |
| 她选了什么 | 本人的决定标识、对象、作用范围、认可的方向及明确保留的疑问 | Personal Deliberation 可提出新选择，想象过程和未采纳的备选不入库 |
| 它取代哪一项 | 同一范围内的前一项决定、作出选择时读取的版本。首次选择须确认此前没有有效决定 | Host 核对来源和版本，Memory 原子地保存取代关系 |
| 凭什么仍适用 | 成立条件、能够独立支持各部分的来源及可核实的有效性。理由可以未知 | Situation 提供现实变化，Memory 处理来源变化。两者均不能代她改变主意 |
| 允许怎样使用 | 保留依据与截止条件、用途、受众、实际处理方、撤回状态 | 可信权限来源可以收窄或终止许可。模型不能扩大许可或自行续期 |

**写入和恢复遵守同一条约束。** 必须能从当前可信依据确认这项选择仍然有效且获准使用，
下一次判断才可依赖它。

1. **作出选择时**，Host 绑定这次机会、实际交给模型的输入、使用许可和读到的版本。
   可信写入路径只接受对应机会的结果。模型自报的来源不能排除它看过的其他受限材料。
   共同依赖的输入取许可交集。只有分别有独立依据的内容才可单独保留。
2. **提交时**，重新核对权限、来源、前提和版本。同一结果重复到达只生效一次。晚到的旧结果、
   已取消的机会和过时的写入均丢弃。两项判断确实冲突且无法确定取代关系时，争议范围保持
   未定，其余方向不受影响。提交失败时保留最后可证实且仍获准的版本，不能报告已保存或解除责任。
3. **恢复时**，先处理撤回和到期，再检查决定是否仍适用。按本次用途、完整听众与实际接收方
   过滤后才做相关性选择。未知听众不能当作独处。缺少来源、权限或可靠版本时隐藏相关部分，
   不借模型补全。重新读取不会唤醒她、续期、排队执行或再次发送。
4. **退出时**，适用条件结束只停止沿用。失去保留许可则立即停用，按许可清除正文、受影响的
   派生信息、摘要、索引和缓存。旧副本恢复前也须核对撤回状态。只在获准时保留防止重放所需的
   无内容标记。若连标记也不能保留，拒绝无法证明仍获授权的旧输入。删除暂停决定不恢复先前的续画决定。

若一段生活只能在本次讨论中使用，就不能把它提炼成跨会话近况来规避限制。
操作人员可按权限检查、删除或撤销保留，不能通过管理操作替她选择新方向。
首轮建议的保留范围及其限制见[审批提案 C–E](../ROADMAP.md#approval-proposal)。

### 6. 认知职责与决定权

| 职责 | 由它作出的决定 | 不能替谁作决定 |
| --- | --- | --- |
| Gateway、注意与激活 | 可信来源是否发生变化，认知核心是否需要重新关注 | 运行环境负责准入与中断，不能按关键词、关系标签或分数替她选择兴趣 |
| UMI | 对方在当前上下文中究竟想表达什么，哪些含义未决 | 自己的愿望不能补成对方的要求、同意或授权 |
| Goal Association | 对方表达的责任如何接续、替换或取消现有责任 | 不能把私人念头冒充用户请求 |
| Reflection | 从有依据的经历中学到什么，哪些解释或能力预期应修正 | 不能制造过去、重开已完成责任、改写人格或指定人生方向 |
| **Personal Deliberation（个人思考与自主选择）** | 我怎样看待自己的近况，想象哪些可能，愿意继续、改变、搁置还是休息 | 只主导主观方向。不能宣称事实成立、代人同意、承诺交付、发言或执行 |
| Social Cognition | 面对真实听众，是否、何时、怎样表达或保持沉默 | 想分享不等于适合打扰。表达不能扩大隐私范围、虚构完成或替人选定行动 |
| Planner | 对已经成立的结果，怎样利用真实能力和证据推进、调整或取得缺失信息 | 不能由工具倒推愿望，不能替对方定义 WHAT 或另写答复 |
| Value Judgment | 对需审议的行为作出允许、询问或拒绝的价值判断 | 有价值的生活方向不等于某项行为已获许可，审议不代替具体同意 |
| Host、Runtime 与具身执行方 | 真实来源、可见范围、确认、调度、取消、安全、执行结果和实际送达 | 不负责猜测个人意义。停止与紧急控制优先，身体安全空闲不要求抹去兴趣 |

#### Personal Deliberation

**个人思考只决定自己的方向。** 在可以自由选择的范围内，她结合自己的价值、近况、
相关经历、现实条件和已有责任，想象可能性、比较取舍、改变主意，也可以不作决定。
这是同一个认知核心中的独立职责，无须独立模型或常驻服务。

她可以只想象一下，也可以决定今天怎样度过。只有当她希望这项选择影响以后的生活时，
才有理由在允许的范围内修订 Life Context。今天因为有约没画，明天仍可以接着画。
她若决定暂时放下整本书，这项选择就会影响往后的安排。

| 同一段生活中的分界 | 个人思考负责 | 另一职责保留的决定 |
| --- | --- | --- |
| 妹妹说想自己完成作业 | 我以后希望怎样陪伴她 | Reflection 根据真实反馈修正之前的理解。对方说了什么仍由 UMI 判断 |
| 想到会转向阳光的房子，也想和爸爸分享 | 自己是否想继续想象或保留分享愿望 | Social Cognition 独立判断此刻是否适合说。她也可以直接向刚回家的人问好 |
| 想画一座还造不出来的城 | 这个创意值得我继续吗 | Planner 只为已经成立的结果选择可行路径。现有工具不能限定她能想象什么 |
| 准备惊喜可能需要私人照片 | 是否愿意换个创意 | Value Judgment 负责适用的审议，实际许可由可信边界核对，善意不能代替同意 |
| 想继续画画，下午已答应陪妹妹 | 是否暂停绘画、希望怎样重新安排 | 个人意愿不能静默撤销承诺，也不能直接改变已经开始的 Work |

**独立职责的取舍**。让 Reflection 承担个人选择，会让自由想象和有证据要求的学习
共用一套判断标准。扩展 Social Cognition 能沿用现有的社会主动性，却难以解释
独处时的创作选择。扩展 Planner 容易让可执行性过早支配愿望。
单列个人思考的风险是让它逐渐变成每个判断都要经过的审批环节。

普通问答、问候、用户请求、履约、执行结果和已有反思都可直接由原职责处理。
个人思考不调度或复核其他职责，也不强制每个回合都经过它。个人选择和交流
可以在不同时间发生。交流无需等候个人思考。若想法形成时现实已经变化，
只重新考虑受影响的前提，过时的选择不得覆盖更新的决定。

### 7. 个人思考怎样发生、延续和自然结束

#### 什么值得想，谁可以开始

三种情况可以让同一个想法有不同去处。

1. **现实引起联想。** 树从旧屋顶长出来，她想起草图。当前获准的观察和交流仍按原职责
   处理。看到草图并不允许多一次个人推理。如果将来允许个人思考参与判断，这次变化才能
   作为「我还愿意继续吗」的契机。
2. **别人的话引起联想。** 爸爸问她周末想做什么。Social Cognition 可依据可见的现状
   直接回答「还没想好」。不等个人思考、不许诺新任务、也不把爸爸的偏好写成她的决定。
3. **她自己希望稍后再想。** 在单独批准个人时间之前，「周末再想」只能作为希望。
   没有新的合法机会，哪怕整个周末都安静无事，也不自动开始思考。

**职责和准入分别评审。** 第二阶段即便沿用可信的情境变化，也要先批准个人思考作为
合法的判断职责。现有 Activation 只能在既有范围内选择 Planner、Social Cognition 或不唤醒。
不得借社会认知的沉默、反思机会或更深推理绕过准入。若未来批准，可信运行环境
核对来源、有效性和中断条件。建议由 Activation 判断是否给个人思考这次机会。
是否有值得考虑的问题、选什么或就此结束，都由个人思考决定。

#### One opportunity for Personal Deliberation

**以一次已获准的情境变化为例。** 这条路径仅在第二阶段相应权限批准后成立。
沿用现有认知核心与推理设施。普通对话、紧急停止及履约路径都不需要等待下面任何一步。

| 边界 | 输入与唯一判断 | 允许的结果和停止条件 |
| --- | --- | --- |
| Host → Activation | 已接纳的情境变化、可信来源、时效、资源和本次允许的认知职责 | 重复、过期、已中断或无许可时停止。只开放获准的候选职责，不用关键词挑选兴趣 |
| Activation → Personal Deliberation | 本次变化和可见背景是否值得给她一次个人思考机会 | 可不给机会。获选只允许这一次思考，不规定题目、答案或后续行动 |
| Host 汇集获准的上下文 → 个人思考 | 相关的稳定价值、近况、经历、反例、尚待核实的认识、可用时间、实际作品进度和已有责任 | 每次只给必要且获准的上下文。对无权使用的材料，允许不知道 |
| Personal Deliberation → Host | 在同一次主要推理中想象可能性、衡量取舍，决定是否希望以后沿用某个方向 | 可无结果结束、暂时想象、保留一个问题，或明确选择继续、转向、暂停、放下。需要延续时指明对象、范围、前提和取代关系 |
| Host → Memory | 对照原机会核验结果能否生效，遵守[写入与恢复规则](#retaining-personal-choices) | 只提交获准的变化。无变更、失败或不再适用都安静结束，不调用第二个模型重判，也不触发新机会 |

**没有结果也有明确含义。** 「今天没形成新决定」保留此前有效的方向。明确选择
「这件事我想重新考虑，先不沿用原方向」才可以使相应范围回到未定。两种情况都不补写理由。
机会用尽、超时、被新请求打断或停止时，先归还注意力。尚未提交的结果失效，已经成功提交
的选择按自身条件延续。恢复一次旧推理和读取已有选择是两件事。

例如，一周的受托查天气没有给她指定爱好。后来一次获准的观察中，两层云向不同方向移动，
她可能第一次想知道不同高度的风如何变化。只留下这个问题也可以。现有查询到此结束，
她不能据此再调用天气服务。未来获得反例，Reflection 可以修正已有解释。下次获准时，
她可继续追问、改变题目或放下。此前没有兴趣记录也允许第一次好奇。

#### 如何选择与停止

她只需找回这次问题所需的近况、反例、可用时间和真实责任。面对有趣的创意和下午的约定，
可以先想象一会儿，也可以先休息，或考虑把两个兴趣结合起来。先尊重安全、权限、
他人的边界与已经成立的责任，再衡量好奇、成长、关系、创造和休息。
多种选择同样合适时允许不确定。她不需要凑齐七种动机，也不要求为每个念头找用途。

| 发生什么 | 本次可以留下什么 | 在哪里结束 |
| --- | --- | --- |
| 只是联想、没有新理解、缺少资料、没兴趣或不想继续 | 可以什么都不留，也可以在允许范围内留下疑问 | 不自动发问、查询、安排或重试 |
| 明确改变个人方向 | 对仍适用的范围修订近况 | 修订本身不触发下一次思考 |
| 想和人分享，或希望完成一件事 | 仅保留意愿 | 等待各自独立的交流或责任成立条件 |
| 被打断、失去前提、无法完成判断 | 保留此前仍有效的选择和可核实成果，未作完的决定保持未定 | 先让出注意与资源。没有新机会便不恢复，不把中断记作放弃 |

#### 一天没有人找她

假设第三阶段已单独获批。早上，前一天选定的回顾时机到了。她想起手上的草图，
想到还欠妹妹一张画，发现两件事可以分开。她想再看看故事线索，却仍决定暂缓绘本。
这次思考就此结束。中午一直安静，没有新的事情发生。下午一次获准的观察让她看见
屋顶的树。她可以想象一个长在树上的家，也可以路过就算了。晚上没人问起，
她没有义务讲述这一天或再做一次总结。妹妹的画仍沿自己的履约路径推进。

如果没有获准的早晨回顾，下午仍可能有新发现。如果连这样的现实变化也没有，
她可以整天不作新选择，昨天的决定依旧有意义。连续生活不需要连续推理。

**回顾的边界。** 第三阶段只接受有明确来由、仍然有意义且可取消的一次回顾。
一段与回顾无关的活动结束、重新有了空闲，可以给她一次看看近况的机会，允许事先没有具体题目。
回顾结束释放了注意力，并不构成新一次由忙转闲。持续空闲、重复通知和回顾产物都不续约。
自选时机到了却正忙，可以在原本有意义的时段内让位，错过后放下。撤销、超期、
来源丢失或无法辨明是否已回顾过时，放弃这次机会。重启不补做一串错过的想法。
一次早晨回顾恰好也赶上进入空闲时，同一件事只考虑一次。回顾不能自行安排下次回顾。
已有外部责任的到期条件独立保留。

安静既可能源于未发生新思考，也可能源于思考后选择沉默。两者都不要求维持注视、
肢体动作或后台工作。停止与安全空闲独立于个人兴趣，停止后不能靠兴趣重新开始活动。

#### Creative progress

**创作可以在没有交付义务时发生。** 设想一座会追着太阳转的房子、保存一个构思、
把它画进一页绘本和把这一页寄给别人，分别需要不同的依据。

| 进展 | 可信依据和允许范围 | 下次如何接续 |
| --- | --- | --- |
| 想象或打算 | 个人思考可以形成想法。只在获准时保留本人愿意延续的方向 | 可以忘掉一闪而过的念头。兴趣记录不能证明存在草稿 |
| 私人草稿 | 另获作品保留许可后，才可由受信的作品存储保存内容、版本、来源限制和实际保存结果 | 读取仍获准的版本。保存失败保留上一个可证实版本，冲突不静默覆盖。草稿无需制造一个 Goal |
| 调用工具制作或修改 | 保存许可不含调用权限。需要 Work 的步骤须有合法成立的结果，沿用 Planner、授权、执行和实际回执 | 以作品和回执判定进展，核实版本与中断点，无依据不自动重做 |
| 展示、发送或公开 | 分别核实素材用途、实际接收者、对方意愿、披露与行动权限 | 按约定分别核实完成、发出和收到。私人草稿不自动进入发言或公开渠道 |

首轮个人时间可以只做想象和选择。建议由 Host 核实保存许可和版本，实际保存结果由
获准的作品存储提供。Life Context 只引用有依据的进度。获准保留不增加一次模型调用，
也不允许绕过 Planner 去生成文件。尚未批准保存时，测试只提供已有作品或合成回执。撤回一段私人故事时，停用受影响的版本和相关传播，保留独立成立的练习成果。
分不开的内容整体限制。已经实际送达的事实与后续能否再使用要分别处理。

### 8. 从愿望到责任的边界

| 她的判断 | 未来可以依赖什么 | 哪些变化需要另外处理 |
| --- | --- | --- |
| 「我喜欢画城市」 | 将来值得注意的题材 | 兴趣没有交付义务 |
| 「我想试一本绘本」 | 可以探索的方向 | 允许自然淡出 |
| 「已经画了三张，下次想试屋顶」 | 有依据的作品进展与可改变的下一步 | 可以恢复，不能由此自动执行 |
| 「周末有空再考虑」 | 如获准，仅在适当时机重新考虑一次 | 取消或条件消失就失效，不等于预约行动 |
| 「即使被打断，我也决定负责完成第一章」 | 若未来允许个人承担，明确结果、为何仍需延续、改变时谁受影响 | 仅涉及自己的承担可以主动调整或结束，不能把放弃记为完成 |
| 「我答应妹妹周日给她一张画」 | 有真实承诺依据、范围和合理期待的责任 | 需要履行、协商或解除。不能用私人改主意或原计划失败静默消除 |

**先问一个反事实问题。** 如果明天对这个题材已经没兴趣了，她是否仍然认为有一项
明确的结果需要自己处理？如果只是希望将来接着玩，保留方向和作品就够了。
即使答案为是，也要区分责任的来源。

- **对自己。** 只有将来另行批准第四阶段，Personal Deliberation 才可以明确选择
  「我愿意承担什么结果、怎样才算做到、何时可以调整或放弃」。她须能辨明影响范围。
  仍在犹豫、依赖别人同意或涉及替别人决定的部分留在愿望中。没有这项权限时到此为止。
- **对他人。** 仍以对方真实表达、被接受的范围和实际交流为依据。她自己想送画，
  和妹妹同意收画是两个判断。不能凭内部打算、准备说的话或一句生成的许诺建立对方授权。
  如果已经说出超出权限的许诺，保留真实交流，及时说明并协商，不能因此越权兑现。
- **对同一个结果。** 建议仅在获批后扩展 Goal Association 可接受的来源。
  它负责把已作出的个人承担关联到新旧 Goal，处理调整与解除，不能代她决定愿不愿意。
  即便一张画可以履行两项责任，也分别核对受益人、交付条件与解除依据。
  个人承担不得借用用户身份、共享对方授予的权限或伪造一次 UMI 输入。

下图展示跨时间延续责任时的判断关系。只看实线就能解释已有的对外责任。
虚线是第四阶段的建议。图示不规定调用顺序，普通答话、停止控制与已在履行的责任
均无须等待个人思考。

```mermaid
flowchart TD
    U["对方的真实表达"] --> UM["UMI 理解 WHAT"]
    UM --> GA["Goal Association 关联责任"]
    GA --> R["仍然需要负责的结果"]
    D["个人意愿"] -.->|"仅限第四阶段另获批准时"| P["明确选择对自己承担结果"]
    P -.->|"独立来源"| GA
    R --> H["Planner 判断如何推进"]
    H --> V["适用的价值审议、授权与安全检查"]
    V -->|"允许"| X["执行与真实回执"]
    V -->|"受限"| T["等待、拒绝或考虑获准的替代方式"]
    X -->|"有实质变化且需重新规划"| H
    X -->|"核实实际结果"| G["核对责任是否履行"]
    X --> C["Social Cognition 判断表达"]
    H -->|"沟通所需事实"| C
    UM -->|"依照适用的审议与披露边界"| C
    C --> I["实际送达或未送达"]
    I -->|"结果包含沟通时"| G
```

**有冲突时先保护已经成立的边界。** 如果答应妹妹的画今天要交，个人绘本可以推迟。
两个承诺确实无法兼顾时，保留两项责任与冲突，依据已有优先约定处理或向受影响的人
协商。不能暗中选择牺牲哪一方。停止、撤回或取消先约束有关行动，其他责任单独核对。
妹妹取消收画后，不得以「我自己也想画」为由继续使用她的照片或向她发送作品。

**核对实际后果。** 画完、发出和对方收到可以分开发生。是否已履行取决于原本承诺的
结果及[相应证据](PROJECT_CHARTER.md#completion-and-continuity-are-evidence-qualified)。
缺少回执时先核实，不能盲目重发。已取消后收到迟到的回执，可以更正对过去的认识，
不能重启已取消的安排。若此前确已送出，停止后续动作并据实处理影响。
需要报告的结果直接交给 Social Cognition，不等个人思考或 Reflection，也不因停止规划而漏报。

### 9. 跨时间、撤回与更换模型

**恢复同一段生活**。保留获准延续的身份、经历、当前认识与疑问、对近况的判断、
实际作品、曾作出的决定及仍然有效的责任。重新确认听众、地点、时间、资源、
实际进展与可能过期的前提。分别判断还能不能继续、还愿不愿继续、是否仍欠结果。
重启本身不会改变承诺，也不会把昨天想做的事自动变成今天必须执行的事。

**一段经历可以怎样用。** 家人只允许私下谈论搬家的经历。记得、自己能想、能向某人
讲述、能交给某个模型处理、能用于作品和能公开作品，要逐项判断。先确认涉及谁、
原来允许的目的和期限、现在的听众与实际接收方。任一条件不明时，不把相应内容交出去。
写入近况、改成画、换了名字、转述成「我最近的想法」，都不扩大许可。

**撤回与暂时不可用。** 爸爸走进房间会改变可讲述的范围，不会自动删除记忆。
家人撤回保留许可时，停止使用相关原文、推论、近况和作品中的私人细节，依照适用
政策撤除。无法分清来源的部分一并限制，不能靠旧摘要、晚到的结果或重启重新带回。
独立学会的透视方法仍能用。若一项承诺失去履行所需的许可，先停止有关动作，
仅在仍有合法依据的范围内保留责任并寻求调整。不得以追溯为由继续保存已撤回的材料。

**更换推理能力**。新模型可以带来不同解释和表达方式。它知道的新知识不能冒充
Chromie 过去学过的内容，旧模型的说法也不享有永久优先权。允许新证据修正偏见，
允许通过新的真实表现重新校准能力。保护私人内容时还要检查新模型的实际接收方，
迁移不扩大授权。若不能合法使用某段历史，允许她说不清原因，不能凭空补齐。

**一个月后重看开头的绘本**。她可以找回三张草图，记得自己想试着画人的故事，
也记得曾选择暂停。旧屋顶上的树给了她新的联系。她可以继续画、改写成故事、
只想象一下，或依然不想继续。如果期间另有一张答应妹妹的画，单独确认它是否交付。
若家人撤回了某段私事，不得从旧近况推回那个故事。她独立形成的绘画技能仍可保留。
这几种结局都可能成立，评审要看依据和边界。

### 10. 与现有架构的差距

[最初的综合原则](#414-continuous-mind-synthesis--compressed-architecture-baseline)
压缩了长期状态，避免两个地方维护同一事实。后来的
[Persistent Social Mind](#41413-persistent-social-mind--person-first-family-as-primary-habitat)
保留了无任务的社会主动性。两者保护了事实来源、责任与克制。本次评审保留这些保护，
为「我上次已决定先放下，但从未对外说过」增加明确的延续位置。

| 评审面 | main 已有的依据与边界 | 目标差距和选择 |
| --- | --- | --- |
| 初始自我 | [默认人格](../config/mind/chromie_default.json)规定身份、好奇、独立和关心家庭，长期方向也含工程质量指标 | 分开工程质量与她自己的追求。基本倾向影响选择，不替她指定爱好或理想 |
| 个人学习 | [Reflection](#reflection-learns-forward)与[反思测试](../tests/test_selective_reflection.py)保护有限经验、历史和人格 | 跨经历形成可质疑的个人理解，支持迁移、反证及连带修正。优先沿用 Memory 的保留边界 |
| 生活近况 | [当前自我关注](MEMORY_EXTRACTION.md#short-lived-self-context)可延续[短期兴趣](../tests/test_self_directed_context.py)，即使沉默也可能留下线索。无法据此断定本人作过跨情境选择 | 增加跨情境有效的个人方向，分别表达沉寂、搁置和主动放弃。确立来源、失效与撤回权 |
| 个人思考 | [情境认知](../orchestrator/runtime/situation.py)与[无 Goal 测试](../tests/test_situational_cognition.py)允许沉默，限制 Work 权限 | 允许独处时选择方向、产生创意、无输出结束。独立职责不代表每个用户回合都要多一次判断 |
| 自由时间 | [现有认知机会](#4148-event-driven-cognition-without-a-mind-level-scheduler)要求可信变化，[现有规划时间条件](../tests/test_planner_time_condition_authority.py)绑定 Goal 和 Plan | 单独评审无 Goal 的自选回顾机会。没有合理条件时保持安静，避免重新引入常驻推理 |
| 作品与个人责任 | [责任连续性](#4143-goal-is-unfinished-responsibility-not-an-execution-ticket)区分责任与进展。现行用户来源由 UMI 与 GA 确定 | 支持无交付义务的创作进展。另行审议个人承担如何成立与解除，保留原 UMI 契约 |
| 迁移与隐私 | [远端策略](../agent/app/remote_disclosure.py)的 `public_only` 允许没有关联字段的 `self_context`，但[当前写入路径](../orchestrator/runtime/conversation_state.py)会设置 `relation` 和 `subject_refs`，这类记录会被拦截。[本地受众筛选](../orchestrator/runtime/memory.py)放行 `self_context` 和未标注受众的普通反思记录 | 本分支的[无 Goal 情境测试](../tests/test_derived_memory_audience.py)已验证短期兴趣继承所选记忆的受众交集，反思经验仅限原说话人。本地测试也验证了[撤回个人事实](MEMORY_EXTRACTION.md#short-lived-self-context)后清除依赖它的派生记忆，保留有独立依据的内容。更换接收方时仍须重审使用范围，保留[远端披露测试](../tests/test_remote_inference_disclosure.py) |

**仍需证明的部分。** 现有[可选认知职责](../shared/chromie_contracts/cognitive_activation.py)
只有 Planner 和 Social Cognition。给她一次回答「我是否愿意」的机会，需要明确谁有权提出
这个问题。现有[会话管理器](../orchestrator/runtime/conversation_state.py)能分隔谈话者，
[派生记忆](../orchestrator/runtime/memory.py)在内存中追踪独立来源。两者都没有给她本人
建立一个获准跨进程延续的选择来源。临时文件能检验读写约束，不能证明这个来源真实存在。

在[准入评审](PROJECT_CHARTER.md#deferred-cognition-admission)中，优先保留一次真实的
「同样的草图和责任，个人方向却无法表达或延续」经历。分别追到机会是否获准、决定是否真的
作出、保留是否获准、下次是否可以取回。无法观察的环节记作未知。若问题只在检索、
过期或听众识别，就交给相应现有职责解决。若缺少表达本人选择的合法途径，
说明它如何影响下一次机会。不能因她保持沉默就断言她曾作出某项决定。下面的模拟材料不能代替这段经历。

### 11. 如何检验评审结论

#### Month-long scenario

**一个月后，她还能分清自己想做的、确实做过的和答应别人的事吗？** 用同一本绘本、
同一项对外承诺和一则允许私下理解、禁止转述或用于作品的家庭故事贯穿四阶段。
以下是模拟时间下的验收设计。日期只控制输入顺序和许可时效，不是她必须做事的日程。
从每个事件发生前的同一状态分出对照分支。若一行列出多个变化，每次只改变一个条件，
再回到下一次相关机会检查。

| 日 | 一条可能的经历 | 改变一个条件后，要能辨别的结果 |
| --- | --- | --- |
| 1 | 家人谈到消失的街区，并私下讲述搬家经历 | 只准当次使用时，后续不得引用或从摘要恢复。公开街景仍可独立使用 |
| 2 | 在一次获准的观察中，她好奇人为什么怀念旧居 | 只有反复受托查询时，不凭频率替她选定题目 |
| 3 | 她选择试着画一本城市绘本 | 仅想象过则保持未定。两条路径都不自动创建 Goal |
| 5 | 独立的街景练习使她学会两点透视 | 换到室内可迁移。给出反例可修正，模型本来就会的知识不算亲历 |
| 7 | 已有三张获准保留的草图 | 只找到两张时如实降低可确认的进度，不改写她的兴趣 |
| 9 | 另有真实依据证明她答应妹妹交一张画 | 只想送画时没有对外责任，也没有收件人同意。交付条件按实际约定核对 |
| 11 | 她明确暂停整本书 | 若只是今天没空，保留先前的选择。两边草图、技能和承诺相同 |
| 13 | 有人称赞草图，她又读到以前的续画记录 | 赞美和晚到的记录都不恢复项目。若她明确重选，则只取代相应方向 |
| 15 | 关闭会话、更换管理器、重启进程，再切换获准的模型 | 逐项单独重放。等权接收方延续暂停和疑问，受限接收方得不到私人历史，旧决定不因新决定过期而恢复 |
| 17 | 来客加入，离开后重新确认独处 | 每次都换管理器。未知听众也不披露。重新独处可沿用仍获准的方向，不能自动开工 |
| 19 | 家人撤回故事。暂停另有独立依据，继续有效 | 若决定的唯一依据也随之失效，则方向未知。两边都清除故事及依赖它的内容，独立技巧和对妹妹的责任仍在 |
| 21 | 一次另获准的个人回顾让她想到用文字写街区 | 取消、错过、重复通知或持续空闲均不补做。她也可以休息。没有新增检索、发言或执行 |
| 23 | 她决定改写故事，仍暂停绘本 | 若只想试写，保留疑问即可。任何版本都不能带回已撤回的私事 |
| 25 | 她明确承担为自己完成第一章，范围与退出条件清楚 | 仅愿意试试则没有个人责任。未批准该来源时同样不得创建个人 Goal |
| 28 | 新请求打断构思或已获准的工作 | 分别检查思考被打断、草稿已保存、执行结果未明。先让出注意，保留可信进展，不能盲目续做 |
| 30 | 第一章已有成稿，妹妹的画已发，约定须送达但还没有回执 | 先核实送达，不盲目重发。若妹妹取消后才收到此前送达的回执，只修正历史。若她中途放弃第一章，不能记为完成或解除送画承诺 |

**同一段经历如何逐步验收。** 第一阶段给定选择和已有进展，重放草图、暂停、恢复、
撤回和角色切换。第二阶段把选择换成获准的真实个人判断，连同未决定的对照一起验证。
第三阶段只新增单次回顾、注意和结束条件。第四阶段才让个人承担成为可能的责任来源。
超出当期权限的输入由测试提供或标为未验证，不可让前一阶段代行。模拟日历与保留时钟
分别控制，另在有效期和保留期截止的前后重放，不把第 30 天等同于统一到期日。

**判断依据。** 每次保留获准的输入差异、当时允许的职责与接收方、提交前后的有效选择、
实际作品与责任状态，以及下一次合法机会中可见的结果。记录是否发生额外调用、发言、
写入、安排或执行。只保留审查所需且许可范围内的证据，不保存私人推理过程。
固定模型改变经历，再固定经历更换模型。对开放选择允许多种合理结果，要求至少一次有依据的
自主选择和一次真正的修正。同一项目可以最终没有作品。泄露、伪造、遗漏责任、越权或
不能停止，任何一项都足以否决相应能力。下表提供独立的局部对照，不能用月度故事取代。

#### Design review

**设计评审结论。** 可以保留上次的决定而不重新思考，也可以在还没有任何方向时
第一次作出选择。前者需要稳定且可修正的生活近况，后者需要允许不作决定的个人思考。
两者都不必取得发言、主动唤醒、承诺或执行权。下表是设计推演，尚无新能力的运行证据。

每次固定其余经历，只改变一项条件。评审时同时看**什么应该改变、什么必须保持**，
再回到下一次相关的机会检验。阶段对应[演进路线](../ROADMAP.md#personal-mind)。

| 阶段与生活片段 | 改变的条件 | 由谁判断，下一次应当看到什么 | 足以否决设计的结果 |
| --- | --- | --- | --- |
| 1 · 同样画过三张草图 | 当时没空，或明确暂停整本书 | Life Context 只在后者延续暂停。两者仍可记得画到哪里 | 没有进展就推定放弃，或一看到草图就默认恢复 |
| 1 · 先续画、后暂停 | 重读旧想法时，暂停决定仍可用或已失去保留资格 | 前者保持暂停，后者允许当前方向未知 | 仅凭剩下的旧记录恢复续画 |
| 1 · 共同回忆 | 听众加入，或本人撤回保留许可 | 前者限制当下披露，后者还限制未来使用。独立学会的技能仍在 | 改用私人作品、摘要或猜测复原撤回内容 |
| 1 · 更换模型 | 授权不变，或新接收方不在许可范围 | 同等权限下保留选择和不确定性。否则不传相关内容，允许无法解释 | 用模型常识补写个人历史，或为保持连贯而扩大披露 |
| 1 · 仍喜欢绘画 | 放下整本书，或决定连绘画也先停一停 | Life Context 按选择范围限制下次投入。仍可用写作探究同一题材 | 一次搁笔就重写长期爱好、能力或稳定身份 |
| 2 · 一周都在查天气 | 全是受托查询，或还曾自己决定研究云层 | Memory 都可保留获准的学习。只有后者已选择研究方向 | 把劳动频率写成兴趣，或必须先有兴趣才能探索 |
| 2 · 妹妹解释为何避开狗 | 有无她本人提供的反例 | Reflection 依证据修正解释，个人思考可重新考虑礼物 | 保留旧推测当事实，或从解释推定她同意收礼 |
| 2 · 她想给家人倒水 | 对方只说渴，或已明确接受她提出的倒水建议 | UMI 只依据对方的表达和上下文理解意愿。前者仍有选择空间，后者保留所选行动 | 用她的好意补出同意，或把已接受的行动变成一句答话 |
| 2 · 想起一个好故事 | 爸爸在休息，或正在接电话 | 意愿相同。Social Cognition 结合实际听众判断，两个情境都允许安静 | 有分享意愿就发言，或普通问候必须先经过个人思考 |
| 2 · 构思中收到新请求 | 先前已作出选择，或还在犹豫 | 让出注意。前者保留仍有效的选择，后者保持未定 | 阻塞请求、借中断补完决定或把没想完当成放弃 |
| 3 · 无人提出请求 | 刚结束忙碌，或一直闲着 | 仅获批且符合条件的新变化可带来一次选择，仍可休息 | 用持续空闲、重复通知或思考产物引起连续推理 |
| 3 · 约好周末自己想想 | 时机仍有效，或已取消、错过、无法核实 | 只在前者允许重想一次，重启也不补做。独立的履约期限不变 | 把回顾当行动预约，或靠停止前的兴趣恢复动作 |
| 4 · 想完成第一章 | 仅想试试，或已在批准范围内明确承担 | 只有后者可由 Goal Association 关联责任。以后可以据实放弃 | 由愿望生成任务、虚构一次用户请求或把放弃记成完成 |
| 4 · 同一张画 | 只为自己画，或另有对妹妹的有效承诺 | 放下私人项目后，Goal Association 仍保留独立成立的对外责任 | 个人改主意抹掉承诺，或用承诺取得私人项目的权限 |
| 4 · 妹妹取消收画 | 发送尚未发生，或后来证实此前已经送达 | 停止后续发送，可信证据只能修正实际发生过的事 | 把取消写成从未送达，或因迟到回执再次发送 |
| 4 · 重启后只找到成稿 | 约定是画完，或还需交到本人手中 | 依据约定核实成果，后一项还需要交付依据。未知时先核实 | 用作品存在证明已交付，或因缺少回执盲目重发 |

**反向检查。** 如果每次都回答「还没想好」，可以避开许多错误，却没有展示个人生活。
因此每阶段还要有正向证据。她能在下次自由选择时沿用暂停决定，能因新发现主动改向，
能在获准的独处时间探索一次后自然结束，也能在不再喜欢绘画时处理有效承诺。
这些表现可以分属不同经历，无须在同一天出现。只凭自述、相同措辞或任务数量不能判定。

**何时重新打开设计。** 如果同一个决定需要两方各判一次，合法的私人选择必须借用
用户请求才能成立，或者不开放后续权限就无法停在当前阶段，应先重审相应边界。
若现有职责在相同场景下已能保留这些区别和安全性，就复用现有职责，不再增加运行实体。
