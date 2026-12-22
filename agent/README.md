# Chromie Agent Cognitive Service

[Social Cognition](../docs/PROJECT_CHARTER.md#social-cognition--accepted-target-2026-09-14)
owns interaction planning and wording. `POST /social-cognition` serves admitted
UMI, Goal/Work/Evidence state and trusted Situation through one shared transaction.
Planner retains Work HOW and typed communication needs; UMI/GA retain meaning and
continuity. Foreground SC uses realtime priority; genuine unresolved social
reasoning has one bounded deliberative continuation. See the
[source inventory](../docs/COGNITIVE_TURN_LOOP.md#source-migration-inventory) and
[evidence limits](../docs/STATUS.md#social-cognition-migration).

`chromie-agent` is Chromie's single model-facing cognitive service. It exposes
separately testable User Meaning Interpretation, Goal Association, the Planner, Value Judgment,
Social Cognition for shared interaction state, Reflection, capability-catalog, and WorkDAG diagnostic
surfaces. These are module/contract boundaries inside one FastAPI service, not a
microservice per cognitive role. The Cognitive Gateway itself remains Host-owned.

The service is **not** a second orchestration runtime. The retired `AgentRuntime`,
`InteractionRuntime`, specialized semantic Agent pipeline, `/run`, `/interaction`,
`/agents`, independent response-authoring stage, and Tool Result Interpreter
surfaces have been removed. There is one Planner. SC owns Communicative Acts;
the Planner receives bounded Responsibility/Goal/Work/Evidence state on initial and
event-driven re-entry. Re-entry includes one immutable exact affected-Goal scope;
unrelated sibling Work remains outside the Planner transaction; relevant sibling speech
is read-only delivery context. Planner owns
Capability/argument/step semantics, while the shared validation kernel projects only
uniquely derivable duplicate parameter provenance. The Host Orchestrator owns turn coordination
and the trusted asynchronous `CapabilityRuntime`; Soridormi remains an execution
provider behind the Capability boundary.

UMI-triggered and GA/Evidence-triggered Planner calls have independent task identities. Canonical Planner results can reuse a subset of `existing_work_activities`, add steps, and explicitly cancel named Activities with `cancel_activity_ids`. Omission preserves existing Work. The role Memory projection uses already filtered entries; Runtime owns commit and dispatch validation. See [Cognitive Turn Loop](../docs/COGNITIVE_TURN_LOOP.md) and [Memory Extraction](../docs/MEMORY_EXTRACTION.md).

The Planner admits a complete, fully bound information-acquisition stage with an
honest partial whole-Goal score and explicit per-Goal/aggregate deferred obligations.
The acquisition result leaves the Goal open. Matching completed Evidence and source
Plan identity permit a new Planner decision; effect confirmation and response-delivery
barriers remain in Runtime. Failed or mismatched acquisition Evidence cannot establish
either conditional branch. Work supplies the exact confirmation need and immutable proposed steps; SC authors
the question. Host requires exact scope and actual consent before effect dispatch.
See the [interaction contract](../docs/HUMAN_LIKE_INTERACTION_CONTRACT.md).


Required Planner projections preserve complete admitted Goals, bindings, Work,
Evidence, source Plans, delivery context and capability applicability contracts.
Existing per-section character budgets reject oversized required inputs before
inference instead of omitting fields or entries. Complete Planner executable
catalogs are serialized losslessly under the transport whole-request budget,
including reserved output and safety margin, without a separate character cap.
Streaming applies the same rule
before any Work commitment. Budget rejection retains the full Goal scope,
records zero model attempts, and cannot trigger semantic Deep delegation or
partial execution. Optional Situation relevance and auxiliary decoration remain
separate background projections; their omission cannot establish Goal truth.
The existing provider preflight still checks the complete request's model budget.

## Authority boundary

Social Cognition projects an exact Session Memory mirror only once when the same
Goal/Work/tool snapshot already exists at the top level. Unique and divergent
Memory facts remain complete; the trusted request and snapshot digest are unchanged.
This avoids repeated transport snapshots exhausting the role's context budget
without summarizing meaning or raising the budget.

SGLang UMI requests bound JSON layout whitespace to 16 characters between
elements through the existing `x-guidance.max_whitespace_cnt` decoder option.
The serving adapter forwards this option for ordinary JSON requests as well
as tagged formats. This prevents layout from exhausting the output budget;
string values, semantic Schema/DTO rules and primary-call ownership are unchanged.

UMI hands off complete contextual natural-language intentions, required value review,
confidence and source evidence alongside immutable original input. UMI authors no
`output_mode`, `body_effect_family` or `continuity_scope`.
All actions, modifiers, quantities, units, negation and relations stay in `outcome`.
One compound intention can remain one Responsibility. UMI authors no argument table,
Goal relationship or activation timestamp. GA owns continuity; its new Goal text is an exact Host projection of UMI. SC owns communication and Social
Attention, receives the same intent concurrently, and has first compute priority.

Planner owns Activity decomposition, capability choice, argument realization and
waiting. It receives complete common contracts plus the full library index; one
bounded detail request can precede its complete plan. Locked or unavailable capabilities grant no execution.

An answer beside executable Work always has a primary Planner-authored response
Need with explicit timing and position, including an answer grounded in current
perception. Host carries the decision's observation references into that exact
Need without moving it or choosing timing. An activity-free perception answer may
be projected only when there is no executable Work to order it against. Provider
parallel eligibility and Capability-only dependency validation still apply.
Planner `argument_sources` carry closed `UserTurnEnvelope` token spans instead of
model-retyped quotes. Trusted code materializes canonical `source_quote` text from those
spans; canonical parameter resolutions and time conditions retain their existing quote
forms. Provenance still does not prove semantic conversion accuracy.

The initial streaming Planner reads recent dialogue, the current reply
and the scoped UMI outcomes together before choosing abilities. Long
turns retain their full immutable source without a shortened reminder.
An accepted effect remains due even if agreeing adds no Activity.
An open request can leave the choice of remedy to a later exchange.
Dialogue and Memory citations establish facts for an answer. They do
not change the scope of Work. UMI continues to express WHAT in words.

For a contextual item the Planner can cite the owning outcome when the
reply alone lacks the description. An observation can establish where
to look. It cannot supply the person's selection of an item.
Runtime retains canonical binding, confirmation, sequential physical execution,
cancellation, restart-safe timers and evidence.

UMI, committed Goal changes and trusted execution state may trigger scoped Planner Work.
Those owners and trusted Situation may independently request SC communication.
Goal-free Situation supplies no Responsibility, Goal or Capability Work permission,
including safe reads. `SocialCognitionResolver` serves the `/social-cognition` contract and configured
Fast/Deep clients, with the same interaction authority and immutable Activity checks
for ordinary turns and trusted Situation. Only an unresolved
Fast decision with no Activity/Memory result may delegate once; direct Deep readiness
has the same restricted scope. A complete decision has no second model reviewer.
Runtime validates all returned provenance, identity, delivered repair references and
Memory candidates before committing Memory or preserving exact speech for delivery.

Primary and Deep UMI reject downstream parameter/relationship fields. Missing
execution inputs belong to Planner; only genuine uncertainty about user meaning
can enter the single source-based Deep UMI path.

GA inherits new Goal WHAT directly from accepted UMI references. Existing Goals use
source-bound `requirement_changes`, without model-authored descriptions. Host validates
the original Goal snapshot and commits the selected requirements and provenance
atomically. Updates that would leave incompatible retained typed constraints require
an explicitly sourced replacement Goal; Planner retains Work decisions. See
[Goal meaning inheritance](../docs/COGNITIVE_TURN_LOOP.md#goal-meaning-inheritance).

```text
Perception
  ↓
Cognitive Gateway
  ↓
User Meaning Interpretation     WHAT only
  ├──────────────────┬───────────────────┐
  ↓                  ↓                   ↓
SC                   Goal Association    Planner
communication        Goal continuity     Work HOW
  ↓                  │                   ↓
Communicative Acts   │                   Plan / Activities
  └──────────────────┴───────────────────┘
                     ↓
Host / CapabilityRuntime   correlation, admission and trusted delivery/execution
          ↓
Provider events         what happened
          ↓
Evidence                what is true
          ↓
CognitiveOpportunity    ephemeral readiness trigger when useful
          ↓
Planner                  0..N Activity changes or none (Goal-bound)

Goal-free trusted Situation
          ↓
/social-cognition        SC interaction planning; exact acts or silence; no task Work
```

Optional Social Attention expression is emitted inside SC's primary interaction
result, anchored to its exact communicative act. Requested actions remain Planner
Work. Optional expression has no task Goal-completion authority and requires no
second decoration model call.

Goal Association keeps one semantic authority while separating implementation concerns: `app/goal_association_contract.py` owns only the model-facing typed DTO/schema and local normalization rules, while `app/goal_association.py` owns the resolver/inference transaction that decides canonical Goal continuity. The contract module has no model client, runtime state, Goal commit, or tracing authority.

The primary GA result contains `associations` and `new_goals`. A new-Goal row
contains only `source_responsibility_refs`, `related_goal_ids`, and
`supersedes_goal_ids`: it is GA's report that the Responsibility has no retained
association, and trusted code materializes the new Goal's identity, copying UMI
WHAT and GA relationship choices unchanged.
Only open supplied Goals can be superseded. Terminal Goals remain historical
context. The former unassociated-ref-only collection is retired. GA does not
require UMI to pre-extract media operations; Planner owns those arguments.
UMI still owns initial Planner activation, with no Host inference or repair.

A new media Goal may have no retained `media_operation` (`none`). Planner selects
the operation and arguments from the complete accepted meaning. An existing
explicit operation remains binding; invalid operations fail closed. Executable
media work still requires a declared, available media Capability; speech or vocal
synthesis cannot substitute for playback.

GA may regenerate one unambiguously malformed object/array container only after
the complete original claims pass deterministic preflight. Acceptance compares
every authored field/value with that lossless projection. Unknown fields, invalid
optional meaning, conflicting decisions and any semantic change reject; preprocessing
cannot delete them to salvage the result. See the [turn-loop contract](../docs/COGNITIVE_TURN_LOOP.md#30-deeper-passes-are-cognition-depth-not-repair).

WorkDAG endpoints are deterministic validation/execution infrastructure. The retired LLM `WorkDAGPlanner` bridge has been removed; WorkDAG infrastructure does not own cognitive planning.

## Current HTTP surface

Important endpoints include:

- `GET /health`
- `GET /capabilities`
- `GET /capabilities/catalog`
- User Meaning Interpretation / cognitive-core endpoints
- `POST /goal-association`
- `POST /plan-advance`
- `POST /plan`
- `POST /value-judgment`
- `POST /social-cognition` (shared interaction planning, including Goal-free Situation)
- `POST /social-cognition/startup-greeting` (optional SC wake-up line)
- `GET /agent-skills`
- WorkDAG planning execution, cancellation and DAGEngine status

See [`../docs/API_REFERENCE.md`](../docs/API_REFERENCE.md) for the exact maintained API surface.

## Auxiliary social decoration

SC schemas receive only exact eligible expression catalog candidates; provider-owned body
calibration, backend identity, joint targets, and low-level controller parameters are
excluded. Runtime validates or suppresses the exact SC proposal and Soridormi
resolves an accepted semantic target for its active embodiment. No independent
social-decoration model configuration surface exists.

## Capability and Agent Skill distinction

Executable provider functionality is a **Capability**. Reusable model-facing knowledge/procedure packages are **Agent Skills**. Do not use executable `SkillRuntime`/`SkillRequest` vocabulary inside Chromie's canonical runtime. Soridormi may still use provider-local wire `skill_id`, translated at its adapter boundary.

The built-in `chromie.clock.local` Capability is the trusted read-only source for
current local date/time and UTC offset. It takes no arguments, returns immutable
Evidence through the ordinary tool-result path, and does not permit a Planner to
guess or announce the current time before that Evidence returns.

## WorkDAG diagnostics

WorkDAG validation and explicitly gated execution remain available for engineering/control-plane diagnostics. Read-only, planning, guarded, and physical execution retain their separate authorization gates. These endpoints do not replace the canonical Planner.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r agent/requirements.txt
PYTHONPATH=agent uvicorn app.main:app --host 0.0.0.0 --port 8092
```

The service can run with `AGENT_USE_LLM=0` for dependency-light control-plane tests where the individual current components support it.

For project architecture and current status, see:

- [Goal-Driven Cognitive Architecture](../docs/GOAL_DRIVEN_COGNITIVE_ARCHITECTURE.md)
- [Semantic Authority](../docs/SEMANTIC_AUTHORITY.md)
- [Social Attention Behavior Domain](../docs/SOCIAL_ATTENTION_BEHAVIOR_DOMAIN.md)
- [Agent Skills Architecture](../docs/AGENT_SKILLS_ARCHITECTURE.md)
- [Status](../docs/STATUS.md)

Additional owned mechanical contracts:

- [Capability Result Evidence Re-entry](../docs/CAPABILITY_RESULT_EVIDENCE_REENTRY.md)
- [WorkDAG mechanics and concurrency](../docs/WORK_DAG.md)
