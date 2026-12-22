# Chromie Benchmark Suite

This directory contains evaluation infrastructure, not production behavior policy.
Thinking remains in the LLM. Benchmark code may discover scenarios, validate
contracts and provenance, aggregate evidence, and report coverage. It must not
add phrase tables, regular-expression intent rules, scenario-ID branches, or
fixed input-to-action mappings.

## Repository layout

- `benchmark.schema.json`: versioned generated-inventory contract.
- `manifests/suites.json`: compatibility redirect; `manifests/scenario_migration_v1.json`
  is the source classification authority.
- `inventory/core.py`: deterministic discovery, validation, and coverage report.
- `modules/`, `integration/`, `e2e/`, `stress/`, `regression/`, `datasets/`:
  reserved homes for later benchmark phases; existing scenarios remain in place.
- `reports/`: generated local reports. Generated JSON should not be committed
  unless a release process explicitly retains it as evidence.
- `integration/workflow_scenarios/manifest.json`: tracked freeze and source identity.
  Its expanded cases and shared packet files are ignored local inputs restored from
  the retained `frozen.tar.xz`; they are not regenerated from current prompts or outputs.

The maintained User Meaning Interpretation fixtures live in
`scenarios/user_meaning_interpretation/`. The source manifest references that
directory under its retained `goal_interpretation` inventory classification;
the historical classification does not name a separate scenario directory.
Candidate promotion uses the current `user_meaning_interpretation` suite name and
still requires the existing immutable, approved review record.

## Commands

Validate the repository inventory without writing generated files:

```bash
python -m benchmarks.inventory.core --check
```

Generate the inventory and coverage report locally:

```bash
python -m benchmarks.inventory.core
```

Run focused tests:

```bash
pytest -q benchmarks/tests/test_inventory.py
```

The inventory is deterministic: source rules and paths are sorted, IDs are
stable, and output contains no timestamps. A duplicate ID, unknown taxonomy
value, missing required source, malformed JSON, or broken source reference fails
closed with exit status `2`.

Run the maintained comprehensive source, benchmark, service, bilingual
closed-loop, GPU-contention, and evidence-collection workflow with:

```bash
./scripts/qualification/run_comprehensive_test.sh
```

The shell entrypoint is orchestration only. It does not own scenario content or
semantic truth. Existing fixture/contract checks remain deterministic, and
pending qualitative cases are packaged for retained LLM or human review. The
runner records its own digest and the tested Git revision in the archive.

Compare a clean known-good archive with a candidate using the maintained
revision-bound comparator:

```bash
python -m benchmarks.regression compare \
  --baseline ~/Downloads/chromie-baseline.tar.gz \
  --candidate ~/Downloads/chromie-candidate.tar.gz \
  --output benchmarks/reports/regression-comparison.json
```

The comparator verifies retained artifact indexes, compares deterministic checks
before semantic verdicts, reports missing scenarios/evidence, and measures
latency/audio regressions. Exit status `1` means a regression was found; exit
status `2` means the evidence could not be validated. Cohort mismatches are
reported as inconclusive rather than silently treated as equivalent.

Replay one retained live workflow case without rerunning the full suite:

```bash
python -m benchmarks.regression replay \
  --archive ~/Downloads/chromie-candidate.tar.gz \
  --scenario en_session_memory_recall \
  --output-dir .chromie/replay/en_session_memory_recall \
  --start-services
```

For a multi-turn failure, `benchmarks.regression minimize` uses structural
delta-debugging. Its default oracle is the exact mechanical failure boundary. A
semantic failure requires an explicit `--oracle-command` that reads replay JSON
from stdin and returns `{"failure_reproduced": true|false}`. The minimizer never
uses phrases or keywords to decide meaning.

Run the maintained controlled provider-fault matrix through the real Ollama
client boundary:

```bash
python -m benchmarks.faults run \
  --manifest benchmarks/manifests/fault_injection_v1.json \
  --output benchmarks/reports/fault-injection.json \
  --repeat 3
```

Repeat any qualification command and retain every stdout/stderr stream:

```bash
python -m benchmarks.faults repeat \
  --count 5 \
  --timeout 7200 \
  --output-dir .chromie/repeats/comprehensive \
  -- ./scripts/qualification/run_comprehensive_test.sh --strict-exit
```

Reports distinguish `consistent_pass`, `consistent_fail`, `intermittent`, and
`infrastructure_timeout`; one successful run never hides intermittent failure.

Create a separate upload-safe copy without modifying raw evidence:

```bash
python -m benchmarks.evidence sanitize \
  --input ~/Downloads/chromie-comprehensive-REV-RUN.tar.gz \
  --output ~/Downloads/chromie-comprehensive-REV-RUN-sanitized.tar.gz
```

Durable profile memory is excluded, credential-bearing keys and headers are
redacted, local identities are replaced, artifact hashes are rebuilt, and a
`sanitization-report.json` records every exclusion and redaction. Use
`--exclude-audio` when the reviewer does not need playback evidence. The raw
archive remains unchanged and must stay local unless explicitly approved.

## Classification policy

One source scenario appears once in the inventory and may carry multiple dataset
tags. Source files and legacy runners are not moved or replaced by inventory generation.
Language detection is descriptive metadata only. Acceptance scripts are indexed
as entrypoints until format adapters cover their internal cases.

## Common scenario contract

`contracts/scenario.schema.json` defines the normalized scenario boundary and
`contracts/result.schema.json` defines the retained execution-result envelope.
The contract keeps deterministic invariants, acceptable semantic outcomes,
auxiliary-behavior regions, qualitative review, and distribution observations as
separate fields. It does not require one exact model response.

`adapters/legacy_json.py` normalizes maintained JSON shapes in place. It preserves
declared IDs and legacy expectations, records source provenance, and derives a
stable content ID only when the source has no ID. Adapters do not execute a
scenario and do not interpret user phrases.

Every normalized case also declares or derives `oracle_policy`:

- `deterministic` for fixtures, schemas, exact tool arguments, lifecycle,
  evidence, signal, and transport truth;
- `semantic_review` for meaning and qualitative interaction judgment;
- `hybrid` when both authorities are required.

Existing deterministic runners remain authoritative. Semantic review is a
separate retained adjudication phase and cannot override a deterministic
failure. See
[hybrid oracle execution](../docs/CHROMIE_BENCHMARK_SUITE.md#73-hybrid-oracle-execution).

After generating the inventory, check all JSON scenario adapters with:

```bash
python -m benchmarks.adapters.normalize --check
```

Generate a local normalized view with:

```bash
python -m benchmarks.adapters.normalize
```

Generated normalized JSON belongs under `benchmarks/reports/` and is not an
authoritative source dataset.

## Module and integration runners

### Offline workflow replay

Run the frozen architecture cohort without a model server or hardware:

```bash
python -m benchmarks.regression restore-fixtures
python scripts/run_workflow_replay.py \
  --workers 4 --evidence-dir .chromie/acceptance/workflow-6000-new-run
python -m pytest -q tests/test_workflow_replay.py
```

The source gate, the replay runner and `tests/conftest.py` (whenever pytest
collects `tests/test_workflow_replay.py`) restore missing expanded inputs from the
manifest's checksum-pinned `frozen.tar.xz`, retained in the checkout. A shallow
checkout needs no historical fetch for this freeze. Historical manifests that pin
a Git revision still require explicit `restore-fixtures --fetch` when that revision
is absent. Restoration verifies the complete archive, all declared 6,000 case and
shared-packet hashes, and the original archive manifest before publishing missing
files. Changed existing inputs are rejected, never silently overwritten. Direct
pytest collection uses the committed case list so an absent local cache cannot
silently remove the 60 family regressions.

Keep benchmark code, schemas, authored datasets, five prototype episodes and the
freeze manifest and compressed reviewed source in Git. Expanded replay files and
generated reports stay ignored. The compressed source replaces reliance on an older
Git revision for the current freeze; that historical source remains retrievable.
Future corpus changes must retain their reviewed bytes and update the archive pin
and case/part hashes together. Updating a generator is not a new freeze.
When pulling a new freeze into a populated checkout, preserve the previous ignored
case/packet cache before removing it and restoring the new bytes. A cache from an
older freeze fails the same hash check as any other mismatch; restoration deliberately
does not overwrite it. Do not remove the tracked manifest or source archive.

Use an unused evidence directory and run without Python `-O`. The runner discovers
`integration/workflow_scenarios/workflow-*.json`: 6,000 cases from 60 authored
contrasts × 4 actions × 5 parameter values × 5 language forms. Original five
prototype episodes remain in `integration/scenarios/`; select that directory with
`--case-root` to rerun them. `--family` selects a diagnostic subset, never an aggregate.
The full cohort requires every declared outcome and a stable source identity; any
unexpected failure returns exit 1. `--workers 4` runs independent episodes in separate
processes with isolated clocks, state and loopback services; the default is one.
Candidate mode requires one worker to preserve the selected provider concurrency.

Coverage includes Planner execution, conditional acquisition (a need-first search pass
loads the forecast read) and both result branches, retained timers/restart, cancellation, provider failure/refusal/invalid
output, duplicate/stale/foreign Evidence, source mapping, forbidden model output,
parameter and Goal conservation, new-request absolute/relative readiness, ambiguous
time clarification, source-based deeper GI, supplied speech/mixed delivery, provider
timeout/cancelled observations, confirmation authorization, late cancellation and
declared resource conflicts.
Production GI/GA/Planner clients call `/api/chat`; parsers, contract validation,
Runtime, result re-entry and Goal bookkeeping remain real. The driver explicitly
supplies initial admission and role scheduling, wall time/UUIDs, provider observations
and local speech receipts. It does not test Gateway/audio admission, native inference,
streaming, deployment integration or physical execution. Terminal-timer coverage uses
an explicit terminal-state fixture; it does not prove the producer of that state.

`integration/model_replay.py` returns the next frozen reply only after exact matching
of messages, context, Schema, model identity and options. Explicit trusted runtime
Goal IDs may bind fixture placeholders. Unknown, changed, reordered, extra and unused
calls fail; no semantic matching, implicit online fallback or automatic recording
exists. A standalone service is available with `python -m
benchmarks.integration.model_replay CASE.json --port 0 --bindings TRUSTED_BINDINGS.json`;
the normal runner binds frozen Goal identities automatically.

`integration/workflow_corpus.py` owns offline authoring/expansion only. GPT-6 Astra
in this task authored the 60 contrasts and reference rules; deterministic expansion
is not 6,000 independent model inferences. Review is non-independent. Persisted case
JSONs and SHA256-addressed shared packet parts, restored and checked against the
committed freeze manifest, are authoritative during execution;
the runner never invokes the authoring module. Manifests bind case/part hashes.
Updating a prompt/contract requires explicit request/reference review and a new
freeze. Keep failed captures and preceding identities; never fit expected semantic
answers to observed behavior. Runtime assertions remain separate from model answers.
Request freeze 54 updates the available Work in Planner Evidence re-entry for
two conditional prototypes and 200 expanded cases. The exclusive group, execution
constraints, scope mismatch policy and completion evidence come from each existing
catalog. Both the catalog and the Planner projection were checked for each addition.
All 6,000 authored replies, user inputs, provider outcomes, expectations and splits
are retained. Capture uses the original reference replies without a candidate model.
Strict replay still requires exact request matching.
The #60 contract amendment required explicitly refrozen GI packets, while the original
five semantic replies stayed unchanged. The 6,000 expansion retains original captures,
reference/wiring corrections and failing baselines; see the audit for each revision.

All cases and outputs are `training_eligible=false`. Correct authored references,
intentional `fault_injection` results remain separate. The 3,600 train-candidate /
1,200 development / 1,200 held-out split keeps all
languages and positive/negative relatives of one action/value together. These are
parameter holdouts within shared authored families, not unseen-family generalization
or ready-made LoRA training data. Independent review and a richer hidden semantic
cohort are required before promoting training/evaluation data.

To exercise one candidate role while keeping other roles frozen, explicitly select
an Ollama-compatible endpoint and model (this command performs candidate inference):

```bash
python scripts/run_workflow_replay.py --family normal_fast \
  --candidate-role umi --candidate-url http://127.0.0.1:11434 \
  --candidate-model YOUR_MODEL --candidate-timeout 60 \
  --evidence-dir .chromie/acceptance/workflow-candidate-new-run
```

Supported roles are `umi`, `ga`, `fast`. Remove `--family` to discover all
eligible cases for that role. This mode excludes intentional model-fault/gap replies
and cases that never invoke the selected role; the summary records exclusions and
actual external call counts. There are 3,200 reference-only cases before role filtering.
Only the real role packet is forwarded, with its model identifier replaced; expected
answers, rubrics and labels are never sent. Raw provider envelopes and termination are
retained. Other roles keep strict request matching. A changed accepted candidate
result may stop at `uncovered_replay_branch`, requiring a reviewed alternate branch;
this is neither a semantic failure nor a pass. A candidate Schema violation remains
`candidate_contract_failure`. No automatic branch authoring, substitute answer,
semantic critic or fallback inference is supplied. HTTP compatibility and local
fixture-routing tests do not qualify a native model or produce LoRA training data.

Retained timer cases seed an existing Goal; the historical `new_readiness_gap` family
now creates its Goal from a fresh GI/GA transaction, waits across restart and executes
once when due. `relative_readiness` anchors five elapsed minutes to the trusted receipt
instant. Ambiguous local time asks for missing details and emits no timer. These close
the offline contract in [#60](https://github.com/TimeTreker/chromie/issues/60). Operational stop leaves
the unmet Goal open; semantic cancellation closes the cancelled Goal and prevents
later wake. See [acceptance scope](../docs/ACCEPTANCE.md) and
[Status](../docs/STATUS.md) for evidence limits.

The resource-conflict family requires a specific shared-resource diagnostic for two
Goals; an unrelated refusal does not pass it. Provider timeout cases inject terminal
status and do not measure timeout expiry. Confirmation cases supply or withhold trusted
Runtime authorization, not an interpreted confirmation dialogue. Nod/shake catalogs
are reduced qualification fixtures, not live provider compatibility proof.


`runners/` executes normalized scenarios through an explicit executor boundary.
It does not import production services or infer expected behavior from user text.
Two modes are available:

- `replay`: evaluate retained observations deterministically;
- `live_model`: invoke an explicit adapter command over JSON stdin/stdout.

Machine evaluation is intentionally limited to declared boundaries: reported
invariants, explicit `primary_task_passed`, and exact forbidden-behavior labels.
Naturalness, empathy, style fit, and other semantic dimensions are returned as
`review` when no reviewed evaluator supplies a result. Missing required invariant
evidence fails closed.

Package pending semantic cases and their correlated artifacts:

```bash
python -m benchmarks.review package \
  --normalized benchmarks/reports/normalized_scenarios.json \
  --report benchmarks/reports/run.json \
  --artifact-root .chromie/acceptance/run-id \
  --output-dir .chromie/review/run-id \
  --archive ~/Downloads/chromie-review-run-id.tar.gz
```

Run several independent API reviewers over the same evidence capsule:

```bash
cp benchmarks/manifests/semantic_reviewers.example.json \
  .chromie/semantic-reviewers.json
# Edit current model/base URL values, enable selected profiles, and export keys.

python -m benchmarks.review judge \
  --bundle .chromie/review/run-id \
  --reviewers .chromie/semantic-reviewers.json \
  --output-dir .chromie/review/run-id/judgments
```

The supported provider protocols are OpenAI Responses, Anthropic Messages, and
OpenAI-compatible Chat Completions. Each profile declares `model_family`; the
consensus threshold counts distinct families rather than reviewer aliases.
DeepSeek, Kimi/Moonshot, local gateways, or other compatible services use the
last form with their current documented base URL and model. No provider model
name is permanent repository truth.

Aggregate reviews produced manually or by separate systems:

```bash
python -m benchmarks.review aggregate \
  --reviews reviews-openai.json \
  --reviews reviews-claude.json \
  --reviews reviews-deepseek.json \
  --policy majority \
  --minimum-reviewers 3 \
  --minimum-model-families 3 \
  --output ensemble-reviews.json
```

Apply a retained individual, ensemble, or human review without weakening hard
gates:

```bash
python -m benchmarks.review apply \
  --report benchmarks/reports/run.json \
  --reviews ensemble-reviews.json \
  --output benchmarks/reports/run-reviewed.json
```

Run a module cohort from the generated inventory:

```bash
python -m benchmarks.modules.run \
  --inventory benchmarks/manifests/existing_scenarios.json \
  --mode replay \
  --replay-file /path/to/replay-observations.json \
  --output benchmarks/reports/module-replay.json
```

Run an integration cohort against an explicitly configured adapter:

```bash
python -m benchmarks.integration.run \
  --normalized benchmarks/reports/normalized_scenarios.json \
  --mode live_model \
  --command "python scripts/my_benchmark_adapter.py" \
  --model local-model-name \
  --prompt-revision prompt-revision-id \
  --output benchmarks/reports/integration-live-model.json
```

The adapter receives one JSON request on stdin containing `scenario` and `run`,
and returns one observation object on stdout. This boundary allows later Cognitive Gateway,
Planner, Composer, and deployed-runtime adapters without coupling benchmark code
to one backend or adding benchmark-specific production branches.

## Runtime component adapters

`runtime_adapters/` connects the generic `live_model` runner to real Chromie
component boundaries without importing benchmark policy into production code.
Supported component profiles are:

- `cognitive_gateway`;
- `planner`;
- `mind_profile`;
- `capability_projection`;
- `social_attention`.

Each profile supports exactly one explicitly configured transport:

- an HTTP JSON endpoint through its `CHROMIE_BENCHMARK_*_URL` variable; or
- a Python callable using `module.path:function` through its
  `CHROMIE_BENCHMARK_*_CALLABLE` variable.

No deployment URL, port, backend identity, model, or prompt revision is embedded
in the manifest. The component receives the full normalized scenario and run
profile and must return a Benchmark execution observation. The adapter does not
infer expected behavior from user text and does not translate phrases into
skills.

Example using a deployed Cognitive Gateway adapter endpoint:

```bash
export CHROMIE_BENCHMARK_COGNITIVE_GATEWAY_CALLABLE=my_harness.gateway:invoke
python -m benchmarks.modules.run \
  --normalized benchmarks/reports/normalized_scenarios.json \
  --mode live_model \
  --command "python scripts/benchmark_runtime_adapter.py --component cognitive_gateway" \
  --model local-gateway-model \
  --prompt-revision cognitive-gateway-contract-v1 \
  --output benchmarks/reports/cognitive-gateway-live.json
```

Example using an in-process test harness callable:

```bash
export CHROMIE_BENCHMARK_SOCIAL_ATTENTION_CALLABLE=\
my_harness.social_attention:invoke
python scripts/benchmark_runtime_adapter.py --component social_attention
```

The callable or HTTP endpoint is an explicit test harness boundary. Production
modules remain unaware of scenario IDs and benchmark execution.


## Cognitive architecture terminology

The current ingress architecture is the **Cognitive Gateway**, which owns only
input normalization, protective reflex, attention review, context assembly, and
turn admission. Goal interpretation, planning, capability selection, and response
composition remain downstream in the Goal-Driven Cognitive Core.

The `scenarios/user_meaning_interpretation/` and `scenarios/cognitive_core_dialogue/`
scenario directories hold User Meaning Interpretation and Core dialogue cases;
inventory tags them as the `goal_interpretation` and `cognitive_core_dialogue`
datasets. New
benchmark component profiles must not reintroduce a removed first-class Router
boundary.

## Reviewed Social Attention dataset v1

`datasets/social_attention/cases.json` is the first comprehensive reviewed
behavior dataset. It contains 128 integration-layer cases across 16 cohorts,
with explicit coverage for style, mode, politeness, language, recent auxiliary
evidence, stillness, unavailable capabilities, safety conflicts, and historical
regressions.

The dataset is validated against `manifests/social_attention_v1.json`. Every case:

- expresses acceptable semantic behavior regions rather than one required gesture;
- keeps `none` as a valid auxiliary decision;
- separates deterministic invariants from qualitative review;
- uses backend-neutral `social_attention.*` capability labels;
- records LLM-generated/reviewed provenance without claiming release qualification;
- requires human approval and evidence before release qualification.

Validate it with:

```bash
python -m benchmarks.datasets.social_attention.validate --check
```

Generate its deterministic coverage report with:

```bash
python -m benchmarks.datasets.social_attention.validate
```

## Daily conversation semantic dataset v1

`datasets/daily_conversation/scenarios/` is the maintained Git-controlled
daily-life communication asset. It contains 166 Chromie-specific integration
scenarios across fifteen cohorts, with 83 Chinese and 83 English cases. Coverage
includes presence, family and home, school and learning,
routines, meals and wellbeing, emotional support, play and creativity,
identity and robotic-body truth, practical information and tools, communication
preferences, multi-turn continuity, uncertainty repair, friendships and peer
communication, shared-space etiquette, and casual conversation and curiosity.

These scenarios intentionally provide no canonical response strings. Each case
defines an acceptable semantic region, forbidden behavior, deterministic hard
boundaries, and dimensions for retained LLM or human adjudication. The source
records LLM authoring/review provenance and explicitly remains a dataset
candidate until independent review and execution evidence qualify a declared
model or release claim. Scenario content has no Runtime policy authority.

Focused source checks are:

```bash
python -m pytest -q benchmarks/tests/test_daily_conversation_dataset.py
python -m benchmarks.inventory.core --check
python -m benchmarks.adapters.normalize --check
```

Execute cases through the maintained safe live-text adapter and retain the real
outputs for semantic review:

```bash
export CHROMIE_DAILY_BENCHMARK_ARTIFACT_ROOT=.chromie/benchmarks/daily-conversation/run-id/artifacts
python scripts/run_daily_conversation_benchmark.py \
  --command "python scripts/daily_conversation_live_adapter.py" \
  --model candidate-model-id \
  --prompt-revision current-prompt-revision \
  --output-dir .chromie/benchmarks/daily-conversation/run-id
```

The live adapter receives each normalized scenario on standard input and uses
the maintained Host text path with cognitive-runtime apply, shared conversation
state for multi-turn cases, no speaker, and preview-only execution. It therefore
exercises User Meaning Interpretation, Goal Association, planning, and Social Cognition without
executing proposed effects. It also verifies the quality-model identity exposed
by Agent health and that the Planner model matches the active runtime
profile's `AGENT_PLANNER_MODEL`. The runner writes
`normalized.json`, `run.json`, and `review/review-bundle.json`. Give that review
bundle to Codex or another declared LLM/human reviewer, fill the generated
`review-template.json`, and apply the retained semantic verdict with
`python -m benchmarks.review apply`. The reviewer judges the actual output
against the acceptable semantic region; it does not compare against a fixed
answer string. Every review must also distinguish scenario/oracle, prompt or
MindProfile, missing context, contract/schema, runtime/provider, and isolated
model-inference causes. One failed output never proves that the model is at
fault; when the retained prompt, raw output, validation error, and upstream
evidence cannot isolate the cause, attribution remains `unresolved`. `--id`,
`--cohort`, and `--language` support focused diagnostic runs, while the default
executes the complete dataset.

When diagnosing whether a failure comes from basic model semantics or from the
production prompt/DTO/coordinator surface, run the same cases through the
isolated semantic probe first:

```bash
export CHROMIE_DAILY_BENCHMARK_ARTIFACT_ROOT=.chromie/benchmarks/daily-conversation/probe-model/artifacts
python scripts/run_daily_conversation_benchmark.py \
  --command "python scripts/daily_conversation_semantic_probe_adapter.py" \
  --model candidate-model-id \
  --prompt-revision semantic-probe-v1 \
  --output-dir .chromie/benchmarks/daily-conversation/probe-model
```

The probe supplies the user episode, bounded `scenario_state`, registered
capability names, and Chromie's maintained identity/evidence rules through a
small structured contract. It explicitly excludes primary outcomes, forbidden
behavior labels, and review rubrics from the candidate prompt. This is a
diagnostic counterfactual, not integration or release evidence: a semantic-probe
pass followed by a live-adapter failure points toward the production context,
schema, workflow, or coordination boundary, while failure at both boundaries is
stronger model-inference evidence only after the fixture and prompt are judged
sufficient. Retain and semantically review both outputs; never convert a probe
score into a live robot claim.

To extend coverage, add exactly one scenario object per JSON file below
`datasets/daily_conversation/scenarios/<cohort>/`. Name the file after the last
segment of its scenario ID; for example,
`daily.v1.family_home.where_is_dad` belongs in
`scenarios/family_home/where_is_dad.json`. Dataset-wide provenance and coverage
live in `datasets/daily_conversation/dataset.json`, not in a scenario file.
The runner and inventory discover `**/*.json` recursively, so adding or
reorganizing scenario data never requires a Python change. Keep scenario IDs
unique and update the dataset and migration manifest counts when intentionally
changing the maintained cohort size.

## Goal Association daily-life corpus v1

`datasets/goal_association_daily_life/scenarios/` contains 1,500 independently
reviewable GA inputs, split evenly between Chinese and English. Every JSON file
supplies accepted GI Responsibilities together with bounded existing and recent
Goal state. The fifteen continuity families cover creation, association, Goal
lifecycle operations, replacement, merge/split decisions, and mixed association
plus creation. The 200 retained typed-state negatives must still fail closed;
they are not successful fulfillment. Historical-reference turns describe prior
work using a current speech Responsibility, while retaining the original terminal
Goal and its relationship. The corpus validator checks that distinction.

The corpus has no generator or combined scenario source: one scenario file is
the authoritative unit. `dataset.json` owns aggregate counts and the complete
scenario-tree digest. Reference decisions remain qualification oracles rather
than Runtime policy, all cases are ineligible for training, and the corpus does
not claim independent semantic review or deployed behavior evidence.

Validate the directory-discovered corpus and its real Host contracts with:

```bash
python benchmarks/datasets/goal_association_daily_life/validate.py
python -m pytest -q benchmarks/tests/test_goal_association_daily_life_dataset.py
```

The repair-capture test uses an existing association object in place of its required
singleton array. The production resolver permits at most one lossless container
repair; unknown keys and changed semantic content reject. This Host contract check
does not modify corpus inputs/reference meaning or establish live-model success.

See the corpus
[README](datasets/goal_association_daily_life/README.md) and
[Issue #34](https://github.com/TimeTreker/chromie/issues/34) for its ownership,
claim boundary, and retained prompt-qualification evidence.

## Planner daily-life qualification corpus

`datasets/fast_planner_daily_life/scenarios/` contains 204 current-production-
shaped Planner scenarios in 51 one-axis bilingual contrast sets. The case count is
derived from 17 design-owned Planner capacities, three materially different
daily-life families per capacity, supported/boundary conditions, and English/
Chinese realizations. The matrix covers streaming Responsibility planning,
canonical primary Goals, and scoped Evidence/Work re-entry. The sibling
`deep_primary`/`deep_reentry` fixtures contain 40 separately qualified primary/re-entry cases across ten applicable
capacities.

The manifest owns the inventory, authority exclusions, coverage dimensions, and
tree digests. Daily-life families are representative contexts rather than proxy
abilities. These same-model-authored cases remain semantically non-independent and
ineligible for training; they do not establish deployed model, voice, simulator,
hardware, safety, release, or exhaustive daily-life behavior.

Validate it with:

```bash
python -m benchmarks.datasets.fast_planner_daily_life.qualification validate
python -m pytest -q benchmarks/tests/test_fast_planner_daily_life_dataset.py
```

See the corpus
[README](datasets/fast_planner_daily_life/README.md) and
[Issue #35](https://github.com/TimeTreker/chromie/issues/35). The tracked scenarios
and retained local authoring evidence remain same-model-authored, non-independent,
and ineligible for training until an independent reviewer and owner approve them.


## End-to-end evidence profiles

`e2e/` runs the same normalized semantic scenario under an explicit evidence
profile. The maintained profiles distinguish replay, model-only, deployed text,
virtual audio, MuJoCo simulation, and supervised physical execution. Each
profile defines its allowed execution claims, required correlated evidence,
timing markers, supervision, safe-idle requirements, and human-approval status.

Validate the profile manifest with:

```bash
python -m benchmarks.e2e.validate --check
```

Run a cohort through the first-party adapter boundary with an operator-supplied
harness (no harness module ships in this repository):

```bash
export CHROMIE_BENCHMARK_LIVE_SERVICE_CALLABLE=<module>:<function>  # operator-supplied harness; or set CHROMIE_BENCHMARK_LIVE_SERVICE_URL
python -m benchmarks.e2e \
  --normalized benchmarks/reports/normalized_scenarios.json \
  --profile live_service_text \
  --adapter live_service_text \
  --dataset social_attention \
  --effective-model fast_planner=<resolved-model> \
  --mind-profile <approved-profile-revision> \
  --social-style courteous \
  --social-attention-mode on \
  --style courteous \
  --mode on \
  --semantic-authority-owner goal_driven_cognitive_core \
  --runtime-topology cognitive-runtime-apply
```

Command adapters write correlated evidence incrementally. Timeout, process
failure, or malformed final output retains available partial evidence and
artifacts instead of hanging or silently discarding the trace. Automatic
reports never claim final release qualification. See
[`docs/E2E_BENCHMARK_EXECUTION.md`](../docs/E2E_BENCHMARK_EXECUTION.md).


## Social Attention baseline qualification

`manifests/social_attention_qualification_v1.json` defines the current
qualification identity and deterministic hard gates. E2E runs now retain
launcher-effective model topology, MindProfile, Social Interaction Style, apply
lanes, semantic authority, runtime topology, provider/hardware revisions, and
sample count. Optional Social Attention lifecycle evidence distinguishes proposal,
Host materialization, Provider acceptance/completion, and safe idle.

This is a logical behavior-domain track. Its adapter must exercise the ordinary
Social Cognition result and observe `auxiliary_activities[]`; it must not call or
emulate a separate Social Attention semantic endpoint. The benchmark `off`,
`report_only`, and `on` values are qualification conditions implemented by candidate
availability/execution observation, not product runtime switches.

Build a deterministic hard-gate report from retained E2E evidence with:

```bash
python -m benchmarks.social_attention \
  --normalized benchmarks/reports/normalized_scenarios.json \
  --report benchmarks/reports/social-attention-live-service-off-courteous.json \
  --report benchmarks/reports/social-attention-live-service-off-custom.json \
  --report benchmarks/reports/social-attention-live-service-off-neutral.json \
  --report benchmarks/reports/social-attention-live-service-off-reserved.json \
  --report benchmarks/reports/social-attention-live-service-on-courteous.json \
  --report benchmarks/reports/social-attention-live-service-on-custom.json \
  --report benchmarks/reports/social-attention-live-service-on-neutral.json \
  --report benchmarks/reports/social-attention-live-service-on-reserved.json \
  --report benchmarks/reports/social-attention-live-service-report-only-custom.json \
  --report benchmarks/reports/social-attention-live-service-report-only-neutral.json \
  --report benchmarks/reports/social-attention-live-service-report-only-reserved.json \
  --output benchmarks/reports/social-attention-hard-gates.json
```

Each input report represents exactly one launcher-effective mode and one
owner-approved interaction style. The assembled report fails closed on missing
identity, scope drift, duplicate or missing scenario coverage, or required evidence
and always remains non-release-qualified. It checks explicit contracts only; it does not infer
naturalness, select a model winner, map phrases to actions, or create Runtime
behavior policy. See
[Social Attention Baseline Qualification](../docs/SOCIAL_ATTENTION_BASELINE_QUALIFICATION.md).

## Stress and behavior-distribution evaluation

`stress/` repeats unchanged normalized scenarios under six versioned workloads:
long session, repetition/cooldown, interruption, concurrency, provider
degradation, and synthetic multi-user context isolation. Each workload reuses an
E2E evidence profile and declares sample count, sessions, concurrency,
seed, selectors, descriptive conditions, and observational dimensions.

Validate workloads with:

```bash
python -m benchmarks.stress.validate --check
```

Run one workload with:

```bash
python -m benchmarks.stress \
  --normalized benchmarks/reports/normalized_scenarios.json \
  --workload long_session_social_attention \
  --command "python scripts/my_e2e_adapter.py" \
  --model local-model \
  --prompt-revision prompt-v1 \
  --mind-profile courteous
```

Compare compatible reports with:

```bash
python -m benchmarks.stress.compare \
  --input benchmarks/reports/model-a.json \
  --input benchmarks/reports/model-b.json
```

Reports include explicit denominators, evidence/status distributions, primary
task success, auxiliary and semantic behavior distributions, duplicate-cue
observations, invariant/forbidden-behavior families, latency p50/p95, session
drift, and 95% Wilson intervals. They do not define a target gesture frequency,
select a model winner, or carry Runtime policy authority. See
[`docs/STRESS_BENCHMARK_EVALUATION.md`](../docs/STRESS_BENCHMARK_EVALUATION.md).

## Maintained scenario migration

`manifests/scenario_migration_v1.json` is the authoritative classification for
all maintained scenario sources. Existing deterministic fixtures remain
referenced in place so stable IDs, Git provenance, general-ability metadata,
and evidence claims remain comparable. `manifests/suites.json` is a compatibility
redirect and no longer duplicates source rules.

Validate migration parity and run the file-backed suites with:

```bash
python -m benchmarks.scenarios check
python -m benchmarks.scenarios run --suite cognitive_core_dialogue --no-write
```

Compatibility entrypoints and their criteria-based removal schedules are stored
in the migration manifest.

## Continuous scenario mining and review

`mining/` connects immutable episode-derived candidates to reviewed Benchmark
authoring. It indexes and clusters candidates, identifies related committed and
historical-regression cases, creates separate human review records bound to the
candidate fingerprint, emits controlled variation briefs, and promotes only an
approved candidate into the deterministic scenario tree.

```bash
python -m benchmarks.mining index --candidate-dir .chromie/scenario_candidates
python -m benchmarks.mining review candidate.json --decision approved \
  --reviewer owner-id --rationale "Reviewed regression boundary." \
  --output candidate.review.json
python -m benchmarks.mining promote candidate.json \
  --review candidate.review.json --id reviewed_regression_case
```

The mining workflow never commits changes, edits Prompts, changes personality or
Runtime policy, selects an action from a phrase, or grants release qualification.
See [Benchmark Scenario Migration and Continuous Review](../docs/BENCHMARK_SCENARIO_MIGRATION_AND_MINING.md).

## Primary Goal Interpretation screen

`scripts/qualify_inference_provider.py --goal-interpreter-probe` defaults to
`manifests/goal_interpreter_primary_v2.json`. Its 23 individual scenario files under
`datasets/goal_interpreter_primary/scenarios/` retain 15 of the earlier 16 probes (the
spelling-error probe `ambiguous_bare_referent` was removed) plus eight
surface/language/modality contrasts. The loader validates each reference through the
canonical dynamic Schema and Host and binds a deterministic scenario-tree digest.
References stay out of inference packets. The grader checks exact minimal source spans,
preserves measured units and supplied pronouns, and does not require uncertainty merely
because a proper name is unfamiliar. Decomposition failures leave unalignable dimensions
unscored. Raw content is retained for passes and failures; truncated completions fail.

This bounded primary screen does not qualify all UMI states or the complete Agent. The
separate raw-model-potential probe (`scripts/qualify_user_meaning_interpreter_model_potential.py`)
reads the same `goal_interpreter_primary_v2.json` cohort under its own model-potential
contract; its results must not be substituted for production qualification. The v1 oracle
has been deleted; historical v1 artifacts and scores remain unchanged. Full UMI comparisons
must invoke `interpret_user_meaning`, including only its source-based Deep delegation when
meaning uncertainty is present, and retain each actual request/response and canonical
validation result.
