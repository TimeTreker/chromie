# Chromie Handoff

This file owns the volatile operational snapshot. [STATUS](docs/STATUS.md) owns current
four-axis state/open work; [Checkpoint](DEVELOPMENT_CHECKPOINT.md) owns stable decisions.
Replace current facts; history remains in Git and [CHANGELOG](CHANGELOG.md).


## Current snapshot

Use `/home/chromie/.codex/worktrees/context-memory/chromie` on
`chromie/context-memory`. The pre-delivery baseline is `43194eefd` from
`origin/codex/sc-context-budget-failure-notice`. Until committed, resume from
the local edits here. After delivery use the latest commit containing this
handoff, the checkpoint and status together. The original checkout at
`/home/chromie/github/chromie` had 142 modified or untracked paths when the
branch was created. They are excluded from the feature diff.

The owner authorized local development and tests only. No live model, vehicle,
simulator, microphone, speaker or robot was used. The existing startup profile
(Basalt primary UMI, SGLang downstream on RTX 5090) was left untouched. The
new admission tests use synthetic clocks and sources. Agent doubles capture the
serialized requests. No finding below measures what a deployed model said.

Local evidence stays under `.chromie/acceptance/context-memory/` in this worktree.

| Path | What it establishes |
| --- | --- |
| `reproduced.log` | Ten failures against the unchanged baseline with the new probes, 51 passes and seven passing subtests. |
| `ledger-before.log` | Four additional audience variants reproduced prior speech replay after the first Memory repair. All four previously included the old wording or claims in both requests. |
| `focused.log` | 516 tests and 70 subtests passed, five skipped, two FastAPI deprecation warnings. Includes the four ledger variants, stale activation, malformed readers, snapshot overflow, role budgets and profile controls. |
| `overlay.log` | A temporary copy combining the source edits with the development checkout passed 563 tests and 99 subtests, with five skips and two warnings. The temporary conflict resolutions are outside the feature diff. |
| `skips.log`, `xgrammar.log` | Host Python lacks XGrammar. All five skipped decoder tests passed separately with the cached `chromie-sglang` image `ab5368ff1306`, CPU only and offline. The image reported 61 unregistered asyncio marks during collection. All five selected tests are synchronous. |
| `level-a-final/summary.json` | Level A passed 45/45. This is offline contract coverage. |
| `harness_check.py`, `harness-4.json`, `harness-87.json`, `additional.log` | Both hash seeds yielded the same 96 cues and results. Checked all 4,096 pairs of allowed and current subsets of six people and 1,200 JSON budget comparisons. The documented example ran. Routed text read once and exposed the same sample to Runtime at 500 ms, omitting 501 ms and future samples. |
| `local.log`, `local-initial.log` | An intermediate policy check rejected a broad exception. An earlier full run had two failing subtests. An availability test double rejected the optional `current_text` argument before checking dry-run behavior. Narrowed adapter error handling and updated that double without changing its assertions. |
| `canonical.log`, `final.log`, `static-final.log` | The full local gate passed 176 benchmark tests, 4,498 main tests, 1,168 subtests and 20 legacy Agent tests. Five skipped in Host Python. FastAPI and aiohttp emitted three deprecation warnings. Policy, ownership, Ruff and mypy also passed after the last test-double update. |

### Reproduced workflows and repair boundaries

| Probe and handoff | Observed before repair | Required and verified locally |
| --- | --- | --- |
| Normalized input → Conversation State → admission snapshot → UMI | History correctly contained only “ambient music”. The Host activated from that history for a new “cabin” turn, so a music preference led UMI. | Host supplies pending words as a read-only cue. Cabin comes first. Attention sees prior history, then admission publishes “cabin” once. |
| Trusted subjects and terms → Memory ranking → role projection | 24 term matches beat the exact subject's fixed bonus. In a separate probe 16 Planner notes crowded the relevant seat preference out of 12 slots. | Sort first by subject overlap. Reserve each represented role's best relevant match before filling the window. UMI receives the preference and Planner retains the leading note. |
| Typed update → Host speaker binding → store → later read | The Host picked the first of two speakers. A separate same-key update replaced another person's value and joined their provenance. | Ambiguous writes produce zero records. The two subjects retain independent values and source IDs after one correction. |
| Trusted event → Situation → audience filter | Missing audience inherited the previous listener. A separate 17-person input lost the last visitor during truncation. | Require the event's own complete audience. Empty and over-limit audiences unlock no restricted record. |
| Observation → activation → SC request → Host validation | For absent, guest and mixed audiences the activation request excluded the owner's fact. SC inherited the nested session and included it. An owner-only control included it in both. | Rebuild both requests from one filtered selection. Only the owner-only control sees the fact. Recheck the source revision across asynchronous calls and before applying the result. |
| Playback receipt → ledger → activation and SC | The ledger correctly retained prior words, but the Host sent unscoped words and claims with delivery state. | Send speech status, Activity IDs and Situation signatures only. Host still checks the full original ledger at delivery. |

These failures occurred at Host capture, selection and request construction.
The synthetic probes do not establish a model defect or a live safety fix.
Protective controls, confirmation, Work authorization and role prompts are unchanged.
[Integration limits and next checks](docs/STATUS.md#current-open-work) remain open.

The trial merge required seven source conflict resolutions. For review, the
local evidence directory holds the three tested files under `merge-review/`,
with source hashes in `merge-manifest.json`. These are snapshots of a temporary
integration. Compare the hashes before using them to review a later merge.

| File | How the trial preserved both sides |
| --- | --- |
| `orchestrator/runtime/conversation_state.py` | Kept the versioned correction targets and filtered history. Required a unique speaker and used pending words only during activation. |
| `orchestrator/runtime/memory.py` | Preserved the withdrawal check alongside disclosure-scoped replacement and ID validation. |
| `shared/chromie_contracts/memory.py` | Added only authorized correction history to each entry before counting its full serialized length. |

A dry three-way comparison also found overlapping edits in the changelog and
three delivery documents. Reconcile their current facts at integration time.
No combined branch has been qualified.

## Retained evidence

Earlier records below refer to the respective evaluation checkouts. The
[primary inference comparison](docs/ACCELERATOR_LATENCY_EVIDENCE.md#gemma-4-12b-on-basalt-for-primary-interpretation)
and `.chromie/acceptance/sc-basalt-working-delivery-20261209/` belong to earlier
SC work. The following inference artifacts are relative to
`/home/chromie/github/chromie/.chromie/worktrees/pluggable-inference-runtime/.chromie/acceptance/pluggable-inference/`.

| Retained capture | Observed boundary |
| --- | --- |
| `before.json`, `after.json` and the two probe scripts | Ollama 0.32.14, CPU, `qwen3.5:4b` manifest `2a654d98e6fba55d452b7043684e9b57a947e393bbffa62485a7aac05ee4eefd`. Exact structured, assembled streaming and UMI results matched, including the UMI request hash. The first control used a 240 s UMI timeout and expired. The paired captures use 900 s. |
| `sglang-overlap.json`, `sglang-cancel.json` | RTX 5090, existing SGLang image `sha256:ab5368ff1306a55fa694d8b88173ddb23dad56c2e615d41d7068675f65c524dd`, Gemma 4 12B revision `707f0a3b8a3c7ad586ed01e27eafbad8a27dd0f7` with FP8. Two running requests were observed by the engine. A separate interrupted request had one output delta and unknown backend stop, its survivor completed and a 5 ms request timed out. The isolated profile used a 4096 context and shared the GPU. |
| `final-abilities/summary.json`, `delivery-runtime-regression.log` | General Ability Level A 45/45 and focused runtime, SGLang and UMI 108/108 plus 239 subtests. |
| `sglang-workflow/summary.json`, `sglang-workflow-8192/summary.json` | The first instance allowed only 1656 input tokens and rejected a frozen 1674-token prompt. On the 8192-context instance the same UMI input reached the model. The next Goal Association request diverged from the frozen branch. Workflow verdict was `uncovered_replay_branch`. |
| `sglang-final-contract.json` | The maintained probe returned distinct schema-valid green and blue outputs, each with ordered events and a completed receipt. One call used streaming. |
| `primary-control.json`, `primary-candidate.json`, `primary-adjudication.json` | SGLang on the shared RTX 5090. All 23 frozen primary UMI model inputs and raw outputs matched. Schema and Host each passed 23/23; both versions passed the semantic oracle 11/23. The 12 existing failures include missing responsibilities, meaning details and unresolved references. |
| `health-registry-before.json`, `health-registry-after.json` | With a wildcard binding, the Planner executed the registry model while health initially reported the legacy tag. Health now reads the resolved client. |
| `sglang-repeat-a/summary.json`, `sglang-repeat-b/summary.json` | The same request digest and model artifact were measured twice on the same shared GPU. UMI call wall time was 13.01 s and 12.67 s. Both runs reached the same uncovered Goal Association replay branch. These two workflow replays measured one deployment. |
| `../native-engines/full-gate-after-strata.log`, `../native-engines/abilities/summary.json` | The revised runtime passed the complete local gate, including 176 benchmark, 4,461 main and 20 legacy tests, with 5 skipped and 1,168 subtests passed. General Ability Level A passed 45/45. |
| `../native-engines/basalt-gemma-contract.json`, `../native-engines/basalt-gemma-generation.json`, `../native-engines/basalt-gemma-engine.log` | Official Basalt v0.7.1, Gemma 4 12B text FP8 pack `21a5db46db60e5c0c4a7bdaf6963ecc3d5f7b5cf3507b02fa18a567307125b25`. The engine placed 11.1 GiB on CUDA and 1.9 GiB in RAM. Plain generation returned 43 for 17 + 26. A single-value schema forced violet against a prompt asking for orange. Concurrent structured and streamed calls completed with distinct validated outputs. |
| `../native-engines/basalt-gemma-cohort.json`, `../native-engines/basalt-gemma-adjudication.json` | The frozen 23-case primary UMI workload returned 23 Schema and Host passes, 12 frozen-oracle passes and 3.34 s median request time. Basalt and the previous SGLang Gemma screen use different FP8 preparation paths. |

The neighboring `.chromie/acceptance/native-engines/` directory holds the
pinned package identities in `qwen-workload.json` and the input-only cohort
runner and offline scorer in `cohort.py` and `adjudicate.py`. All 23 primary
requests use the same order, context (8192), output budget (512) and oracle.
Strata Control 0.1.76 used the standard engine built for SM120 from its pinned
0.1.73 source tree at `781d7d55abe30e99eb9394a8601f68536cf99f6c`.
`strata-qwen-adjudication.json` records 23 Schema and Host passes in each of
two runs, 14 and 15 frozen-oracle passes, and median elapsed times of 4.41 and
4.36 s. The first profile buffered structured responses and checked the object
envelope. Chromie checked the full request Schema before accepting the result.
With the optional `jsonschema` 4.26.0 installed, the native server also
rejected an unsatisfiable Schema (HTTP 502, explicit root validation failure
in `strata-strict-unsatisfiable.json`). The two full runs with this server
validator enabled each passed 23 Schema, 23 Host and 15 semantic checks, with
4.41 s and 4.19 s median request times (`strata-strict-adjudication.json`).
`basalt-qwen-contract.json` and `basalt-qwen-oneslot-engine.log` retain the
shared GPU failure. After weights were placed, 1.95 GiB was free and the Q8
decode allocation failed. The two probes produced resource-exhausted receipts
with zero output. In the subsequent GPU window, 31,454 MiB was available at
launch. The same Basalt package and single-slot profile loaded successfully.
Its engine reported 8,067 MiB free when ready. After a native Schema warmup,
two frozen runs passed Schema and Host 23/23 and frozen-oracle checks 6/23 each. The
raw outputs matched on all 23 cases, with median elapsed times of 0.951 s
and 0.945 s. The six Basalt frozen-oracle passes also passed both Strata rounds.
Basalt used less elapsed time on every paired request in both rounds. GPU
availability, quantization and CPU offload differ between these deployments.

The local `basalt-frozen-20261209-1guKiP/` directory under `native-engines/`
contains the 23-row comparison in `per-case.md`, all 138 scored transactions
with timings and receipt IDs in `per-case.csv`, and full adjudications in
`six-runs.json`. All six rounds match on source, oracle, case order and
submitted request hashes. The Basalt container exited after round B.
The SGLang 0.5.19 deployment made two Qwen startup attempts. The 8 GiB
CPU-offload profile failed in GemmaRMSNorm during checkpoint loading with
a CPU/CUDA device mismatch. The GPU-resident profile exhausted memory during
NVFP4 block-scale preparation. The dedicated container startup logs are
`chromie-sglang-qwen-accept-startup.log` and
`chromie-sglang-qwen-resident-startup.log`. Newer releases include the
[upstream offload fix](https://github.com/sgl-project/sglang/pull/44139).
The official SGLang 1.0.0 image index and weight revision are retained in
`sglang-1.0-registry.json` and `sglang-model-identity.json`. With 8 GiB CPU
offload, SGLang 1.0 loaded the Qwen weights. The automatic MoE backend failed
at its first forward pass on this GPU. The explicit Marlin backend compiled
its SM120 kernels at startup. Two cold requests reached their 240 s deadline
with zero output (`sglang-qwen-cold-contract.json`). After native warmup, both
the structured and streamed calls completed with validated outputs
(`sglang-qwen-contract.json`). The warm deployment used the same request budget.
In a separate overlap probe the native metric reached two running requests,
and both returned their complete 72-word schema values. The streamed reply
contained 83 ordered output events (`sglang-qwen-overlap.json`).

`qwen-deployments.json` binds the four Strata and SGLang runs to identical ordered request
hashes. SGLang passed Schema and Host checks on all 23 cases both times. It
passed 5 and 7 frozen-oracle cases, with median request times of 60.52 s and
61.00 s. Strata passed the same 15 frozen-oracle cases in both runs. Comparing
the first runs, 10 cases passed only on Strata. Comparing the second runs,
9 passed only on Strata and 1 only on SGLang. The timings include each
deployment's quantization, grammar handling and CPU/GPU placement.
`start_sglang_release_ready.sh` retains the engine launch configuration.

| Real Strata failure path | Evidence and repaired behavior |
| --- | --- |
| Request runtime | A valid object Schema required a 64-character field with one output token. The request was dispatched to the pinned Strata model. An invalid nested Schema previously reached the backend and now terminates locally as `invalid_schema`. |
| Strata HTTP API | For the one-token request, buffered HTTP 502 and HTTP 200 SSE both carried `structured_output_failed` with `finish_reason=length`. A valid array-root Schema produced HTTP 400 with an explicit capability restriction. |
| Chat adapter and receipt | The buffered truncation originally appeared as `http_error` and the stream as `failed`. The adapter now preserves `output_truncated` in both, and returns `unsupported_capability` for the array. Every probe emitted zero output events. No role consumed a partial result. See `strata-full-before.json` and `strata-full-after.json`. |

### Earlier everyday evaluations

The reference feature was `adf1c0a9d` on `codex/sc-context-budget-failure-notice`
in `/home/chromie/github/chromie`. The retained main comparison is `55f5587d4`.
The latest rejected experiment used Gemma 4 12B revision
`707f0a3b8a3c7ad586ed01e27eafbad8a27dd0f7` and all 28 original budgets.
The original Agent image was restored and the six test services stopped.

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
That feature kept the tested storage improvements and ordinary at-turn write path.
Its `branch-canonical.log` records 4,433 main tests, 1,046 subtests and 20 legacy checks.
`concurrent-store.json` records 12 concurrent owner processes and six correctly scoped deletions.

## Resume and verify

Use the repository test environment with its pinned dependencies. Keep these
commands local while online and physical verification are paused.

```bash
set -e
cd /home/chromie/.codex/worktrees/context-memory/chromie
test "$(git branch --show-current)" = chromie/context-memory
git status --short --branch
git diff --check
probe=.chromie/acceptance/context-memory/harness_check.py
if test -f "$probe"
then
  PYTHONPATH=. python "$probe"
fi
python -m pytest -q tests/test_situational_cognition.py tests/test_memory_activation.py \
  tests/test_cognitive_gateway_modules.py tests/test_cognitive_gateway_regressions.py \
  tests/test_cognitive_gateway_reflex.py tests/test_conversation_state.py \
  tests/test_durable_profile_memory.py tests/test_social_cognition.py \
  tests/test_soridormi_scene_perception.py tests/test_interaction_ledger.py \
  tests/test_cognitive_runtime_orchestrator.py
python scripts/general_ability_acceptance.py --mode level-a --evidence-dir .chromie/acceptance/context-memory/level-a-resume
python scripts/check_repository_policies.py
./scripts/run_tests.sh
python scripts/check_docs.py
```

To repeat the separate synchronous decoder checks with the same local image,
run this from the checkout root. The process has no network, GPU or model server.

```bash
set -e
mounts=()
for path in agent shared orchestrator benchmarks tests config capabilities tts asr
do
  mounts+=(-v "$PWD/$path:/source/$path:ro")
done
docker run --rm --pull=never --network none --runtime=runc --cap-drop ALL \
  --security-opt no-new-privileges -e NVIDIA_VISIBLE_DEVICES=void -e CUDA_VISIBLE_DEVICES= \
  -e PYTHONDONTWRITEBYTECODE=1 -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
  -w /source --entrypoint python3 "${mounts[@]}" ab5368ff1306 \
  -m pytest -p no:cacheprovider -q -rs \
  tests/test_social_cognition.py::test_xgrammar_preserves_fresh_ids_after_hexadecimal_prefixes
```
