# Chromie Roadmap

Chromie is in active development. This roadmap owns delivery order and exit
criteria; current implementation and evidence state live in
[docs/STATUS.md](docs/STATUS.md), and completed history lives in Git and the
[CHANGELOG](CHANGELOG.md).

The current focus is a **Goal-driven single semantic authority**. The Cognitive
Gateway owns ingress, protective reflexes, and attention admission. The
Goal-driven Cognitive Core owns ordinary semantic interpretation, goal
association, Planner-authored Work, Value Judgment, Social Cognition
communication, and outcome reconciliation. Provider and Host boundaries remain
the only authorities for effects. The core embodied target is a qualified
simulator provider. Chromie's cognition must remain backend-neutral;
physical-robot commissioning is optional Soridormi/provider work and is not a
Chromie milestone or release prerequisite.

Sequential milestone codes are not part of the current project model. Work is
organized by capability, risk, and retained evidence.

UMI owns complete natural-language meaning and provider-neutral result type; GA
owns retained Goal association and Host inherits new Goal meaning; the one
Planner owns parameter extraction, realization and readiness
(PLANNER-AUTHORITY-001); Value Judgment reviews value-relevant effects
(VALUE-JUDGMENT-001); SC owns ordinary communication. No model, profile or
release is promoted.

## Social Cognition migration

The owner approved the [Social Cognition target](docs/PROJECT_CHARTER.md#social-cognition--accepted-target-2026-09-14)
on 2026-09-14 and authorized implementation, multimodal interaction,
environment-driven initiative and high-priority foreground scheduling. The
communication responsibility has moved from Planner to this distinct Core owner;
UMI/GA, Work planning, Memory, Host and Soridormi retain their own truth and
permissions. The retired response/critic/Social Attention model paths and
Planner-authored speech must not return.

The transaction contracts and the coherent migration of the maintained path are
source-complete. Remaining order:

1. **Prove authority and behavior.** Freeze bilingual contrasting episodes,
   including substantive dialogue without Work, pending/delivered speech,
   results overtaking progress, multi-Goal scope, failures and interruption.
   Apply the [acceptance contract](docs/ACCEPTANCE.md#social-cognition-acceptance)
   and semantic qualification method to both owners and the combined workflow.
2. **Measure the scheduling tradeoff.** Verify SGLang scheduler support and
   configuration for independently prioritized requests; measure idle and
   contended first meaningful response, task completion and TTS, and rule out
   Planner starvation.
3. **Retain the evidence closure sequence.** Canonical local gates, narrow
   current-revision supervised voice and the default target-evidence profile
   remain required. Source implementation, automated verification, target
   validation and release readiness are recorded separately in Status.

## Current priorities

1. **Everyday live-cohort root-cause repairs (active Issue).** Run the
   `scenarios/everyday/` cohort against Soridormi MuJoCo, judge every case and
   repair each failure at its earliest responsible owner. Scope:
   [checkpoint](DEVELOPMENT_CHECKPOINT.md); next steps:
   [Status open work](docs/STATUS.md#current-open-work).
2. **Long-running social skill (owner-approved 2026-10-25 and 2026-10-28).** In
   order: Soridormi's mock perception marks the current speaker and the Host projects
   it as trusted target evidence (done 2026-10-28; auxiliary looks and gestures can aim
   at the person); Soridormi `attend_to_person` (gaze follow, natural blinking,
   listening and thinking posture, head-resource suspension, stop) with deterministic
   simulator tests; Runtime lifecycle across turns; one optional Social Cognition
   field, its schema size measured before deployment; live-text scenarios and a
   supervised voice_mujoco measurement of speech-to-gaze time. Contract:
   [Social Attention](docs/SOCIAL_ATTENTION_BEHAVIOR_DOMAIN.md#long-running-social-skill).
3. **Semantic transaction simplification and generalization.** Source-span
   provenance, semantic-artifact lineage, the SC model-view diet and the
   provider-declared semantic Capability facade substrate are implemented.
   Remaining, in order:
   - publish the semantic facade on the live Soridormi catalog, beginning with
     semantic turn direction, and prove backend changes do not change Goal/Plan
     meaning;
   - add declared metamorphic families (paraphrase, bilingual equivalence,
     irrelevant context, catalog permutation, controlled semantic deltas,
     provider-realization invariance, compositional recombination) and bounded
     stateful episodes to the existing scenario and general-ability
     infrastructure;
   - only then requalify the model/profile on the reduced transactions, then
     SGLang priority/contention, then latency.
4. **Persistent Social Mind qualification.** The person-first identity,
   Goal-free Situation wake, trusted social-perception ingress, relational
   Memory with privacy provenance, social feedback and bounded self-initiative
   contracts are source-implemented. Concrete perception and identity
   adapters, real-model social judgment and live multi-person interaction
   remain unqualified. Extend General Ability evidence (family life, meeting a
   new person, familiarity, negative feedback, privacy boundaries, doing
   nothing, Capability temptation without need) before wider autonomy.
5. **Evidence closure.** Preserve the canonical local gate, then narrow
   current-revision voice proof, then default target-evidence closure.

Across all lines: `use less to solve more`; fix the earliest wrong boundary; do
not add a `SpeechManager`, Response Composer, recovery brain, compatibility
semantic path, or a second WorkDAG semantic owner.

## Architecture review order

Use the [continuous loop](docs/GOAL_DRIVEN_COGNITIVE_ARCHITECTURE.md#decisions-when-the-world-changes)
to review the priorities above. The order below describes dependencies
between design decisions. It opens no parallel delivery line. The
[active Issue](DEVELOPMENT_CHECKPOINT.md#active-issue--everyday-live-cohort-root-cause-repairs)
and the [evidence sequence](#social-cognition-migration) stay in force.
For each step, work in this order.

1. **Review the design.** Use the [end-to-end design](docs/GOAL_DRIVEN_COGNITIVE_ARCHITECTURE.md#end-to-end-design)
   to identify the owner of each decision, its evidence and what would
   change it. Confirm the boundary before changing behavior.
2. **Connect the existing owners.** Trace one request from admission to
   its verified result, plus a matching request that must remain held.
   Preserve the Goal, attempted Work, execution evidence and delivered
   speech across re-entry. Exercise a physical task and an information
   task through the same lifecycle. Fill only demonstrated gaps in
   existing owners. Keep the [formal confirmation repair](DEVELOPMENT_CHECKPOINT.md#next-work)
   as one part of this path.
3. **Qualify the behavior.** Compare native decisions and actual effects
   across the frozen contrasts. Locate the earliest shared failure before
   considering local prompt, model or capability changes. A structural
   replay cannot settle semantic quality.

The following priorities apply that sequence to successively wider changes.

1. **Establish when to act.** Separate an offer, an authorized request, a
   currently valid target and a verified effect. Pair premature action and
   omitted authorized action with direct request, refusal and withdrawal.
   Change the intended recipient or target, then change an
   unrelated object as a control. Require the right action or hold, value
   review where required, and a truthful account of the result.
2. **Preserve those decisions as conditions change.** Review continuous
   interaction and context selection together. Equivalent views must
   preserve obligations. Corrections and audience changes must remove
   obsolete or restricted information. Changing inference backends must
   preserve those limits. Interrupting speech must leave unrelated authorized
   Work intact. Measure time to useful response and verified outcome
   separately under contention. No speed gain excuses a missed obligation.
3. **Bound what can continue across restart.** A surviving responsibility
   tells us what may still be owed. Only execution history can distinguish a
   fresh attempt from a possible duplicate. Compare interruption before
   dispatch, after dispatch with a lost reply, and after verified completion.
   Preserve terminal evidence within retention policy, reject obsolete
   permission and withhold repeat effects while the outcome remains unknown.

Keep Runtime responsibilities narrow and governance independent in all
three reviews. Prefer removing duplicate decisions inside an existing owner.
Only reopen a boundary for an evidenced failure that the owner cannot
represent under the [Charter review rules](docs/PROJECT_CHARTER.md#architecture-irreducibility-review).
Wider retention, new sensing permissions and unattended autonomy remain
outside this plan.

## Pluggable Inference Runtime

The owner authorized the inference runtime independently of the everyday delivery line and selected Basalt with Gemma 4 12B for all cognitive roles on the RTX 5090.
Basalt has live RTX 5090 evidence for text and native structured generation. SGLang has live concurrency evidence. Strata has live CUDA evidence for its post-validated chat API and a repeated Qwen3.6 frozen workload. Basalt, Strata and SGLang each completed two runs of the same 23 frozen Qwen requests. All six runs passed every Schema and Host check. Their semantic scores and measured deployment latencies are recorded in the [handoff](HANDOFF.md#current-snapshot). The RTX 4090 Laptop retains its SGLang deployment.

| Issue | Exit evidence |
| --- | --- |
| `inference-runtime-contract` | Ordered output and one correlated receipt, including interrupted, truncated and rejected requests. |
| `decouple-cognitive-inference` | Admitted UMI and other role requests reach the selected execution boundary with their original cognitive contracts. |
| `inference-backend-adapters` | Real Ollama control, real Basalt structured generation, concurrent SGLang requests and a version-bound Strata capability check. |
| `inference-resource-management` | Deadlines cover queueing and execution, waiting priorities hold, and cancellation releases only the admitted request's slot. |
| `inference-runtime-benchmark` | Compare the same model artifact and frozen cognitive workload, with execution time and role acceptance scored separately. |

## Completed foundations

Completed foundations are represented by capabilities and evidence, not by
sequential milestone numbers. Earlier incremental work is represented by two completed foundation groups:

- **Local interaction foundation:** Compose-based services, ASR/TTS contracts,
  bounded session state, playback ordering, reversible speech-start barge-in,
  order-aware echo resume, deterministic stop and cancellation, and simulator
  integration. Physical audio remains an open evidence track.
- **Goal-driven control-plane foundation:** Cognitive Gateway admission,
  immutable turn envelopes, Core-owned User Meaning Interpretation, Goal Association,
  the Planner contract, SC-owned Communicative Activities, Trusted Capability
  Runtime validation, outcome evidence, and fail-closed execution.

Source lines completed on top of them (details in Git history and the CHANGELOG):
asynchronous transport-independent Capability Runtime (dispatch receipts,
lifecycle events, incremental terminal Evidence, detached re-entry, late-result
suppression); removal of Host-authored semantic responses for confirmation,
cancellation, result meaning and body recovery; Planner-owned WorkDAG with a
mechanical DAGEngine; Continuous Mind wake/re-entry, bounded Situation,
structured time conditions and context-activated Memory; layered prompt prefixes;
semantic authority closure (`apply` is the only authoritative semantic path);
the need-first one-Planner contract; and Value
Judgment.

These foundations are maintained only while their automated contracts remain
passing.

## Active source work

### Social Cognition interaction and independent Work — source implemented, qualification open

`/plan-advance` emits one complete Work decision; `/social-cognition` authors
interaction from the shared UMI result, canonical needs, Work/Evidence state or
trusted Situation. GA/Work and SC proceed independently until a required
confirmation or explicit ordering dependency must join.

Maintained exit criteria:

- complete validated SC results precede delivery; no raw tokens or partial JSON;
- exact typed communication needs preserve confirmation, input and before/after
  Work ordering; optional SC does not delay independent Work;
- actual playback, interruption and cancellation retain exact identity and truth;
- trusted environmental initiative needs no synthetic UMI or task Goal;
- optional expression uses qualified targets and providers without task authority;
- freeze and adjudicate SC and Work transactions, run full local gates, and retain
  current-target latency/contention and physical-evidence gaps separately.

Current evidence is owned by [STATUS.md](docs/STATUS.md#social-cognition-migration).

### Goal-scoped Interaction Ledger and current-turn continuity

The append-only Interaction Ledger and bounded Goal-scoped Interaction Context
are supplied to Goal Association and the Planner. The Ledger transports facts
from existing owners; it does not replace or rewrite playback, auxiliary-Activity
results, the canonical Plan, Goal state, static preflight diagnostics, or
`ExecutionOutcomeBundle` evidence.

Exit criteria:

- delivered speech retains exact turn, Goal, Plan, claim, and
  completion-restriction provenance;
- Cognitive Runtime, playback, Trusted Capability Runtime, and execution
  closure append only typed facts they authoritatively observe;
- replay cannot change an immutable event, and terminal Activity entries require
  trusted execution evidence references;
- an SC Communicative Activity scheduled before GA finishes retains UMI
  Responsibility refs and is later bound only through GA-owned canonical Goal identity;
- Goal-bound speech cannot be reused for unrelated Goals or a different Plan;
- scheduled and delivered speech remain distinct, and neither proves Activity
  execution or completion.

### Interpretation and capability grounding

- UMI emits no planning InformationGap or strategy fields and never authors
  bindings; the Planner owns execution-input completeness, source/default choice,
  blocking, gap provenance, and clarification selection. UMI keeps bounded
  unresolved meaning for genuine semantic ambiguity.
- One User Meaning Interpretation transaction: one primary interpretation, then
  accept, delegate genuine consequential unresolved WHAT once to source-based
  Deep UMI, or fail closed. Invalid DTOs receive no same-authority semantic repair.
- Treat non-empty interpretation failure as `interpretation_unavailable`; never
  rewrite it into plausible chat, tool, memory, or motion intent.
- Goal Association is primary-only: one call, at most one semantics-preserving
  repair for a Pydantic-invalid DTO, then trusted closed-reference, provenance,
  cardinality and continuity validation; every UMI Responsibility is conserved
  exactly once across associations and new Goals.
- There is one Planner pass plus at most one need-first library search and
  re-plan; regeneration is reserved for one mechanically malformed DTO; semantic
  rejection and trusted Host rejection are terminal.
- Expand general-ability scenarios rather than phrase-specific routing rules.

Exit criteria:

- no fallback invents an ordinary semantic lane;
- an effectful Goal has an owned executable step, delivered evidence for the
  same Goal, or an explicit clarify/unavailable/refused outcome;
- compound body requests retain ordered exact capabilities;
- missing abilities remain honest terminal outcomes;
- semantic outcome tests enforce logical model-call budgets instead of an exact
  historical prompt sequence.

### Vocal semantics and provider qualification

`chromie.vocal.perform` and `chromie.media.play|pause|resume|seek|stop|volume|status`
have source-qualified provider contracts; real vocal modes and real media remain
target evidence. Vocal, TTS synthesis, playback transport, echo handling,
audible-delivery ordering, and user-level barge-in remain Chromie-owned;
Soridormi is a peer embodied Capability Provider beneath Activity.

- Keep `singing`, `humming`, `recitation`, and other authored vocal performance
  in Vocal even when coordinated with body work; keep playback of existing
  audio in Activity with an exact media-provider capability identity.
- Return exact unavailable outcomes for unsupported modes; never silently
  downgrade one vocal mode to another, and do not let ordinary expressive TTS
  close a singing outcome.

Exit criteria: exact capability identity survives proposal, validation,
authorization, execution, cancellation, and evidence; real singing and physical
audio are claimed only from retained mode-specific target evidence.

### Conditional vocal-hosting review

Do not move TTS, playback, microphone, speaker, or media execution into
Soridormi. Reopen the hosting decision only when retained evidence demonstrates
a concrete blocker the current peer-provider boundary cannot meet: frame-accurate
viseme/body/audio synchronization on a physical robot, measured start skew or
cancel-to-silence latency outside a named budget, platform audio adaptation
leaking into cognitive code, or accelerator/mixer contention that cannot be
solved behind the provider contract. Any such review is a separate architecture
decision that updates the Charter, `AGENTS.md`, capability contracts, Status,
Roadmap, tests, and evidence plan together.

### Structural simplification

The maintained component and failure contracts are
[VoiceAssistant Composition Root](docs/VOICE_ASSISTANT_COMPOSITION_ROOT.md) and
[Runtime Failure Paths](docs/RUNTIME_FAILURE_PATHS.md). Planner prompt
construction lives in `agent/app/planner_prompt.py` and produces one complete
Work DTO with no presentation wording; the Planner owner is split into
model-contract, context, grounding, schema, validation and fallback modules
without a re-export facade. Goal Association is split into contract, schema,
validation and prompt modules while `GoalAssociationResolver` remains the only
GA transaction.

- Decompose the Orchestrator composition root when ownership or independently
  testable boundaries improve; preserve blocking ownership, exception-boundary
  and direct-model-call checks.
- Remove import-time global logging configuration from library modules.
- Keep configuration parsing inside typed settings owners.
- Delete transient implementation plans once their durable contracts have moved
  to canonical architecture or policy documents.

Exit criteria:

- size deltas and ownership rationale are reviewed; no size-only pass condition;
- ownership, exception-boundary and direct-model-call checks remain effective;
- no deleted document has an incoming link;
- every specialized document has a component, operator, or mechanical owner.

### Reproducible verification

- Run repository policy, test ownership, static analysis, configuration,
  runtime structure, documentation, benchmark, unit, and legacy compatibility
  checks from one canonical entry point (`./scripts/run_tests.sh`).
- Pin third-party GitHub Actions by immutable commit SHA.
- Record source identity from Git when available and from a deterministic source
  tree digest for archives.
- Continue rejecting mutable runtime images and model artifacts for publishable
  provenance while allowing clearly labeled local-development aliases.

Exit criteria:

- a clean dependency-complete environment passes `./scripts/run_tests.sh`;
- source archives can produce immutable run metadata without `.git`;
- release provenance contains resolved image and model digests.

## Open evidence track - Physical audio validation

Physical audio remains an evidence task, not a source-code assumption. Retain:

- intelligible microphone-to-ASR utterances in supported languages;
- first audible TTS latency and uninterrupted playback evidence;
- barge-in, stop-talking, and recovery behavior under real devices;
- device identity, sample rate, provider revision, and correlated trace IDs.

Source tests may validate collectors and schemas, but only target runs can close
this track.

## Target-evidence closure track

Use [docs/TARGET_EVIDENCE_CLOSURE.md](docs/TARGET_EVIDENCE_CLOSURE.md) for the
coordinated workflow. Required retained evidence includes:

- current source identity and clean-state declaration;
- profile and provider identity;
- Gateway-to-Core-to-planner contract smoke results;
- simulator or hardware capability receipts;
- failure, cancellation, and recovery evidence;
- benchmark and latency summaries with explicit exclusions.

A run that cannot execute a required target gate must report it as unavailable,
not passed.

## Future phase - Physical pilot preparation

Physical pilot work starts only after simulator behavior, source verification,
and target evidence are current. The pilot must progress through shadow,
dry-run, bounded single-capability, supervised composition, and broader use.
Each widening requires explicit stop/recovery proof and operator rollback.

## Later work

Host Memory supports [hybrid retrieval](docs/MEMORY_EXTRACTION.md#hybrid-retrieval).
The [offline results](HANDOFF.md#retrieval-evidence) support further evaluation.
Keep lexical startup and existing delivery gates in force.

1. Test nearby subjects with absent attributes, conflicting facts, cross-language
   cues and explicit corrections. Measure match, position, fallback and answer
   support separately. A laptop operating system cannot establish laptop count.
   Use independent cases for any future threshold comparison. Hold entry and
   role budgets constant and test multiple insertion orders.
2. Measure the mix of cold starts, in-place edits, queue evictions, listener
   changes and concurrent work on the intended Host. [Incremental retrieval](docs/MEMORY_EXTRACTION.md#incremental-vector-reuse)
   can reuse whole groups after a local edit. Removing the oldest record
   shifts later boundaries. A stable profile prefix can still be reused. Quantify the resulting
   timeout rate and interruption delay before any voice rollout. Keep lexical
   startup and require separate owner approval for wider retention.
3. Qualify authenticated speaker and complete audience changes on real adapters
   before deploying [shared conversations](docs/CONVERSATION_STATE.md#shared-conversations).
   A vehicle provider would also need separate execution permissions, current
   state checks, cancellation, confirmation and observed effects.

Other later work covers local information providers, provider-neutral multi-robot
composition and signed release artifacts once a release target exists.

## Anti-drift review

Before accepting work, ask:

- Does it close the active milestone represented by the current priority and its
  exit criteria, rather than only one visible example?
- Is the behavior owned by Chromie or Soridormi, and is that boundary preserved?
- Is the required evidence level explicit: source, simulator, target, or
  physical pilot?
- Does it preserve one Goal-driven semantic authority and trusted effect
  authorization?
- Does it reduce or clearly bound compatibility and documentation surface?
