# Chromie Handoff

Volatile operational snapshot: checkout, runtime identities, evidence paths and
exact commands. Replace it on each delivery; do not append history. The resume
boundary is in the [checkpoint](DEVELOPMENT_CHECKPOINT.md); current status and the
ordered open work are in [STATUS](docs/STATUS.md).

## Current snapshot

The RTX 5090 startup change starts from the main runtime integration at `9554201f6`. Resume from the commit containing this handoff, checkpoint and status. The exact evaluation branch is `origin/codex/pluggable-inference-runtime` at `1d1788def`, based on `adf1c0a9d`. The frozen model screen used that branch. Main keeps its own role prompt (file SHA-256 `8fc646a502a34bcf49bdd4fa069daf5e4e7131aa898aec5af7d16258f96fcf2f`) and response Schema. The frozen results apply to the exact evaluation branch.

The RTX 5090 startup default is Gemma 4 12B on Basalt 0.7.1 for primary interpretation and its warmup. Deep interpretation and the other roles share SGLang. Each branch keeps its own primary prompt and response Schema.

On the RTX 5090 host, resume with the revision containing this snapshot. The main-based checkout is
`/home/chromie/github/chromie/.chromie/worktrees/rtx5090-basalt-primary`. It uses the installed
Basalt pack and local model cache. Build the Agent once to pick up the new source, then launch
from the same directory. Profile verification prints the primary and deep routes.

```bash
./scripts/compose.sh build chromie-agent
./scripts/start_chromie.sh
```

The startup-only check used the installed engines, local speech model caches and the checkout’s Agent
source in an isolated Compose project. Basalt, SGLang, ASR, CosyVoice and the Agent were healthy
together. The Agent completed its normal Basalt warmup. SGLang reported healthy over the Agent network.
Basalt placed 11.1 GiB of weights on the GPU and 1.9 GiB in system RAM. Available GPU memory at the
idle snapshot was 4667 MiB. The earlier 8 GiB SGLang offload setting could not load Basalt at 64K; the
profile now allows 22 GiB of SGLang CPU offload. Basalt explicitly accepts its internal Compose hostname.
Service health and warmup establish routing. Whole-turn latency, playback and current-revision semantic
scores were not measured. The frozen benchmark was skipped at the owner’s request.

Evidence under `.chromie/acceptance/rtx5090-basalt-startup/` in the main-based checkout includes
`warm.log`, `health.json`, `services.log`, `gpu.csv`, `weights.sha256`, `routes.log` and the
non-benchmark test logs `pytest.log` and `pytest-final.log`. In the first regression run two
Ollama provenance tests inherited the generated RTX 5090 profile. They now use the explicit
provider fixtures from the SC branch. The focused provenance suite passed (11 tests, 13 subtests).

The [comparison](docs/ACCELERATOR_LATENCY_EVIDENCE.md#gemma-4-12b-on-basalt-for-primary-interpretation)
records the paired results and limits. The private evidence is retained on the evaluation host.
Inspect the existing report and per-request ledger without starting an engine:

```bash
cd /home/chromie/github/chromie/.chromie/worktrees/pluggable-inference-runtime
report=.chromie/acceptance/native-engines/basalt-umi-audit-20261209-MhljVe/qwen-prompt-semantic-ujf5R5
ls -l "$report/Qwen36-Basalt-prompt-review-20261209.html" "$report/Qwen36-Basalt-prompt-review-20261209.csv"
sha256sum agent/app/cognitive_core/user_meaning_interpreter/prompts/user_meaning_interpreter_system.txt
```

The preceding runtime-only integration checkout on the evaluation host: `/home/chromie/github/chromie/.chromie/worktrees/inference-runtime-main`. The retained `.chromie/acceptance/inference-runtime-integration/main-loopback-gate.log` records the complete passing local gate (172 benchmark, 4,134 main, 20 legacy, 5 skipped, 1,002 passing subtests). An earlier restricted run could not open localhost sockets in two HTTP tests. The repository gate passed with loopback available. The runtime, UMI and SGLang subset passed 91 tests and 118 subtests, and the existing Planner and continuity checks passed 141 tests. The documented Basalt binding also resolved to the measured Gemma alias with native grammar enabled. The live-model measurements were retained from the evaluation branch.

```bash
python scripts/check_repository_policies.py
./scripts/run_tests.sh
python scripts/check_docs.py
```

### Earlier everyday deployment

- Checkout `/home/chromie/github/chromie`, branch `main`; the expected resume revision is
  the latest `origin/main` commit containing this file (the 2026-10-20 repair and build
  branches are merged; the owner merged them without a post-merge gate).
- Soridormi `/home/chromie/github/soridormi` on `main` at `a49a87f` (`claude/attend-to-person` fast-forwarded and
  pushed 2026-10-29), the revision pinned by `capabilities/soridormi.json` and `release/compatibility.json`;
  `observe_scene` marks the scenario's speaking person `current_speaker: true`, and `soridormi.attention.*` runs the
  long-running skill `attend_to_person`. The
  MCP container mounts its `src`, so a `docker restart soridormi-runtime-mcp` loads it and
  resets the scene (user at -90 degrees, 1.5 m).
- Live Agent: `chromie-agent:latest` = `loop2-20261029` (`69452792de50`), built from the loop-2 source and
  recreated with the quiet-mode timeout overrides; `--verify-agent-source` matched
  (`.chromie/acceptance/loop2-20261029/deploy/agent-source-verify.json`). Previous images: `loop1d-20261029`
  (`235b9b6a6bac`, turn 1), `loop1c-20261029` (`b6626baca950`), `loop1b-20261029` (`29d30095d179`),
  `loop1-20261029` (`1939c2bfcc12`), `skill3-20261029` (`a4f5904bccfb`, the long-running skill delivery).
  The ASR image carries `voice_cues` (rebuilt and recreated 2026-10-27); the live-text cohort does not use ASR.
- The host rebooted at 19:35 on 2026-10-26: the Soridormi scene was restarted detached (log
  `.chromie/acceptance/it1-memory-20261026/soridormi-run.log`); CPU turbo came back on (`no_turbo=0`) while the platform
  stays quiet/power-saver, so the owner re-runs `sudo .chromie/quiet-mode/quiet-mode.sh on`; deployments keep the
  quiet-mode timeout overrides. This file is the single owner of the
  deployed identity. Rollback image: `perf2-20261024` (`b27810d373c0`, built from 399894a5a).
  LLM: `chromie-sglang:latest` = `gemma4-fp8`
  (`f59a042e6973`); compose resolves `chromie-sglang:${CHROMIE_IMAGE_TAG}`, so the
  `latest` tag must exist for `start_chromie.sh`.
- Workflow corpus: freeze 48 (`35403e5d…`; script in `.chromie/acceptance/loop1-20261029/freeze48/`). Restore it with
  `python -m benchmarks.regression restore-fixtures`; do not untar `frozen.tar.xz` over
  `workflow_scenarios/` (its inner `manifest.json` lacks the storage identity).
- Evidence (README in each): `.chromie/acceptance/loop2-20261029/` (turn 2: `cohort/` on 68d97c9e7 stopped at
  41/124 on a deliberation the running skill's schema rejected; bundle
  `/home/chromie/Downloads/chromie_debug_bundle_20261029_102516.tar.gz`; the cited-observation replay),
  `loop1-20261029/` (owner loop 3 turn 1: `cohort/` on 1f7954402,
  124/124, 119 automatic, judged by stage with repeated playback counted; bundle
  `/home/chromie/Downloads/chromie_debug_bundle_20261029_054321.tar.gz`; UMI and Social Cognition replays in
  `replays/`; freeze 48; `focus2/` and `focus4/` diagnostic runs), `skill-20261028/` (long-running social skill: deploys, live
  schema compiles, `focus/`, `focus2/` and `focus3/` diagnostic runs of the attention cases and regressions),
  `speaker-20261028/` (current speaker marked by Soridormi: deploy, `focus/` of four look and greeting cases;
  `cohort/` on 26f15b95d, 119/121 automatic, judged by stage; bundle
  `/home/chromie/Downloads/chromie_debug_bundle_20261029_001315.tar.gz`), `sc-reuse-20261028/` (reuse branches exclude later questions: deploy,
  focused rerun, and `cohort/` on f99c1c1fd, the first complete 121-case cohort: 118/121 automatic, judged by stage;
  bundle `/home/chromie/Downloads/chromie_debug_bundle_20261028_194930.tar.gz`), `ga-bound-20261028/` (GA requirement-change bound: recorded-call replays,
  `focus/` rerun of `child_bedtime_zh`; `cohort/` on 86715d473 stopped at 48/121 on a reused question, judged by
  stage with the stop's module workflow; latency measurements), `it6-final-20261028/` (owner loop 2 iteration 6: keep-vs-reminder
  replays, `focus/` and `focus2/` diagnostic runs, warmth wordings that did not qualify; `cohort/` on da1b6b353 ran
  smoke and core in full and stopped at 112/121 on a truncated GA output, judged by stage with the stop's module
  workflow; bundle `/home/chromie/Downloads/chromie_debug_bundle_20261028_123852.tar.gz`),
  `it5-keep-20261027/` (iteration 5; `cohort/` stopped at 67/122 on a reminder planned as a keep, judged by stage
  with the stop's module workflow), `it4-cues-20261027/` (iteration 4; `cohort/` stopped at 65/119 on a merged
  read's lost place, judged by stage with the stop's module workflow),
  `it3-person-20261027/` (iteration 3; `cohort/` stopped at 89/119 on a streaming Planner decoder state, judged by stage),
  `it2-ground-20261027/` (iteration 2; `cohort/` stopped at 70/119, judged by stage in its README),
  `it1-memory-20261026/` (iteration 1: focused runs of the five-turn umbrella case; `cohort/` stopped at 30/119), `personas2-20261026/` (b78e89457: stopped at 10/119 on a
  geocoding timeout),
  `personas-20261026/` (80606ad48: hard stop at 30/119 on a weather read for an invented place),
  `iter8-20261026/` (iteration 8 on 9358ba34c, quiet mode with its
  overrides: the first complete cohort, 69/69 automatic, 65/69 judged), `iter7-20261026/` (iteration 7 on 7e091a536:
  hard stop at 47/69 on a truncated GA output), `iter6-20261026/` (iteration 6 on e36ada5b9: quiet mode
  with default timeouts, hard stop at 28/69 on a Planner timeout; its `soridormi-run.log` is the running scene's log),
  `iter5-20261025/` (iteration 5 on e36ada5b9: hard stop at 33/69 on a weather-provider timeout), `iter4-20261025/` (iteration 4 on 3cdf06008: hard
  stop at 32/70),
  `iter3-20261025/` (iteration 3 on 12bfb0e95: hard stop at 16/70, SC prompt over budget), `iter2-20261025/` (iteration 2 on a3b8e2b82: hard stop at 34/70),
  `iter1-20261025/` (iteration 1 on 2fd36c9ea: hard stop at 32/70, root causes and probes; its
  `soridormi-run.log` is the running scene's log), `acc3-20261024/` (stopped at 57/70 by the machine shutdown),
  `acc2-focused-20261024/`, `acc1-20261024/` (last complete judged cohort), `perf2-20261024/`,
  `perf-4f64f5120-20261024/` (performance-mode baseline), `review-fixes-20261023/` (stopped), `merge-reads-20261023/`, `span-owned-20261023/` (umbrella probes), `main-20cce0dfa-20261023/`,
  `planner-fit-20261023/` (probes, strict replay), `ingress-awaiting-20261023/`,
  `sc-evidence-20261022/` (latest full run; SC schema
  compile check in `.chromie/acceptance/tools/`), `sc-ask-uncertain-20261022/`, `main-ad898cf7f-20261022/`,
  `vj-facts-20261021/` (Value Judgment probes and focused reruns), `thirsty-offer-20261021/` (2026-10-21 run stopped at `errand_remote_en`; freeze 47 scripts), `main-6f8525947-quiet-20261021/` (stopped at
  `multi_thirsty_yes_en`), `umi-time-margin-20261021/` (LLM-lifetime drift), `main-3178a822c-20261021/`,
  `playback-race-20261020/`, `answer-source-20261020/`, `gaze-turn-20261020/`, `said-now-20261020/`,
  `decided-activity-20261020/`, `main-03974435e-20261020/`.
  Bundles `~/Downloads/chromie_debug_bundle_2026102*.tar.gz`. Earlier runs: `.chromie/acceptance/everyday-20261016/`.
- Last gate (this delivery's source, clean worktree, GPU host, 2026-10-29): pytest 4,113 passed + 5 skipped (`xgrammar` not installed), benchmarks 172, legacy Agent tests 20; policies, docs, test ownership, ruff, mypy and runtime-structure ratchets pass. Strict replay 6,000/6,000 on
  freeze 48 (turn-1 source). The gate needs `anthropic==1.15.0` from `requirements-test.txt` (`INSTALL_TEST_DEPS=1`).
  Soridormi `a49a87f` in a throwaway `soridormi-runtime-mcp` container: 875 passed, 5 failed (environmental, as on
  `178f5ec`), governance and body-concurrency validation pass.
- `start_chromie.sh --build` reuses the layer cache, takes package downloads from BuildKit
  cache mounts, and recreates only the services whose image changed. The first build
  after this change reruns the cache-mount layers once.
- After a host reboot start the Soridormi water scene (command below); its runner also starts
  `soridormi-runtime-mcp`. The runner stays in the foreground; stopping it (or a command
  timeout around it) removes the simulator container, so start it detached (`setsid nohup … &`); start long cohorts
  the same way so a closed session cannot stop them. `/tmp` (scratch probes) does not survive a reboot.
- 2026-10-29 07:20 `chromie-llm` crash-looped on CUDA out of memory while loading weights: `chromie-tts` had grown
  to 5.9 GiB over 2.5 days. `docker restart chromie-tts` (4.2 GiB after) let it load; restart TTS before a cohort
  when the LLM will not start.
- Live runs use the local `chromie-gemma4-12b`. Restart `chromie-llm` before a cohort, never
  during one: SGLang greedy output depends on earlier traffic in one server lifetime, and a
  near-tie decision can also flip between lifetimes (about 3 nats observed for the same request).
  Compare prompt candidates by decision-token logprob margin (`logprobs: true`) on at least two
  lifetimes; replays within one lifetime are not stability evidence.
- The machine came up in quiet mode on 2026-10-26; run quiet-mode deployments with the overrides below (iteration 6
  hit a Planner timeout with the performance-mode defaults).
- Quiet mode (owner request 2026-10-21): `sudo .chromie/quiet-mode/quiet-mode.sh on` turns CPU
  turbo off, sets the power-saver profile, locks GPU clocks to 210-1800 MHz and caps GPU power
  at its minimum; `off` restores, `status` shows, `enable-at-boot` reapplies it after reboots
  (a reboot otherwise resets it). Only the owner runs it. Timeouts are raised
  by the ignored `.chromie/quiet-mode/agent-timeouts.env` (Agent, through
  `CHROMIE_SERVICE_RUNTIME_OVERRIDE_FILE`) and `host-timeouts.env` (exported in the harness shell;
  its 60 s TTS playback-start barrier lifts the 30 s speech request timeout to 65 s);
  `runtime-identity.json` still records the profile defaults.
- The main checkout's ignored `workflow_scenarios/` copy was stale on 2026-10-20 and the
  replay refused it; restore with `python -m benchmarks.regression restore-fixtures` after
  moving the stale files aside.
- `.env.runtime` may be in `mode:speech`; give the harness process
  `ORCH_ACTION_DRY_RUN=false CHROMIE_OPERATOR_MODE=voice_mujoco` instead of editing it.
- `.chromie/voice-runtime/orchestrator.env` is generated by `start_chromie.sh`; regenerate
  it (`./scripts/start_chromie.sh --keep-services --no-orchestrator`) when
  `capture_runtime_identity.py` reports missing profile-owned budgets.

## Deploy and run

```bash
# run the complete 124-case cohort on this revision: deploy (skip the build when the Agent already matches),
# fresh LLM and scene, one invocation, one bundle, judge every case by stage
# owner: rebuild the Agent from a clean main checkout and deploy it (performance mode; in quiet mode prefix
# CHROMIE_SERVICE_RUNTIME_OVERRIDE_FILE=.chromie/quiet-mode/agent-timeouts.env)
# (rollback: docker tag chromie-agent:perf2-20261024 chromie-agent:latest)
env -u HTTP_PROXY -u HTTPS_PROXY -u http_proxy -u https_proxy ./scripts/compose.sh build chromie-agent
env -u HTTP_PROXY -u HTTPS_PROXY -u http_proxy -u https_proxy ./scripts/compose.sh up -d --no-build --force-recreate --no-deps chromie-agent
python scripts/capture_runtime_identity.py --verify-agent-source chromie-agent
# Soridormi water scene (replaces the simulator only when the runtime is idle)
(cd ../soridormi && ./scripts/run_scenario.sh --scenario configs/simulation_scenarios/thirst_water_delivery.json --profile open_duck_forward --viewer)
# fresh LLM lifetime and scene, identity, complete cohort
docker restart chromie-llm soridormi-runtime-mcp
D=.chromie/acceptance/<new-run-dir>
set -a; . .chromie/quiet-mode/host-timeouts.env; set +a   # quiet mode only
python scripts/capture_runtime_identity.py --orchestrator-env .chromie/voice-runtime/orchestrator.env --allow-dirty --output $D/runtime-identity.json
ORCH_ACTION_DRY_RUN=false CHROMIE_OPERATOR_MODE=voice_mujoco python scripts/general_ability_acceptance.py --mode live-text --scenario-root scenarios/everyday --goal-driven-runtime apply --execute --runtime-identity $D/runtime-identity.json --evidence-dir $D/live
./scripts/collect_debug_bundle.sh
```

Compose interpolates `${HTTP_PROXY:-}` from the deploying shell; a shell proxy on
`127.0.0.1` gives containers a proxy on their own loopback (TTS crash-loops, weather
lookups fail). Always deploy with the proxy variables unset as above. On this host,
container egress to Open-Meteo goes through the host's Clash TUN.

## Verify

Run the canonical gate from a clean worktree, then strict replay:

```bash
git worktree add --detach <dir> HEAD
(cd <dir> && ./scripts/run_tests.sh)
python scripts/run_workflow_replay.py --workers 8 --evidence-dir <new dir>
python scripts/capture_runtime_identity.py --verify-agent-source chromie-agent
```

New live runs need a fresh evidence directory; do not overwrite an existing run.
