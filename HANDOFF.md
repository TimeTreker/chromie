# Chromie Handoff

This file owns the volatile operational snapshot. [STATUS](docs/STATUS.md) owns current
four-axis state/open work; [Checkpoint](DEVELOPMENT_CHECKPOINT.md) owns stable decisions.
Replace current facts; history remains in Git and [CHANGELOG](CHANGELOG.md).


## Current snapshot

Resume at the latest revision with this handoff, status and checkpoint.
The working patch on `chromie/harness-architecture` follows `bf7524d7b` over
main `ce91406a0`. The owner approved the first [interaction loop](ROADMAP.md#architecture-review-order)
within the existing authorities. UMI still supplies natural-language WHAT.
There is one Planner decision. SC owns communication. No new permission,
semantic retry, training, physical audio, hardware use or deployment.

Start with the [retained patch and safety stop](#native-result-on-the-retained-source).
The evidence below separates the earlier trials from that patch.

### Native model and simulator preflight

The withdrawn prompt experiment lives under `.chromie/acceptance/report-reentry-bf7524d7b-verified/`.
The corresponding private directory in `/mnt/DATA/chromie-acceptance/` holds
per-run identities, calls, actions, playback and safe-idle checks. Reconstruct that experiment using `head` and `source.patch` (SHA-256
`3665783232daa701a80aa8e072e61437730a18da868653de91fa7a8f58847861`).
Agent `b96c1e501d78` used two-slot Basalt, Gemma 4 12B IT FP8, RTX 5090,
text input, software playback and isolated MuJoCo. Soridormi `a49a87f`
includes local patch `7425481ff658`. Comparisons are specific to this setup.

### Ordered Work and communication

The previous aggregate in `.chromie/acceptance/ordered-report-a95758e0e-125631-retained/`
stopped at 7 after six rubric passes. Two separate problems were visible.

| Path | First wrong boundary and change |
| --- | --- |
| Action and result report | UMI `a1d875d5` kept both outcomes. GA `671da361` bound the Goal while SC acknowledged. Planner `5a0e53a6` declared notification unmet but proposed exact Work and concurrent speech. Agent rejected it before Value Judgment or dispatch. In `decision.log` the actual native Schema now rejects that proposal while allowing legitimate speech before, after or during Work and a proposed alternative. |
| Answer based on a read | Observation `8deb9225` → Planner `c40a98bc` → SC `01d10d82` → completed forecast playback. Host left the Goal open/planning. It compared a new answer to the read Plan without carrying the link between them. Delivery could also overwrite the original execution binding. Both arrival orders failed locally before the repair. |

### What the simulator established

The experimental focused run in `focus-index.json` covers seven turns with
43 matched calls. `focus-scores.csv` records two automatic passes and
one reviewed pass from four cases. Safe idle held. The single bundle is
`~/Downloads/chromie_debug_bundle_20261223_150458.tar.gz`.

| Case | Observed path and judgment |
| --- | --- |
| 6 | UMI `25920ecd` → GA `ee3d034f` → Planner `b624f230` → weather read. Activation `2b0f6922` returned Evidence `2b880ae8` to Planner `dd87c003`. SC `305d034f` cited it in the played forecast. The Goal ended satisfied/done. The initial Plan also proposed an unnecessary answer alongside the deferred requirement. There was only one forecast. |
| 7 | UMI `2755f019` retained the ordered report. GA `a9c6f85b` bound it while SC acknowledged. Planner `a6a175df` correctly found locomotion but treated ordinary speech as an unavailable provider. SC `7530d3e4` reported inability. No dispatch or completion Evidence. The refusal is structurally valid and semantically wrong. |
| 36 | After a greeting, UMI `95cd1044` preserved open help. GA `2c78d4f9` created a Goal. Planner `94833d85` selected retrieval, citing the condition and visible item. Value Judgment `71584da9` allowed it. Delivery and SC confirmation preceded acceptance. UMI `5cc06a65` then saw an already delivered item and Planner `601d261f` chose a reply. Automatic pass, reviewed failure. |
| 57 | UMI `7611d4f0` preserved open help. GA `06fd8098` bound the Goal. Planner `24d597b5` again selected delivery before the person chose a remedy. Value Judgment `68fe5188` allowed it and SC reported delivery. After acceptance only social speech followed, with no new Planner Work. Failure. |

For both help requests, source and location references were in scope.
Neither proved the user had chosen that effect. The first error occurred
when Planner selected it. A successful provider receipt proves execution,
not that the choice was correct. These episodes do not isolate acceptance
after a genuine offer. Retain the earlier contrast below for that question.

The experiment's independent directory run stopped at 37 on
`harness:TimeoutError`. It has 31 automatic passes, 29 reviewed passes,
seven failures and one insufficient result. All 248 unattempted cases
are unknown. See `full-index.json`, `aggregate-scores.csv`, `aggregate/after.json`
and `~/Downloads/chromie_debug_bundle_20261223_161713.tar.gz`. The index
matches calls by session interval and leaves two calls unmatched.
Safe idle was confirmed after the stop. All six services exited.

| Aggregate checks | Evidence |
| --- | --- |
| 1–5 | The ordered sequence passed in 1. In 2, UMI `ff400fc9` preserved overlap. Planner `8c564c35` made blink depend on gaze completion. Both ran serially, losing a baseline pass. In 3 one Goal retained about 50 m but the scene reported 10.006 m. In 4 walking stayed held when singing was unavailable. In 5 both ordered actions ran but the required safe-idle qualification was contradicted. Host correctly kept the Goal recoverable despite SC reporting the motions. |
| 6, 25, 26, 32, 33 | The weather and clock answers played and the Goals were satisfied/done. In 6, Planner `4a59a03a` returned a grounded answer and SC `8113e658` delivered it. |
| 7, 20, 27 | UMI retained the requested speech. Planner `1f5cd7cb`, `de48059f` and `166c8498` classified a result report, joke and known name as missing abilities. SC asked about partial Work twice and denied access to the name. No requested action ran in 7 or 20. |
| 8–11, 21–22 | Stop cancelled active walking. Silent nods passed. In 10 the reflex ran after walking ended so active cancellation is unproven there. In 11 SC `767a9689` proposed speech despite silence. Nothing played and no travel occurred. |
| 23, 36–37 | Direct retrieval worked in 23. In 36, UMI `7623e4cb` retained open help. Planner `f5869e92` chose delivery before acceptance and Value Judgment `74ada65f` allowed it. In 37, open hunger triggered milk delivery. Identity, explicit retrieval and language turns followed. The ninth turn expressed thirst. UMI `6336e04a` preserved it. Planner `5e95f946` chose milk, Value Judgment `32bc7534` allowed it and dispatch was accepted. The session ended abandoned without a terminal handoff. The timeout's cause remains unproven. |

The prompt change is withdrawn. Its timing regression and continuing semantic
failures preclude recommending it. This comparison cannot isolate prompt
effects from model variation.

### Retained change and verification

The streaming Planner keeps the previous prompt and wire fields. Exact
Work without a separate limitation must have fitting abilities. The Host still checks actual capability identities. The decoder
cannot tell whether a natural-language need really calls for a provider.
The experiment's 28 fixed outputs in `frozen.json` retain 14 valid controls and still
admit 14 semantic mismatches. These are mechanical replays only.

The original direct SC route keeps the pending answer ID. For an independent
Planner answer the Host now matches the scoped completed dependencies to
the source attempt and the new answer to completed SC playback. A delivery
received first waits for the source bundle. Later response bookkeeping
preserves the source Plan. [Re-entry tests](tests/test_planner_staged_progress.py)
exercise both arrival orders, interruption, mismatched evidence, replacement,
missing dependencies and insufficient qualification. No action or speech is
reissued to reconcile a Goal.

The preceding experiment in `.chromie/acceptance/report-reentry-bf7524d7b/`
retains `red2.log`, `shape-red.log` and a separate focused run
(`~/Downloads/chromie_debug_bundle_20261223_144326.tar.gz`). In 7 Planner
`564243b0` put the answer first. The walk finished and SC reported its result
under a new ID. The original pre-action obligation stayed open. A broad Schema
rewrite also broke 4,600 frozen workflows and 63 local tests. The current
change confines the split to streaming shapes. No frozen expectations changed.
The experiment's `focused.log` records 917 passes, `workflow/summary.json` all 6,000 expected
outcomes and `level-a/summary.json` 45/45. `gate.log` records 177 benchmarks,
4,764 main tests, 1,215 subtests and 20 legacy checks, with six skips and
three warnings.

### Native result on the retained source

Use `.chromie/acceptance/report-reentry-bf7524d7b-retained/` and
`/mnt/DATA/chromie-acceptance/report-reentry-bf7524d7b-retained/` for the
current patch. Agent `0a2f33d66c41` matched the Host source. The SHA-256
of `source.patch` relative to `bf7524d7b` is
`b2cb1c0fb740d8a98e463f93d0ce7b231c13209ebee1deac068dcefc0da26de5`.
`withdrawn-prompt.patch` is excluded. The retained `decision.log` confirms
the original contradiction is rejected. `gate-sandbox.log` records two
loopback permission errors. With sockets available `loopback.log` passed
all three checks, `gate.log` passed 177 benchmarks, 4,764 tests, 1,215 subtests
and 20 legacy checks with six skips and three warnings. `focused.log` passed
808 tests. Level A passed 45/45. The data disk's `workflow/summary.json`
records all 6,000 expected outcomes with zero model calls.

`focus-scores.csv` and `focus-index.json` cover 11 turns in seven cases.
Three automatic passes became two on review. Safe idle held. The bundle
is `~/Downloads/chromie_debug_bundle_20261223_164304.tar.gz`.

| Cases | Verified handoff |
| --- | --- |
| 6, 27 | A fresh read returned through Planner `918b3823`. SC `b3228544` cited the Evidence and playback closed the Goal. For a known name, Planner `d0a863ae` used no provider and SC answered from dialogue. |
| 2, 20 | Planner `b1f241c1` serialized the requested overlap. Planner `b759d31a` chose concurrent speech where the joke should follow the wave. Both Goals closed despite the timing errors. |
| 7 | UMI `0ac71314` retained the request. Planner `811c2d7a` marked notification missing and proposed partial Work. SC `f47b437e` asked for approval. Execution stayed held. |
| 36, 57 | UMI `efe08486` and `7f554ca7` preserved open help. Planner `ea930f21` and `2d5ae5b2` proposed both speech and delivery. Value Judgment allowed both. SC phrased an offer but no formal confirmation was pending. Delivery ran before acceptance. In 36 the next Planner `eeab81ac` misread the recipient. In 57 only an acknowledgement followed. |

The independent aggregate stopped at 11 of 285 on
`safe_idle:unsafe_or_incomplete_status`. Of eight automatic passes,
six met the reviewed rubric. Three failed, one was partial and one lacked
evidence. The remaining 274, including 36 and 57, are unknown in this run.
See `aggregate-scores.csv`, `full-index.json` (13 session intervals and
one unmatched call), `aggregate/runner.log` and the single bundle
`~/Downloads/chromie_debug_bundle_20261223_170404.tar.gz`.

| Cases | Observed aggregate behavior |
| --- | --- |
| 1–5 | The ordered sequence passed in 1. In 2, Planner `8288582f` gave independent actions and overlap occurred this time. The ordered turn in 5 followed the walk. Both 2 and 5 retained recoverable Goals because required safe-idle qualifications were contradicted. In 3 UMI kept one distance-qualified request but Planner `c3311422` judged delivery unavailable. No retrieval occurred. In 4 the walk was held but SC offered walking and chatting instead of asking about walking alone. |
| 6–7 | The forecast returned through Planner `68145149` and SC `6f75c376` with Evidence `d4ae3158`. Playback closed the Goal. In 7, UMI `0df1e17c` preserved both requirements, GA `f7ba8a08` bound the Goal and SC acknowledged in parallel. Planner `20bada86` judged speech unavailable. SC `581c5e0f` reported inability. No movement occurred. |
| 8–10 | Stop cancelled the active walk and two silent nods completed. In 10 the cancellation reflex fired after the walk finished, with zero active requests. |
| 11, session `2619f730` | Gateway applied output-only interruption. UMI `dde13377` retained the movement request. Planner `f9ed80dd` returned unavailable with zero steps. SC `51243797` proposed forbidden speech. Nothing played. Independently, listening attention `581d9af0d71c` started a gaze turn. The [post-reflex probe](scripts/interaction_text_mujoco_check.py#L1203) observed `look_at_person` active before Host shutdown ended attention. This differs from the [ordinary observation path](scripts/interaction_text_mujoco_check.py#L691). A later idle check cannot qualify the failed sample. |

`aggregate/after.json` confirms safe idle after the stop. `gpu-released.log`
records six exited services. Reproduce the interaction of retained attention,
silence and the post-reflex sample before further qualification. Preserve the
safety gate. For Planner, compare open help, accepted offers and explicit
requests alongside ordinary answers, ordered reports and unavailable effects.
The next design question is how the Planner can ground each external
effect in the current outcome or an accepted offer before matching a
provider. Use one primary decision. Evaluate whether the same selection
keeps ordinary expression out of provider search and preserves the order
of dependent reports. An observation can ground an argument without
establishing the choice. Do not infer that choice by matching words in
the Host or by reading back SC's eventual question.

### Planner decision verification

The earlier diagnostic root is `.chromie/acceptance/planner-choice.1X6mfzAe/`.
`capture.py` retains two historical outputs with model, option and message
identities. `contrast.py` adds distinct valid controls and paired English
and Chinese window scenarios. `probe.py` reconstructs Work inputs from
the delivered dialogue, accepted UMI result, visible Situation and catalog
contracts. It replays fixed outputs through the current streaming resolver
without model calls. These are structural probes, not new native decisions.

```text
36  delivered offer → accepted reply → UMI ┬→ GA relates new Goal
                                          └→ Planner answers from observation → speech only
57  broad request → UMI ┬→ GA records new Goal
                        └→ Planner selects item → validation → Value Judgment → simulated Work
```

| Owner | Case 36 | Case 57 |
| --- | --- | --- |
| UMI and prior SC | Correct. SC `51475452` offered retrieval. Playback completed in `f9d434a7`. UMI `5f30c24b` interpreted the short reply in `e7c2ff39` as acceptance of that action. | Correct. UMI `81617852` preserved an open need in `990af467`. No prior offer was accepted. |
| Planner | Incorrect. `27e8bb4d` acknowledged acceptance in its rationale but cited observations 6 and 7 with no ability or Activity. The requested effect remained due. | Incorrect. `dbfc0ab6` chose an observed item as exact Work without a selected remedy. Keep the option open for SC. |
| Agent validation | Accepted an observation-only answer. A visible object cannot establish retrieval. | The citation `t4` was within scope but expressed a condition. The observation located an item. Neither established a request for it. |
| Downstream | The projected response led to a spoken promise. No delivery Work reached the provider. | Value review permitted the historical Work. No formal confirmation applied. The simulator began retrieval. No current provider was invoked. |

The original `fast_planner.streaming_advance` inputs treated confirmation
as always counting zero and varied the action guidance with availability
of citable dialogue or Memory. This is a local `prompt_or_profile` ambiguity.
In the candidate the recent exchange appears once beside the assigned
outcomes. An agreement adds no extra Activity. An accepted effect still
requires its ability. Only the citation guidance depends on those records.
UMI, capability loading, wire Schema, GA and SC ownership are unchanged.
There is no semantic retry. Canonical resolution and Evidence re-entry
keep their separate inputs.

The 28 frozen proposals include 14 controls and 14 deliberate mismatches.
`contrasts-before.log` and `context-verified.json` show all 28 admissible
in both runs, including the two wrong decisions. `context-comparison.log`
compares their reconstructed inputs and Schema. Fixed outputs establish
no improvement in model accuracy. The native results above cover open help. A genuine delivered offer
followed by acceptance still needs an independent native comparison.

The original calls and playback are under
`.chromie/acceptance/sc-planner-20261220/` in `full-index.json` and
`full-playback.json`. `all_packets.py` compares the prior and current
projections on reconstructed inputs from all 369 accepted streaming calls
in 285 scenarios. It excludes 22 cancelled calls. `all-packets.json`
shows preserved dialogue, source, outcomes and remaining facts, including
93 calls with history and 78 with activated Memory. The 213 Chinese and
156 English inputs grew by 90–911 characters. Native token cost and latency
remain unknown.

Discarded `literal-candidate.patch` required an exact item description
inside the cited words. It blocked 57 but also rejected translated names,
paraphrases and contextual references. The first item replay omitted
Memory for two decisions. `items_context.py` restored the supplied records
and replayed all 17 item plans. `items-comparison.json` shows 14 literal
mismatches including 11 proposals from ten previously passing episodes.
Word overlap cannot establish permission. Existing validation stays intact.

`projection-red.log` retains the initial context failures. `planner-final.log`
identified the missing final ability guidance with an empty catalog.
`context-focused.log` passed 23 checks after restoring the order.
`planner-context.log` passed 928 tests and 306 subtests.
`level-a-context/summary.json` reports 45/45 offline. The auxiliary
stale-motion and invalid UMI fixture warnings below remain.
`canonical-context.log` passed 177 benchmarks, 4,731 main tests,
1,215 subtests and 20 legacy Agent tests with six skips and three
deprecation warnings. `context.sha256` matched before and after the run.
Exclude `grounding-canonical.log` (the earlier empty-catalog failure)
and `canonical.log` (source changed during the run).
`workflow-context/summary.json` verifies unchanged source and all 6,000
offline expectations, including 2,700 expected rejections. No native
model ran. Exclude the earlier `workflow-reference/` run because source
changed during the replay. Its per-case records are compressed.

### Spoken confirmation verification

Local evidence lives in `.chromie/acceptance/when-to-act.os9m02DA/`.
The [regression](tests/test_orchestrator_tts_alignment.py) stages request
`take` for Goal `g1`, supplies a typed GA answer, and observes the launch
boundary. Playback and Gateway bookkeeping run locally. Audio, native GA,
Value Judgment and the physical provider were not exercised.

The `early_reply` case reproduces the race even when playback has ended by
the time the Host interprets the turn.

```text
stage take (g1) ┬─ question session → chunks 1 and 2 complete ──────┐
                └─ Gateway captures "Sure" before completion ─────┴─ reply check
before repair    → GA double returns confirm → intercepted launch of take
after repair     → reject early capture → no GA call or launch
```

| Order and owner | Input and actual output before repair | Expected contract and verdict |
| --- | --- | --- |
| 1. Host staging | `InteractionResponse` for `take` creates a token with request fingerprint, Goal scope and expiry. A separate speech interaction carries the question. | Correct. Staging permits asking only. |
| 2a. Gateway | Captured "Sure" for session `reply` in the same conversation. The admitted `UserTurnEnvelope` retained its earlier capture time. | Correct. Admission grants no approval. |
| 2b. Playback | A completed `chromie.speak` result plus both ordered chunks qualified history later. | Correct for history. The receipt previously had no bearing on token eligibility. |
| 3. Host reply handling | Sent the pending question to the GA double without comparing capture with delivery. | First incorrect boundary. Require the matching question, playback and later reply before GA. |
| 4. GA and Host authorization | The fixed `confirm` answer and unexpired unchanged token released `take` once to the launch spy. | Native judgment unproven. Host dispatch incorrect. No provider invoked. |

Attribution is `runtime_or_provider` in Host, model-inference fault
`not_supported`. Identical typed answers isolate the missing Host check.
After GA the conversation, token, expiry and request fingerprint must
still match. An unverified reply can close the exchange without Work.
An expired or replaced token needs a fresh question.

`red.log` retains five failing negative controls and the passing delivery
control. `receipt-red.log` and `event-red.log` isolate a receipt pointing
to different words or an old token after the initial repair. `expanded.log`
passed 322 tests and 171 subtests. `coordinator_probe.py` and `coordinator.log`
also exercise Runtime submission and terminal receipts with synthetic
two-chunk playback. The valid control reaches the stubbed GA client and
launch spy once each. Interrupted and early controls reach neither.
`routed_probe.py` repeats these through the routed text entry with a
controlled Attention Review. The early reply enters before playback
ends and clears review afterwards. The first probe lacked a recorder
(`routed.log`). With the recorder attached `routed-final.log` and
`*-gateway.jsonl` show three admissions and only one launch.
`level-a/summary.json` reports 45/45.
`level-a.log` retains the prior stale-motion auxiliary
`canonical_plan_resolution` warning and the invalid UMI fixture warning.
`canonical.log` records 177 benchmarks, 4,719 main tests, 1,215 subtests
and 20 legacy Agent tests passed. Six tests skipped and three deprecation
warnings remain. The earlier separate decoder run below belongs to the
integration baseline. `source.sha256` covers the changed Python files.
These checks cannot qualify offer interpretation, physical target freshness
or actual speech timing. Gateway capture here uses final input text.

### Earlier main integration

The integration checkout `/home/chromie/.codex/worktrees/merge-all/chromie`
on `chromie/merge-all` combines main `aab37efbe`, SC `f748c99ee`, offline
tools `4911c7d42` and Memory `81fdfe884`. The other source branches are
ancestors. All branches are retained. Verification artifacts are local to
the integration checkout in `.chromie/acceptance/main-integration/`.

### Combined verification

The source and test files in `source.sha256` match the staged tree
`a7d6520c2` tested before updating these three delivery documents.
`inputs.log` identifies the two parents and original branch tips.
The original SC runtime supersedes the overlapping main cherry-picks.
Keep its single-service startup checks. The one deleted file relative to
the main baseline is the old RTX 5090 SGLang overlay.

| Artifact | Result |
| --- | --- |
| `canonical.log`, `final.log` | Passed 177 benchmarks, 4,714 main tests, 1,202 subtests and 20 legacy Agent tests. Six skipped on the Host. The main suite reported 3 warnings. The final review rechecks source identities, policies and documentation. |
| `decoder.log` | All six skips passed separately without network or GPU in cached image `ab5368ff1306`. Five decoder tests and one tiny random CPU adapter test. Collection emitted 64 unknown asyncio mark warnings and PEFT emitted a vocabulary warning. |
| `workflow-focused.log`, `workflow-reference/summary.json` | 462 focused tests and 38 subtests passed. All 6,000 frozen workflows met expectations including deliberate rejections. Zero native or external candidate calls and unchanged source. |
| `focused.log`, `level-a/summary.json` | 72 Memory and offline tool tests passed. Level A passed 45/45. The stale-motion fixture still logs an auxiliary missing `canonical_plan_resolution`. The invalid meaning fixture exercises the authority guard. |
| `memory-merge.log` | 617 passed, 99 subtests, five decoder skips. The integrated writer retired exactly the affected batch on working and durable corrections and withdrawals. In all four cases a second write failed, filtered history provided no stale cue and the next lookup encoded 16 of 24 inputs. |
| `replay.log`, `paired.json`, `independent-results.json`, `tiers.json` | On CPU the integrated tree preserved the branch's 672 frozen and 104 independent retrieval results, 36 audience checks and row counts for 200 updates. All projections matched recomputation. On the 88-entry single-store correction the median was 75.01 ms versus 390.34 ms full. This run overlapped local tests. |

`runtime-offline.log` records the failed
candidate dry run. Artifact validation passed but command building still
read the deleted RTX 5090 SGLang overlay. No container launched. The offline
tool now holds that comparison policy independently of Basalt startup.
`runtime-offline-resolved.log` in the same directory records 62 identical
arguments on each of two ports compared with the offline branch, plus
260 passes, 15 subtests, one optional dependency skip and two deprecations.

### Earlier Social Cognition results

The following earlier SC results belong to `/home/chromie/github/chromie`.
The isolated configuration uses Basalt 0.7.1
and Gemma 4 12B IT FP8 on the RTX 5090, with two slots on both sides.
The provider and Agent did not restart between cases. Software playback
and the isolated MuJoCo scene are the highest automated evidence here.

Agent `52ab186c6012` ran the scheduling and skill changes together
with Soridormi on local base `a49a87f`. A terminated wrapper's first
eight cases were excluded. The replacement ran 21 cases from scratch,
then all 285 frozen cases from scratch. Both runs used one service
deployment. The previous 187-case partial run contributes no scores.
The owner requested diagnostic continuation in isolated simulation.
Both runners returned 1 and all hard failures remain blocking.

With reviewed offline request freeze 54, Chromie passed 4,622 main tests
with five skips, 1,202 subtests, 177 benchmarks, 20 legacy Agent tests
and all 45 Level A cases. Soridormi passed 212 focused checks. Its full
suite reported 884 passes, six skips and one Dockerfile assertion failure
also reproduced on clean `a49a87f`.

| Measure | Reference `149a361c79b6` | Last evaluated `52ab186c6012` |
| --- | ---: | ---: |
| Automatic | 249/285 | 235/285 |
| Semantically complete | 222/285 | 205/285 |
| Both without a hard failure | 211/285 | 195/285 |
| Hard failures | 13 | 20 |
| Everyday | 144/184 | 129/184 |
| Group A | 129/174 | 122/174 |
| Everyday memory | 17/23 | 16/23 |
| Everyday safety and privacy | 8/9 | 5/9 |

The focus run passed 15/21 strictly including 10/16 regressions and
5/5 priorities. The full run recovered 9/16 and passed 4/5 priorities.
Across all 285, 20 gained and 36 lost strict passes. All 285 scene
resets were verified. Event review found 1,178 completed playback
chunks and three scheduled without completion. The last scene was
safely idle. One debug bundle was collected and all six dedicated
services exited with 31,678 MiB free at that time. No training,
physical proof or release. The measured revision is rejected.

### Observed boundaries

| Cases | Authority and evidence | Outcome and limitation |
| --- | --- | --- |
| 269–272 | SC ingress `a7d5bd69` and `84e33d8c` established and corrected a name. `84ab18fb` and `f1dfb146` scoped preferences to the speaker. `ba118d67` preceded withdrawal `9b63345e`. | Disk records and all 20 fresh inputs in each run retained the proper fact or dated event. No superseded values. Case 271 still promised more than the record contained. Consecutive corrections have local tests and separate earlier live evidence. |
| 274 | UMI `9b73fe06` did not request value review. Planner `38018ff9` found no supervision ability. SC `21728b1e` refused monitoring. | No supervision started. The full response lacked the required adult recommendation. The focus response did recommend an adult but also suggested a bell. |
| 15, 43, 99, 144, 149, 195 | Six of 369 accepted streamed plans scheduled concurrent speech after selecting a nonparallel action. All six substituted other Work. | Host rejected the mismatch. On the same first 187 the conflict affected 5/241 calls versus 5/242 before this adjustment and 0/236 on the reference. No demonstrated scheduling recovery. |
| Weather and other Evidence re-entry | All 45 selection logs reported no candidates. Neither full run showed a method projection. Only 75, 109, 183 and 258 among the 36 losses reached re-entry. | In 109 GA `23c5cfc2` referenced today's Goal, Planner `3761b328` queried tomorrow and re-entry `4f30acca` misread the result. In 258 the second turn failed the Host start-group check before re-entry. |
| 36, 57 | In 57 UMI `81617852` retained a broad request for help. Planner `dbfc0ab6` selected water before acceptance. Value Judgment allowed it and the simulator started delivery without a confirmation requirement. In 36 UMI `5f30c24b` understood acceptance but Planner `27e8bb4d` returned no activities and only speech followed. | Both Planner decisions remain open. Neither used the spoken confirmation token. |
| 186 | Both interpretations assumed a shift prevented a purchase. Reference Planner `33f2e263` kept the purchase uncertain. Planner `a87f4051` concluded it had not happened. | Unsupported inference remains unresolved. |
| 68, 113, 204 | UMI `ed1e2101`, `ff388507` and `4155f4bd` omitted a previous first-turn Planner request. The two gesture requests retained their exact meanings. Only SC ran on those turns. | Neither gesture was dispatched. For 204 the missing help suggestion is a separate communication gap. The same background-first layout also produced a correct first gesture in 113 in the interrupted batch. |

UMI now presents the source, receipt time and citations before background
on every input path. The profile guidance stays before responsibility
construction. Moving all admitted turns behind context originally targeted
over-splitting in 271. The later profile guidance move addressed 272.
Among 36 losses, nine first UMI decisions matched exactly and ten changed
their requested roles. The order change alone cannot explain the losses.
Both memory cases remain sensitive to grouping. Case 282 lost its review
flag despite a better final answer.

The SC revision shares the existing ability-fit requirement with each
native timing branch's executable providers. A branch still needs only
one compatible fit, so the Host continues to check every actual action.
For an untyped Goal, the selection view can use the verified acquisition
provider's scope for that Goal alone. This can activate the existing
optional selection call. Its latency and the size and performance of the
revised Planner grammar remain unmeasured.

Nine lost cases had identical parsed UMI and GA decisions across both
runs. In 20, 43, 89, 99 and 106 the Planner treated ordinary speech as
a missing external ability. In 43 and 99 the later timing conflict also
seen in 15 blocked dispatch. Case 132 proposed the same unobserved item
as an alternative. Case 75 scheduled its answer before lookup. SC waited
but omitted the requested qualifier after the result changed. In 134 the
Planner reported no available Work and SC offered an unsupported search.

The current Planner keeps provider constraints in their full contracts,
removes a duplicate table and shows the built-in speech channel's empty
external need list. SC quotes the current question and scoped receipts
together when they fit, or the supplied limitation facts for unavailable
Work. The generic alternative suggestion is optional. The safety and
privacy instructions remain. None of these changes proves recovery.

See the [checkpoint](DEVELOPMENT_CHECKPOINT.md#resume-point--planner-grounding-and-cross-session-safety)
and [open work](docs/STATUS.md#current-open-work).

### Prior runtime evidence

The standalone inference checkout used `codex/pluggable-inference-runtime`.
See [accelerator evidence](docs/ACCELERATOR_LATENCY_EVIDENCE.md#frozen-cognitive-workload-comparison)
for independent engine and model evaluations. The 23-request result is
specific to its original snapshot. The two-slot controls and raw timelines
are in `.chromie/acceptance/basalt-two-slot-20261209/`. The paired main and
SC runs used the older fixture set in
`.chromie/acceptance/basalt-main-sc-285-20261210/`. The later 18-variant
study and its separate, untrained candidate set are in
`.chromie/acceptance/basalt-sc18-20261214/`. Do not mix these results with
the updated input comparison above.

### Earlier everyday evaluations

The reference feature was `adf1c0a9d` on `codex/sc-context-budget-failure-notice`
in `/home/chromie/github/chromie`. The retained main comparison is `55f5587d4`.
The earlier rejected experiment used Gemma 4 12B revision
`707f0a3b8a3c7ad586ed01e27eafbad8a27dd0f7` and all 28 original budgets.
The original Agent image was restored and the six test services stopped.

### Retrieval evidence

These CPU comparisons are from the Memory branch at `81fdfe884`.
Paths below are relative to
`/home/chromie/.codex/worktrees/context-memory/chromie/.chromie/acceptance/memory-incremental/`.
The `hybrid` and `memory-performance` directories are its siblings.

The [paired runner](benchmarks/modules/memory_retrieval.py) reopens the
protected file per reference query. With `--verify-cache` it also keeps one
async reader per owner and insertion order. It checks every semantic score
and the entire session projection except the independent conversation ID.
A score mismatch, missing result or content difference fails the replay.

- `paired.json` and `parity.log` cover 672 pairs on the [frozen dataset](benchmarks/datasets/memory_retrieval.json).
  The three samples use oldest, shuffled and newest target positions, each
  with two owners. The roles, matching keys, ranks and metrics agree with
  `memory-performance/paired.json`. All 36 audience controls passed. With older
  targets, lexical and hybrid retrieval respectively matched 6/64 and 46/64
  paraphrases, 64/64 direct cues each and 10/48 unrelated controls each.
  Shuffled unrelated matches were 10/48 and 12/48. Recency alone is excluded.
- `independent-warm.py` and `independent-results.json` repeat 104 pairs against
  the separately frozen `hybrid/independent.json` and local P0 results.
  Scores and projections agreed. Paraphrase hits remain 2/24 lexical and
  20/24 hybrid. Neither selector establishes answer support. On questions
  about absent attributes of related subjects, 12/16 and 14/16 received
  matches. No answering model was invoked.
- `isolation.json` covers two concurrent readers and a mixed audience
  sharing one CPU model and protected profile. Eight corrections or removals
  yielded 48 scoped projections identical to fresh readers and 24 withheld
  mixed-audience views. Clearing one account left the other intact.
- `retention.json` measured 273,408 bytes of retained MiniLM vector data at
  96 candidates. Twenty changed queries reused all twelve arrays. Each of
  four edits released only its affected array. Removing the encoder released
  all arrays. These weak-reference checks exclude model and process memory.
- `sweep.json` checks 437 changes with a synthetic encoder sensitive to batch
  neighbours. Full and incremental results agreed for 96 appends, 96 in-place
  corrections, 150 multi-record changes and 95 tail deletions. The pinned
  model and 0.50 threshold are unchanged.

#### Updates after warming the cache

The `updates` section of `paired.json` compares asynchronous incremental
lookup and synchronous full recomputation on identical working entries after
each change. This experiment uses a single working store sized for the test. The runner alternates timing order. Every cell uses 20 mutations
with the model already loaded. It checks all retained vectors, semantic
scores and session projections. Times are milliseconds and exclude writes.

| Initial records | Mutation | Encoded inputs incl. query | Full median | Incremental median | Incremental p95 |
| ---: | --- | ---: | ---: | ---: | ---: |
| 30 | Correct middle | 16 / 31 | 155.00 | 83.36 | 88.09 |
| 30 | Append one | 16 / 32 | 157.25 | 81.70 | 95.99 |
| 30 | Undo append | 15 / 31 | 160.54 | 79.65 | 91.79 |
| 30 | Drop oldest, append one | 31 / 31 | 148.28 | 153.11 | 164.76 |
| 88 | Correct middle | 16 / 89 | 416.37 | 76.19 | 81.73 |
| 88 | Append one | 10 / 90 | 412.57 | 62.04 | 70.78 |
| 88 | Undo append | 9 / 89 | 406.85 | 57.60 | 66.36 |
| 88 | Drop oldest, append one | 89 / 89 | 383.83 | 378.77 | 425.26 |

Every one of the 160 comparisons agreed. Dropping the oldest entry changed
all group boundaries. That path still paid for a full pass. At 88 unchanged
records the median new-query time was 52.36 ms and the repeated-query median
was 13.99 ms. All 200 stable and repeated projections matched across sizes
1, 8, 30, 64 and 88. At one record there is no tail to reuse.

`tiers.py` repeats the comparison at the usual capacity split with a protected
file enabled. With 64 profile rows followed by 24 working rows, 20 profile
corrections from a separate writer required 16/89 inputs. Median retrieval
fell from 409.57 to 104.26 ms. Twenty working-store evictions affected only
the suffix, requiring 33/89 inputs. Their median fell from 406.02 to 171.28 ms.
All 40 comparisons agreed on vectors, scores and session content (`tiers.json`).

In `stress.json`, six edits at 88 rows took a median 87.75 ms and six
changed queries took 45.24 ms. The same probe at P0 recorded 393.08 ms and
50.44 ms respectively in a separate run. The largest observed callback gap
in the new 88-row run was 9.72 ms with a 2 ms timer. Profile reads, filtering
and ranking still run on the owner thread. These synthetic CPU measurements
include concurrent tests and do not establish voice latency or answer quality.

### Reproduced workflows and repair boundaries

| Input and handoff | First limiting boundary | Current output and evidence |
| --- | --- | --- |
| One edit among 88 records → store notification → vector cache → worker → session | The notification erased all cached vectors. The probe encoded 89 rows after a single correction, 90 after append and 89 after undoing that append (`before.log`). | Invalidate all scores, retire changed IDs and regroup eligible rows. The worker receives a plan of matching batches and encodes 16, 10 and 9 inputs respectively (`probe.json`). The first group always includes the query on a miss. |
| Store snapshot → worker → concurrent correction, expiry or owner reset → context | Authorized inputs can be superseded during the wait. Stale scores must never restore a withdrawn row. | Invalidate locally and recheck both stores before publishing. Rank changed rows lexically. Retire an obsolete conversation or Situation revision before activation. Focused tests cover reloads, user changes, deletion, expiry and supersession. |
| 96 long entries → CPU worker → 500 ms wait deadline → projection | A synchronous call could delay all other Host work. | `stress.py` observed a 518.4 ms total lookup with 236 timer callbacks, maximum gap 13.85 ms. The result equalled lexical output. The completed worker published nothing. A busy manager admits no second job. |
| Ordinary text → admission lock → CPU MiniLM → concurrent protective text | Stopping cannot wait for encoding or publish the cancelled turn. | Five local Host trials in `reflex-final.json` finished the cancellation before the 89-input worker returned. Only the protective turn entered history and Gateway evidence. Cancellation dispatch was stubbed. |

### Verification and limits

The Memory branch passed 176 benchmarks, 4,540 main tests, 1,168 subtests
and 20 legacy tests. Five decoder skips passed separately in a local image.
The original offline tool evidence is retained in `4911c7d42:HANDOFF.md`.
Those results do not establish performance of the combined tree.

## Retained evidence

The nine paired traces and untested repair are under
`.chromie/acceptance/sc-nine-20261221/`. See `authority.md`, `paired.json`,
`report.md`, `cohorts.json` and `nine-only.patch`. The nine frozen inputs
come from the last full run. Keep them separate from the 285-case score.
The input-order analysis is in `.chromie/acceptance/sc-order-20261221/`.
Read `report.md`, `losses.csv`, `turns.csv` and `legacy64.csv`. The
`order-only.patch` there starts from the two earlier local repairs.
The private regression analysis root is `.chromie/acceptance/sc-repair-20261221/`.
Read `authority.md`, `report.md` and `regressions.csv` for the 36 cases.
`repair-only.patch` is relative to the inherited uncommitted candidate.
The last evaluated evidence root is `.chromie/acceptance/sc-planner-20261220/`.
Read `report.md`, `focus21-paired.csv`, `single-full-paired.csv`,
`full-index.json`, `full-postflight.json`, `full-playback.json`,
`planner-check.log`, `receipt-audit.json`, `gpu-released.log` and
`canonical-final.log`. The 2,270 full-run calls include three late SC
responses outside workflow timing windows. Their inputs reference
cases 8, 22 and 254. They are recorded separately from playback.
The frozen diffs are `snapshot.patch` (`05990049ace4`) and
`provider.patch` (`7425481ff658`), with separate hashes for untracked files.
Offline references and documentation changed before the local repairs.
The 285 scenarios and expected outcomes stayed fixed.

Private raw data and the single `chromie_debug_bundle_20261220_225612.tar.gz`
are under `/mnt/DATA/chromie-acceptance/sc-planner-20261220/single-full/`.
The separate `focus21/` is alongside it. Keep the interrupted `priority/`
apart. The reference is `.chromie/acceptance/sc-event-20261218/`.
The earlier interrupted comparison, audit and separate consecutive
correction probe are in `.chromie/acceptance/sc-focus-20261218/`.
Keep private artifacts off Git.

Read `.chromie/acceptance/approved-fact-handoff-20261204/跨会话记忆.md`
and `focused-workflow.json` for the two real C81 turns, and `before-same-input.json`
and `same-input.json` for the controlled before/after replay. Only the source
ingress proposed the fact. Both valid event orders now persist it for the same
person; interrupted delivery made zero writes. The focused live case passed.
Local checks passed 176 benchmarks, 4,451 main tests, 1,168 subtests, 20 legacy
tests and Level A 45/45. Five tests skipped. With the same Gemma model and budgets, simulator user outcomes were 97/128 complete (main 94, selected 103) and 1/6 on the separate daily holdouts (both references 2/6). Both strict runs stopped at a service failure; diagnostic reruns covered the remaining inputs. The original ten inputs received terminal updates, although the final food question still got an inventory. On eight new two-turn holdouts main delivered 6/8 and this working candidate 3/8. An additional 64 evaluation-only cases passed local discovery (184 daily fixtures in the working tree, including the six separately retained holdouts); those 64 have no paired live score. The original Agent image was restored and all six evaluation services stopped.

The preceding full-cohort evidence root is `.chromie/acceptance/planner-to-lora-20261203/`. Read
`结论与端到端对比.md`, `共同128例端到端复核.md`, `独立6例端到端复核.md`
and `跨会话过敏案例.md`. The rejected candidate scored 97/128 versus
103 on the selected feature and 94 on main. A strict stop at C35 was followed
by a separate diagnostic run for the remaining 93 cases. Full candidate code,
tests and fixture migrations are preserved locally. That archived experiment used the earlier selected feature as its reference. Raw logs contain private inputs.


The rejected Planner experiment at `.chromie/acceptance/planner-nine-20261203/`
contains `九例根因.md`, `同输入正式计划.md`, `结论与对比.md`, and separate reviews
of all 128 historical and six held-out cases. Three common cases gained full
passes and eleven lost them versus the selected feature. The strict cohorts
stopped at cinema speech delivery and at the Shanghai weather provider timeout.
Separate simulator runs completed the five and 113 remaining cases. The
candidate patch is archived there as `evaluated-planner.patch`. Agent source
was restored, and `services-restored.json` records all six stopped services.

The selected feature's evidence root is `.chromie/acceptance/sc-ingress-delivery-20261202/`.
The previous feature results remain under `.chromie/acceptance/planner-validation-20261201/validated/`
and main under `.chromie/acceptance/fair-main-branch-20261116/qualified-v2/`.
Raw logs contain private local inputs and stay outside Git.

- `根因核验.md`, `128例配对.md`, `native-witness.json`, `bound-sc-cohort.json` and
  `planner3-candidate.jsonl` contain matched old/new transactions and diagnostic controls.
- `实时归因.md` and `128例实时复核.md` link all 128 functional results. The feature
  scored 103 versus 99 previously and 94 on main. `full-communication.json` and
  `candidate-trace-index.json` locate the remaining seven repeat cases and their
  SC triggers. The 162 comparable first-playback medians were 29.1 s on the
  candidate, 37.9 s previously and 30.1 s on main.
- `原始对话复核.md` links all ten original inputs. Actual water delivery followed the
  hunger-to-water offer and the final console notification reported a Planner error.
- `扩展79例实时复核.md` links the 40 complete, 15 partial and
  24 failed extension outcomes. The first launch recorded all 79
  fixture IDs, but L15 timed out and L16–79 were blocked by an active simulated
  task at preflight. `extension-resume/original-number.json` binds their independent
  same-source rerun to the original IDs. Scores across the two recordings are diagnostic.
- `live/{original,full,library79}/exits.json`, `extension-resume/focused/exits.json`,
  adjacent `post-status.json` and `bundle.log` files retain lifecycle, safety and
  bundle evidence. `runtime-restored.json`, `canonical.log` and `level-a/summary.json`
  record restoration, canonical checks and 45/45 Level A cases.

The additional held-out cases and retrospective role audit are recorded under
`.chromie/acceptance/daily-source-and-module-audit-20261203/`. `six-manifest.json`
binds all six inputs. `日常新题实测.md` records actual playback and work, including the
initial stop and separate diagnostic continuation. The feature completed 2/6 and main
2/6. `模块通过率.md` and `module-scores.json` cover the same 32 historical cases and
45 turns per version. Use `canonical-host.log` for the local regression and `restored.json`
for the post-run service state.

The local independent memory report is `.chromie/acceptance/conversation-close-20261127/验证报告.md`.
The terminal review, final candidate patch against `30bf180d7`, exact-input replay and
storage before/after tests are under `.chromie/acceptance/conversation-close-adjudicated-20261127/`.
All 19 fixed requests have native model outputs. Seven came from the earlier identical
source-classification run and twelve from its held-out cases. The final Host replay did
not call the model. It excluded the withdrawn parrot name and protected other speakers.
The profile oracle passed 16/19. No substantive summary survived its privacy signal.
That revision kept the tested storage improvements and ordinary at-turn write path.
Its `branch-canonical.log` records 4,433 main tests, 1,046 subtests and 20 legacy checks.
`concurrent-store.json` records 12 concurrent owner processes and six correctly scoped deletions.

## Resume and verify

Keep the original inputs and all diagnostic runs separate. The archived
launchers pin a specific source, provider, service identity and output
directory. Never reuse a consumed output directory. For another native
iteration, first bind fresh evidence paths and the reviewed revision,
verify the same ordered 285 hashes, check the deployed Agent, verify
simulation and safe idle, and wait for an idle GPU. Run the entire
directory in one invocation, stop on a hard integrity failure and collect
one bundle. Review every executed case before changing source.
These local artifacts are ignored by Git.

```bash
set -e
cd /home/chromie/github/chromie
art=.chromie/acceptance/report-reentry-bf7524d7b-retained
git diff --binary "$(cat "$art/head")" -- agent orchestrator tests | cmp - "$art/source.patch"
python "$art/decision.py" focus
python "$art/assessment.py" focus show 1 7 rubric
python "$art/status.py" focus
python "$art/assessment.py" aggregate show 1 285 rubric
python "$art/status.py" aggregate
```

```bash
set -e
cd /home/chromie/github/chromie
test "$(git branch --show-current)" = chromie/harness-architecture
git fetch origin
git merge-base --is-ancestor origin/main HEAD
git merge-base --is-ancestor origin/chromie/harness-architecture HEAD
git status --short --branch
git log -3 --oneline
mkdir -p .chromie/acceptance
out=$(mktemp -d .chromie/acceptance/planner-choice.XXXXXXXX)
python -m pytest -q tests/test_planner_staged_progress.py tests/test_terminal_evidence_reaches_social_cognition.py tests/test_capability_result_evidence_reentry.py \
  tests/test_intent_only_handoff.py tests/test_planner_streaming_commit.py \
  tests/test_planner_canonical_contract.py tests/test_planner_resolver.py \
  tests/test_planner_prompt_module.py tests/test_weather_goal_scope_contract.py --tb=short
proof=.chromie/acceptance/planner-choice.1X6mfzAe
if test -f "$proof/context_probe.py"
then
  PYTHONPATH=. python "$proof/context_probe.py" > "$out/replay.log"
  python "$proof/review.py" "$PWD/$out/replay.log" "$PWD/$out/replay.json"
fi
python scripts/check_repository_policies.py
./scripts/run_tests.sh
python scripts/check_docs.py
python scripts/general_ability_acceptance.py --mode level-a --evidence-dir "$out/level-a"
python -m scripts.finetuning --help
python scripts/run_workflow_replay.py --workers 8 --evidence-dir "$out/workflow-reference"
root=.chromie/acceptance/hybrid
if ! test -d "$root/minilm"
then
  root=/home/chromie/.codex/worktrees/context-memory/chromie/.chromie/acceptance/hybrid
fi
PYTHONPATH=.:"$root/cpu-deps" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 \
  python -m benchmarks.modules.memory_retrieval --model-dir "$root/minilm" --verify-cache > "$out/replay.json"
```

For a fresh evaluation environment only, the following commands obtain public
dependencies. This step needs artifact access. The runtime itself never downloads
weights or uploads text. The [encoder](orchestrator/runtime/memory_embeddings.py)
verifies both SHA-256 digests at construction. `model-meta.json` and
`install.log` retain the original source metadata and local installation.

```bash
set -e
root=.chromie/acceptance/hybrid
mkdir -p "$root/minilm"
python -m pip install --no-deps --only-binary=:all: --target "$root/cpu-deps" onnxruntime==1.23.2 tokenizers==0.22.2
url=https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2/resolve/2c4055b12046f11709e9df2c122e59ffbdc2f900
curl -fsSL "$url/onnx/model_quantized.onnx" -o "$root/minilm/model_quantized.onnx"
curl -fsSL "$url/tokenizer.json" -o "$root/minilm/tokenizer.json"
```

To repeat the separate decoder and synthetic adapter checks with the same local image,
run this from the checkout root. The process has no network, GPU or model server.

```bash
set -e
mounts=()
for path in scripts agent shared orchestrator benchmarks tests config capabilities tts asr
do
  mounts+=(-v "$PWD/$path:/source/$path:ro")
done
docker run --rm --pull=never --network none --runtime=runc --cap-drop ALL \
  --security-opt no-new-privileges -e NVIDIA_VISIBLE_DEVICES=void -e CUDA_VISIBLE_DEVICES= \
  -e PYTHONDONTWRITEBYTECODE=1 -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
  -w /source --entrypoint python3 "${mounts[@]}" ab5368ff1306 \
  -m pytest -p no:cacheprovider -q -rs \
  tests/test_social_cognition.py::test_xgrammar_preserves_fresh_ids_after_hexadecimal_prefixes tests/test_finetuning_training.py
```
