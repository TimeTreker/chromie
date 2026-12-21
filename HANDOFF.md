# Chromie Handoff

This file owns the volatile operational snapshot. [STATUS](docs/STATUS.md) owns current
four-axis state/open work; [Checkpoint](DEVELOPMENT_CHECKPOINT.md) owns stable decisions.
Replace current facts; history remains in Git and [CHANGELOG](CHANGELOG.md).


## Current snapshot

The local checkout is `/home/chromie/github/chromie` on
`codex/sc-context-budget-failure-notice`. The pre-delivery base was
`43194eefd`. Resume at the latest SC commit containing this handoff,
`DEVELOPMENT_CHECKPOINT.md` and `docs/STATUS.md` together. The owner
requested this branch checkpoint before the nine-case comparison.
An unrelated training job occupied the RTX 5090 before startup. The
dedicated services remained stopped. Tests and model calls on this
revision were not run. The scores below belong to earlier snapshots.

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
| 36, 57, 186 | Planner `dbfc0ab6` dispatched water before acceptance. Case 36 missed accepted Work. In 186 both interpretations assumed a shift prevented a purchase. Reference Planner `33f2e263` kept the purchase uncertain. Planner `a87f4051` concluded it had not happened. | Authorization, missing Work and unsupported inference remain unresolved. |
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
The current feature keeps the tested storage improvements and ordinary at-turn write path.
Its `branch-canonical.log` records 4,433 main tests, 1,046 subtests and 20 legacy checks.
`concurrent-store.json` records 12 concurrent owner processes and six correctly scoped deletions.

## Resume and verify

Use the retained local fixture on this host. The original `run.sh` is
bound to dirty source on `43194eefd`. The committed-source launcher checks
the delivery revision, clean checkout, frozen cases and separate Soridormi
patch. It starts only the six dedicated services and stops them on exit.
Leave unrelated jobs running. Other tests remain paused.

```bash
set -e
cd /home/chromie/github/chromie
e=.chromie/acceptance/sc-planner-20261220
r=.chromie/acceptance/sc-repair-20261221
u=.chromie/acceptance/sc-order-20261221
n=.chromie/acceptance/sc-nine-20261221
git status --short --branch
git log -1 --oneline -- HANDOFF.md DEVELOPMENT_CHECKPOINT.md docs/STATUS.md
git -C ../soridormi status --short --branch
cat "$n/authority.md" "$n/report.md"
nvidia-smi
cat "$r/authority.md" "$r/report.md"
cat "$u/authority.md" "$u/report.md"
cat "$e/focus21-score.log" "$e/full-score.log" "$e/postflight.log"
```

Only with an idle GPU, run the nine frozen inputs once. Retain any nonzero
runner status and judge every completed case from its own evidence. Match by
scenario ID against `cases.csv` in the same private directory. A focused
result does not change the full score.

```bash
cd /home/chromie/github/chromie
n=.chromie/acceptance/sc-nine-20261221
bash "$n/run-committed.sh" run
cat "$n/gpu-released.log" "$n/nine-verification.log"
python "$n/assessment.py" nine show 1 9 rubric
```
