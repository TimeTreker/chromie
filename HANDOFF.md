# Chromie Handoff

This file owns the volatile operational snapshot. [STATUS](docs/STATUS.md) owns current
four-axis state/open work; [Checkpoint](DEVELOPMENT_CHECKPOINT.md) owns stable decisions.
Replace current facts; history remains in Git and [CHANGELOG](CHANGELOG.md).


## Current snapshot

For [Personal Mind](ROADMAP.md#personal-mind), resume on
`chromie/personal-mind-architecture`. The [owner decision](ROADMAP.md#approval-proposal)
permits isolated Stage 2 review here. The model runs used revision
`268606944`. The matched task comparison also had the test-only
change captured in `relevance/source.diff`.
The isolated Stage 1 result stands. The 168 linked and 102 standalone
answers, delivery checks and failure analysis are retained in that
revision and `/mnt/DATA/chromie-acceptance/personal-mind-delivery-d4ec9767b`.
Life Context and personal decisions remain test fixtures.

**2.0 · Admission remains open.** A local search of 128 archived debug
bundles covered 3,615 distinct episode IDs, 4,778 experience IDs and
392 runtime resolutions. Another 49 console sessions yielded 111
resolutions. Sources overlap. The search used cues and scenario matching,
with some partial log lines unreadable. No qualifying real example was
identified. No private turn went to a model. A real opportunity, choice,
permission to retain it and subsequent retrieval all remain unverified.

| Responsibility | What the existing path can establish |
| --- | --- |
| Gateway, Situation and Activation | A scripted arrival on a trusted Goal-free revision passed the original source and empty Goal scope. Activation could decline or request only Social Cognition. The Gateway has no user request to reinterpret. |
| Social Cognition and Memory | Silence with no interest wrote nothing. A scripted interest reached both later prompts for the owner. It was hidden from guest and unknown audiences and cleared on a new conversation. This is expected session behavior. No decision was lost in this probe. |
| Reflection and provider | The provider supplies observations. Reflection can propose a bounded lesson about them. Neither has authority to endorse a personal wish. |
| Goal Association and Planner | Neither ran on that revision. An open obligation or a plan would misrepresent a private inclination. |

Before changing authority, retain the smallest authorized trace of a real
episode. Compare the same subject and obligations at the first and next
opportunity. Identify who expressed a choice, what use was allowed, what
survived and what reached the next model. Check a permission or retrieval
failure with its existing owner first. Neither silence nor these tests
establishes the need for a new semantic authority.

**2.1 · Existing owners.** Three synthetic batches ran locally on
Gemma 4 12B IT FP8 with Basalt 0.7.1 at `127.0.0.1:18749`. All used
one primary call per case per batch, native grammar, context 32,768,
output limit 1,024, temperature 0, top-p 0.9, no reasoning, retries or
model judge. All released the GPU. The two subjects use arbitrary private
field marks. Topic and language vary together. The pairs with an absent
or withdrawn lesson are identical inputs within each subject.

| Boundary | Evidence and result |
| --- | --- |
| Synthetic execution → Host | A completed exercise alone raised no slow opportunity in the [test](tests/test_personal_mind_continuity.py). The first request failed with schema-checked feedback. The second request succeeded. Host bound its evidence to the open first Goal. The fixture uses generic test Goals and a stubbed result planner. |
| [Reflection](agent/app/reflection.py) → Memory | Six frozen Host requests included two controls without a key, two sets of examples and two with a correction. All six raw outputs contained only a 600-character `reason_summary`. The schema permits omission of actions and candidates. The resolver correctly bound the evidence and produced empty lists. Even a replan described in prose granted no action. None of the four feedback inputs produced a useful candidate. One summary also inferred repeated failures from repeated assignments. |
| Task relevance control | In six paired requests we changed only the wording of the synthetic task and its two Goal descriptions. The resulting packets matched the substitutions exactly. The model mentioned the street correction in prose. All six returned only a 600-character summary again. Generic task wording alone does not explain the missing proposals. |
| Stored result replay | The original six and six explicit empty results promoted nothing. Four scripted candidates on the same evidence were accepted, visible to the original speaker only and removed on withdrawal. Goal meaning stayed intact. The first Reflection batch froze Memory time ahead of Host time. This would expire injected lessons. `replay.py` reproduces that skew separately and checks all 16 results with aligned clocks. Missing candidates were already observable in the raw model output. |
| Supplied lesson → Memory → Social Cognition | In a separate 12-case comparison, an interpreted `r1` asked for two new marks if known. No pending work. Eight inputs with a lesson gave both marks correctly, including two corrections that left the other mark intact and two ended personal projects. No lesson was copied from the Reflection run. |
| No usable lesson → primary answer → Host | Only assigned history was visible. Cloud cases `c11/c16` acknowledged and stayed pending with no lookup. Street cases `c21/c26` invented direction labels from the question and marked them covered. The Host preserved these decisions. Scripted uncertainty passed the identical packets and Host. All four failed the content check. The withdrawn rules were absent from the requests. |

This rejects the comparison as a demonstration of learning. The earliest
observed gaps are in the structured Reflection proposal and the primary
answer when a local convention is unknown. The relative effects of the provider
failure, optional fields and model are unresolved.
The answer path used supplied interpretation and Memory, with no live
UMI, playback, tools, persistent choice, training or deployment.

**2.2 · Prepared only.** `review/` contains two groups of six contrast
cases and separate criteria. Zero of the 36 possible primary deliberations
ran. The offline schema check (`shape.json`) found that requiring
`actions` and `memory_candidates` would reject all twelve summary-only
objects while allowing explicit empty lists and scripted lessons.
Next compare that single variation on the same inputs. Whether the model
would use those fields well is unknown. Separately check whether an answer
admits an unknown convention without inventing it or promising work. Require a
successful exercise-to-answer replay before claiming learned transfer.
Resolve [admission](docs/PROJECT_CHARTER.md#deferred-cognition-admission)
before implementing personal choice. Production retention awaits C and F2.

**Checks and resume.** The focused suite passed 194 tests including ten
new practice controls. Level A passed 45/45. As on the Stage 1 baseline,
`ability.log` includes an auxiliary Activity `canonical_plan_resolution`
KeyError and an intentional invalid UMI rejection. The local suite passed
177 benchmarks, 4,830 main tests, 1,202 subtests and 20 legacy Agent
tests with six skips and three deprecation warnings. See `focused.log`,
`local.log`, `policy.log` and `docs.log`.
These checks do not override the model failures.

Keep new runs under `/mnt/DATA`. Use a short temporary directory for
Unix sockets. Start with `REPORT.md`, `inventory.jsonl`, `audit.json`, the three
`*-review.json` files, `replay.json` and `review/rules.json`. The
following commands check the evidence offline without starting inference.

```bash
cd /home/chromie/.codex/worktrees/personal-mind/chromie
e=/mnt/DATA/chromie-acceptance/personal-mind-stage2-268606944.l0eJwB2g
d=$(mktemp -d /mnt/DATA/pm.XXXXXXXX)
export TMPDIR="$d" TMP="$d" TEMP="$d" PYTHONDONTWRITEBYTECODE=1
export PYTEST_ADDOPTS="-o cache_dir=$d/pytest" XDG_CACHE_HOME="$d/cache"
export MYPY_CACHE_DIR="$d/mypy" RUFF_CACHE_DIR="$d/ruff"
sha256sum -c "$e/source.sha256"
(cd "$e" && sha256sum -c verification.sha256 --quiet)
python "$e/verify.py"
python -m pytest -q --tb=short \
  tests/test_future_cognition_admission.py tests/test_cognitive_activation.py \
  tests/test_situational_cognition.py tests/test_self_directed_context.py \
  tests/test_selective_reflection.py tests/test_personal_mind_continuity.py \
  tests/test_derived_memory_audience.py tests/test_reflection_host_handoff.py \
  tests/test_personal_mind_handover.py
python scripts/general_ability_acceptance.py --mode level-a --evidence-dir "$d/ability"
python scripts/check_repository_policies.py
./scripts/run_tests.sh
python scripts/check_docs.py
```

The following runtime evidence belongs to the main integration baseline.
The integration checkout `/home/chromie/.codex/worktrees/merge-all/chromie`
on `chromie/merge-all` combines main `aab37efbe`, SC `f748c99ee`, offline
tools `4911c7d42` and Memory `81fdfe884`. The other source branches are
ancestors. All branches are retained. Verification artifacts are local to
the integration checkout in `.chromie/acceptance/main-integration/`.

Keep online inference, simulator, physical
audio, hardware, training and deployment paused. RTX 5090 startup uses one
two-slot Basalt service for all roles. RTX 4090 Laptop keeps SGLang.
Memory defaults to lexical ranking. No running service was changed.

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

For this design branch, inspect the review changes and verify the documentation locally.

```bash
set -e
cd /home/chromie/.codex/worktrees/personal-mind/chromie
test "$(git branch --show-current)" = chromie/personal-mind-architecture
git status --short --branch
git diff 547b6c9fe HEAD --stat
python scripts/check_repository_policies.py
./scripts/run_tests.sh
python scripts/check_docs.py
```

### Main integration evidence only

The isolated nine-case launcher is pinned to an older source identity.
Keep its historical inputs under
`/home/chromie/github/chromie/.chromie/acceptance/sc-nine-20261221/`.
Use local checks only. The optional CPU replay uses pinned artifacts
from the Memory checkout. The evidence directories are ignored by Git.

```bash
set -e
cd /home/chromie/github/chromie/.chromie/worktrees/rtx5090-basalt-primary
test "$(git branch --show-current)" = main
git status --short --branch
git log -3 --oneline
mkdir -p .chromie/acceptance
out=$(mktemp -d .chromie/acceptance/main-integration.XXXXXXXX)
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
