# Chromie Current Status

This file owns the four-axis current state and the single ordered open-work list.
Replace current facts; history belongs in Git and [CHANGELOG](../CHANGELOG.md).
The active delivery line remains canonical local verification, narrow current-revision
voice proof, then default target-evidence closure. No release is qualified.
The current focus remains Goal-driven single-authority architecture.


## Current state

| Axis | Current evidence |
| --- | --- |
| Implementation | The streaming grammar constrains exact Work. Classifying speech as an external ability remains a model failure. Host joins scoped Planner answers to the source execution and SC playback in [either order](../tests/test_planner_staged_progress.py). [Direct reporting](../tests/test_terminal_evidence_reaches_social_cognition.py) retains the original Need. Host binds formal spoken approval to a completed question and a later admitted reply. Context scopes observations and recall to the turn, speaker and audience. [Optional hybrid retrieval](MEMORY_EXTRACTION.md#hybrid-retrieval) reuses unchanged batches. UMI receives source before background. The streaming Planner sees recent dialogue beside assigned outcomes. SC pairs questions with current receipts. [Offline tools](../scripts/finetuning/README.md) provide opt-in Gemma 4 training and evaluation. |
| Automatic verification | The local gate passed 177 benchmarks, 4,764 main tests, 1,215 subtests and 20 legacy Agent tests with six skips and three warnings. Level A passed 45/45. All 6,000 frozen workflows met offline expectations. See [Planner checks and limits](../HANDOFF.md#planner-decision-verification) and [confirmation verification](../HANDOFF.md#spoken-confirmation-verification). Previously Soridormi passed 212 focused checks. Its full suite had 884 passes, six skips and one Dockerfile assertion failure reproduced on clean `a49a87f`. |
| Target validation | [Native MuJoCo evaluation](../HANDOFF.md#native-result-on-the-retained-source) closed the forecast Goal in both runs. Two of seven focused cases passed review. The aggregate stopped at 11 with active gaze turning. Eight automatic passes yielded six reviewed passes. The other 274 are unknown. [Local CPU retrieval](../HANDOFF.md#retrieval-evidence) measures ranking and cache equivalence only. Earlier Agent `52ab186c6012` passed 15/21 focused cases and 195/285 in isolated simulation. Reference `149a361c79b6` passed 211/285. Hard failures rose from 13 to 20. The [23-request interpretation comparison](ACCELERATOR_LATENCY_EVIDENCE.md#gemma-4-12b-on-basalt-for-primary-interpretation) is separate. |
| Deployment state | The combined source uses one two-slot Basalt service on RTX 5090 and lexical Memory by default. No deployment, training, physical voice proof, default target qualification or release. See the [handoff](../HANDOFF.md#current-snapshot). |

The last full simulator run lost 36 strict passes and gained 20. Ten of the losses
were hard failures. Both the focused and full run preserved the intended
speaker record in all 20 follow-up inputs for 269–272. Case 271 still
overpromised. In 274 both answers declined supervision and both missed
value review. Only the focused answer suggested adult help.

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

1. Reproduce the [safe-idle stop](../HANDOFF.md#native-result-on-the-retained-source)
   with output-only control and concurrent listening attention. Verify
   the prohibited SC act and task lifetime without weakening the stop.
   Keep evidence-bound delivery tests in both orders. For Planner,
   compare ordinary speech with missing abilities and selected actions
   with open help. Preserve UMI and the single Planner decision. Use a
   fresh deployment identity and all 285 scenarios. Review 7, 36, 57 and
   the related controls together.
   Check 15, 20, 43, 75, 89, 99, 106, 132 and 134 in the same run.
   Preserve hard stops and keep all unrun cases unknown.
2. Retain UMI planning omissions in 68 and 113, missed review in 282
   and grouping in 271–272 as controls for the untested order change.
   Focused runs acted before acceptance in 36 and 57. [Fixed outputs](../HANDOFF.md#planner-decision-verification)
   still admit the premature action in 57 and the omission in 36.
   Neither exercised formal confirmation. Compare accepted and undelivered offers,
   direct requests, refusal and withdrawal. Revalidate the target and
   recipient against a control with only unrelated scene changes. Check
   actual effects and missing supervision review in 274. Preserve independent confirmation,
   safety and privacy boundaries. Cases 82–83 stopped attention but the
   spoken explanation contradicted the action.
   When broader testing resumes, verify the six incompatible timing outcomes,
   including valid multi-provider Work, and trace method eligibility from
   the verified acquisition through the actual Planner input. Only four
   of 36 lost cases had Evidence re-entry. Keep provider restrictions in
   force and distinguish ordinary communication from missing abilities.
3. Keep personal facts scoped to their speaker and acknowledgements within
   the recorded facts. In 271 the acknowledgement included a guest. In 182
   the initial reply reversed the speaker. Keep dated withdrawals and
   consecutive corrections as controls. Measure answer support on nearby
   subjects with missing attributes. Before any voice rollout, measure
   timeout and interruption during cold lookup, eviction and speaker changes.
   Multi-person use needs verified identities and a complete audience.
4. Review all 20 hard failures including validation, Goal omission, response
   truncation, speech delivery and synchronized start failures. Retain the
   order of local checks, supervised voice proof and default target evidence.
   The [inference roadmap](../ROADMAP.md#pluggable-inference-runtime)
   tracks separate engine comparisons.

## Evidence interpretation

The score covers only the frozen inputs, current runtime and simulator.
Weather, model outputs and execution times can vary. A role replay can show
why a decision failed its contract. It cannot establish a live action,
persistent update or physical speech delivery. See [Handoff](../HANDOFF.md)
for the evidence, comparison method and remaining gaps.
