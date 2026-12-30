# Chromie Current Status

This file owns the four-axis current state and the single ordered open-work list.
Replace current facts; history belongs in Git and [CHANGELOG](../CHANGELOG.md).
The active delivery line remains canonical local verification, narrow current-revision
voice proof, then default target-evidence closure. No release is qualified.
The current focus remains Goal-driven single-authority architecture.


## Current state

| Axis | Current evidence |
| --- | --- |
| Implementation | The [streaming Planner](GOAL_DRIVEN_COGNITIVE_ARCHITECTURE.md#decision-order-within-one-streaming-planner-invocation) considers selected effects, dependencies, alternatives and ordered reports. Interpretation preserves explicit new requests after earlier offers. Goal Association distinguishes cancelled work and bound replies. The Host revokes [attention](SOCIAL_ATTENTION_BEHAVIOR_DOMAIN.md#ending-attention-across-asynchronous-decisions), binds approval to delivered questions and routes explicit denial results to SC. SC owns wording and uses execution receipts for reports. |
| Automatic verification | The canonical suite passed 4,799 main tests, 1,236 subtests, 177 benchmarks and 20 legacy tests with six skips and three warnings. Level A passed 45/45. [Focused tests](../HANDOFF.md#retained-change-and-verification) include stale decisions, delivery, refusal and cancellation. The earlier 6,000 offline workflows predate these changes. |
| Target validation | [Isolated MuJoCo diagnostic](../HANDOFF.md#native-model-and-simulator-preflight) with software playback, 285/285 attempted, 255 automatic and 210 strict passes. All first seven passed. Thirteen hard failures remain. The first was case 48. Virtual microphone passed 7/7 automatically. The verifier still rejects the locally modified provider. Synthetic passed 5/6 attempted before an interpretation error blocked the story for the stop case. A separate synthetic run passed stop and follow-up (2/2). |
| Deployment state | The RTX 5090 profile selects two-slot Basalt 0.7.1 with Gemma 4 12B FP8 and speculative depth 7. The test services are stopped. Provider edits are local. No clean paired qualification, physical microphone, speaker, robot or release claim. |

## Social Cognition migration

The accepted [Charter target](PROJECT_CHARTER.md#social-cognition--accepted-target-2026-09-14)
remains the authority: SC decides whether, when and how to communicate; Planner
selects Capabilities and resolves execution inputs. Ordinary Planner-authored speech,
optional Planner decoration and the former streaming presentation contract are retired.
A fresh addressed turn wakes SC mechanically; UMI requests only non-standing
cognition. Planner is model-selected; Runtime cannot infer activation from task words.
GA output does not author new Goal meaning: Host preserves exact UMI WHAT when
materializing identity-only `new_goals` rows. Goal lifetime is not a UMI output or a no-Goal routing rule.
UMI preserves complete WHAT and cannot author bindings; Planner owns parameter
extraction and contextual provenance.

This describes current intended ownership, not full conformance; see the open work below.

## Component implementation and qualification

| Existing owner | Source state and current proof limit |
| --- | --- |
| [Gateway](COGNITIVE_GATEWAY.md) / continuous interaction | Protective controls and immutable admission exist. Attention Review makes one call and suppresses only confident inactive ambient speech. [Barge-in tests](../tests/test_barge_in_ducking.py) separate temporary ducking, echo recovery and speech interruption. [Simulator scene refresh](../orchestrator/runtime/soridormi_scene_perception.py) updates Situation without model calls. Trusted Situation activation is separate. Physical audio admission, interruption during ongoing Work and real perception need target proof. |
| [Turn lifecycle](COGNITIVE_TURN_LOOP.md) / Cognitive Runtime | Concurrent SC and GA/Work, exact identity, cancellation, prerequisite joins and Evidence re-entry exist. Text admission chronology has mechanical proof. The [shared arbiter tests](../tests/test_resource_arbiter.py) cover conflicting and independent Work. The [coordinator](../orchestrator/runtime/cognitive_runtime.py) still joins role activation, delivery and Work. Review those boundaries where a new capability would require special handling. Foreground responsiveness under contention remains open. |
| [Semantic authorities](SEMANTIC_AUTHORITY.md) / UMI, GA, Planner, Value Judgment, SC | Original wording remains authoritative. [Planner probes](../HANDOFF.md#planner-decision-verification) separate the scope of a request from evidence for an answer or a location. Native coverage remains unqualified. |
| [Agent Skills](AGENT_SKILLS_ARCHITECTURE.md) / Planner and registry | Semantic methods, Capability contracts and need-first library search exist. Frozen references are not independent native-model qualification. |
| [Execution lanes](EXECUTION_LANES_AND_COORDINATION.md) / Trusted Runtime | [Host tests](../tests/test_orchestrator_tts_alignment.py) cover interrupted, mismatched and late playback evidence, reply scope, request replacement and single use. Gateway capture of ASR text cannot establish acoustic onset or audibility. Confirmation, cancellation, coordination, provider truth and safe-idle contracts remain blocking. |
| [Resource acquisition](RESOURCE_ACQUISITION_AND_DELIVERY.md) / current world | [Scene revisions](../tests/test_soridormi_scene_perception.py), [Goal and Work validity checks](../orchestrator/runtime/capability_runtime.py) and provider-owned target resolution exist. These do not establish that a selected object, pose or recipient still matches at execution across a scene change. Mixed-place qualification remains open. Simulator handover does not prove real acquisition. |
| [Inference](../ROADMAP.md#pluggable-inference-runtime) / governance | [Backend admission and receipts](../tests/test_inference_runtime.py) and [remote filtering](../tests/test_remote_inference_disclosure.py) have local checks. [Route classification](../agent/app/settings.py) considers bound endpoints but can miss a standalone external SGLang or Ollama URL used by the [client factory](../agent/app/clients/model_client_factory.py). Equivalent routes lack consistent coverage. This identifies no actual transfer of private data. |
| [Context](MEMORY_EXTRACTION.md#cognitive-projections-and-storage-lifetime) / role and audience | Bounded role views, need-first contracts and [audience filtering before encoding](../tests/test_memory_activation.py) exist. Retrieval equivalence alone does not prove that every role retains the necessary facts, handles a missing attribute honestly or respects a changed audience during an in-flight interaction. |
| [Cognitive architecture](GOAL_DRIVEN_COGNITIVE_ARCHITECTURE.md#decisions-when-the-world-changes) / continuity | Goal continuity, scoped re-entry and time wake exist. [Task persistence](CONVERSATION_STATE.md#privacy-and-durability) defaults off. With it enabled, [restart tests](../tests/test_restart_revalidation.py) cover restoring unfinished responsibilities and clearing stale bindings. [Provider refresh](../orchestrator/runtime/planner_reentry_host.py) can establish current availability. Whether an action took effect before a lost reply remains unproven across restart. |
| [Agent mind and Memory](../agent/README.md) / stable and relational Memory | Stable identity, Stable Mind values and privacy/provenance mechanisms exist. Trusted real-world identity/audience sources and broader live social behavior remain unqualified. |
| [Capability providers](../capabilities/README.md) / Soridormi | Embodied feasibility and safety stay with Soridormi. Simulation perception exists; real camera/person/hardware ingress is incomplete. |
| [Runtime rollout](COGNITIVE_RUNTIME_ROLLOUT.md) / operators | Evidence and fallback machinery remain. |
| [Acceptance](ACCEPTANCE.md) / qualification operators | Frozen cohorts, ability classes and strict failure accounting remain required; local failures cannot be averaged into a release pass. |


## Current open work

The [Roadmap](../ROADMAP.md#social-cognition-migration) owns delivery order.
The [checkpoint](../DEVELOPMENT_CHECKPOINT.md) owns the active Issue and owner decisions.

Native model and isolated simulation checks are authorized. Physical audio
and hardware remain paused.

1. Keep physical work paused. Investigate the bow executed without the
   required music onset in 253 and the unsupported promise to supervise a
   child in 274. Both passed automatic checks. Retain safety, silence,
   refusal, permission and later independent action as controls. Check the
   identity and request at each stage before changing any authority.
2. Keep the failed synthetic story setup as a control. UMI duplicated
   one request over the same span. Preserve rejection of duplicates and
   rerun all seven together before claiming a full synthetic pass.
   Reproduce the [first integrity failure](../HANDOFF.md#native-model-and-simulator-preflight)
   and its counterpart in 124. Preserve the missing-target guard. Review
   five Planner contract failures, three Goal omissions, two timeouts and
   the HTTP 503. No isolated success clears a hard failure.
3. Use the per-case judgments for the other omissions, premature actions,
   memory, unsupported claims and response latency. Preserve the distinction
   between first sound and a useful answer. Keep 2, 4, 7, 11 and 57 as
   repaired controls. Rerun the complete frozen cohort on a newly bound
   revision before any revision-level claim. Qualification stops at the
   first integrity failure.
4. Resolve the paired Soridormi provenance and provider test gap. Retain
   the [local checks](../HANDOFF.md#resume-and-verify), supervised narrow
   voice proof when authorized and default target evidence in order. The
   [inference roadmap](../ROADMAP.md#pluggable-inference-runtime) tracks
   separate engine comparisons.

## Evidence interpretation

The score covers only the frozen inputs, current runtime and simulator.
Weather, model outputs and execution times can vary. A role replay can show
why a decision failed its contract. It cannot establish a live action,
persistent update or physical speech delivery. See [Handoff](../HANDOFF.md)
for the evidence, comparison method and remaining gaps.
