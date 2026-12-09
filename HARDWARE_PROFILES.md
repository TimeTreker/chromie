# Chromie Hardware Profiles

Chromie automatically detects the current machine and generates a complete,
validated runtime environment before every supported build or startup.
Operators do not select a GPU profile on the command line and do not set one in
`.env.local`.

```text
fresh hardware snapshot
-> deterministic profile detection
-> .env.common
-> env/profiles/<detected-profile>.env
-> optional env/validation/<overlay>.env
-> allowed non-profile .env.local values
-> flattened .env.runtime + .env + runtime_profile.json
-> Compose validation
-> container environment verification after startup
```

The generator is `scripts/generate_runtime_env.py`; the stable shell entrypoint
is `scripts/build_runtime_env.sh`.

## Generated and source files

| File | Purpose |
|---|---|
| `.env.common` | Shared committed defaults and feature gates |
| `env/profiles/*.env` | Complete hardware-specific model and resource plans |
| `env/validation/*.env` | Explicit validation-only overlays |
| `.env.local` | Machine-local paths and non-profile rollout settings only |
| `.chromie/system_info.env` | Fresh hardware facts collected by the generator |
| `.chromie/runtime_profile.json` | Selected profile, model plan, hardware facts, and fingerprint |
| `.env.runtime` | Flattened generated runtime environment; exactly one value per key |
| `.env` | Generated Docker Compose compatibility copy |

Do not edit or commit generated files.

The generated runtime also records `CHROMIE_HOST_TIMEZONE`. Every supported
container receives that value as `TZ` and mounts the host `/etc/localtime`, while
the host Orchestrator exports the same timezone. Human-readable service log
prefixes therefore use one wall-clock timezone. Protocol timestamps and evidence
fields explicitly named `*_utc` or carrying a `Z` suffix remain UTC by design.

## Automatic entrypoints

These supported entrypoints regenerate and validate the runtime environment
automatically:

```bash
./scripts/start_chromie.sh
./scripts/start_voice_mujoco.sh
BUILD=1 ./scripts/start_services.sh
REBUILD_NO_CACHE=1 ./scripts/start_services.sh
./scripts/deploy_chromie.sh
./scripts/start_orchestrator.sh
./scripts/warm_ollama.sh
./scripts/compose.sh build
./scripts/compose.sh up -d
```

No `--hardware-profile` argument is required or supported. A direct plain
`docker compose` invocation bypasses Chromie's generator; use
`./scripts/compose.sh` instead.

## Profile authority

The detected profile owns every key it defines. When `.env.local` contains a
stale profile- or validation-owned hardware, model, timeout, ASR, or TTS value,
the generator ignores that local value, emits a warning, and records the key in
`.chromie/runtime_profile.json`. This prevents a copied local file from making
an RTX 5090 run the RTX 4090 Laptop model plan without blocking normal startup.

For CI or configuration cleanup, set `CHROMIE_ENV_STRICT=1`; the same conflict
then fails generation before `.env.runtime` or `.env` is written.

To change a hardware-class plan, update its committed file under
`env/profiles/` and run the tests. To create a genuinely different plan, add a
new detectable profile rather than bypassing detection.

A profile must explicitly define the complete cognitive model plan:

```text
AGENT_MODEL
OLLAMA_MODEL
AGENT_USER_MEANING_INTERPRETER_MODEL
AGENT_GOAL_ASSOCIATION_MODEL
AGENT_PLANNER_MODEL
AGENT_DELIBERATIVE_MODEL
AGENT_COGNITIVE_GATEWAY_ATTENTION_MODEL
```

`scripts/generate_runtime_env.py` (`MODEL_PLAN_KEYS`) rejects a profile that
leaves any of these empty.

Startup warms every active model in that plan and stops immediately if a model
is missing. After containers start, `scripts/verify_runtime_profile.sh` checks
that User Meaning Interpretation and the Cognitive Core received the same profile and fingerprint as
`.env.runtime`.

The maintained RTX 5090 and RTX 4090 Laptop hardware profiles own model,
context-window, output-budget, and residency topology; they do **not** own
human-facing interaction deadlines. Both profiles reserve each stage's complete
declared output budget plus a 2048-token safety margin before inference and
reject prompt or completion truncation as an LLM-budget failure. RTX 5090 sends primary User Meaning Interpretation and its warmup to a local Basalt
Gemma 4 12B FP8 service. Deep interpretation and the other reasoning roles use SGLang. RTX 4090 Laptop assigns every LLM role to
one Qwen3.5-4B model served as `chromie-qwen35-4b` by its own pinned SGLang AWQ override, retains the 16K/512
User Meaning Interpretation request budget, reserves 48K for the Planner and deliberative roles, and keeps 32K for
other downstream roles. One resident engine avoids cross-role weight/context reloads while
SGLang can run up to three requests and apply the existing compute-class priority/preemption
contract. Its 49152-token shared cache covers one maximum-size Planner request; it does not
claim three simultaneous full-window requests. Earlier laptop SGLang+CosyVoice evidence proved
a 32K cache topology only, so current-revision 49K GPU coexistence and latency remain a
fresh qualification requirement rather than an inherited release claim.

Foreground latency is owned by `env/modes/*.env`. The maintained `speech`,
`services`, and `voice_mujoco` modes use interactive stage budgets, a 300-second
foreground Cognitive Runtime deadline (`ORCH_COGNITIVE_RUNTIME_TIMEOUT_MS=300000`,
a completion watchdog, not a latency target), and a 3.5-second playback-start hard
barrier. The explicit `qualification` mode owns the longer watchdogs (for example a
900-second Cognitive Runtime deadline and a 120-second playback-start barrier) used
when collecting complete source-bound evidence. This separation
prevents a powerful GPU profile from making an ordinary person wait through a
qualification watchdog merely because that profile was auto-detected.

## Current profiles

| Profile | Intended class | Quality model | Fast model | TTS context |
|---|---|---|---|---:|
| `default` | Unknown/conservative | `gemma4:e2b` | `qwen3:4b` (UMI: `qwen3.5:4b`) | 2048 |
| `nvidia_ada` | RTX 4080/4070 class | `gemma4:e2b` | `qwen3:4b` | 2048 |
| `nvidia_blackwell` | RTX 5080/5070 and laptop Blackwell | `gemma4:e2b` | `qwen3:4b` | 2048 |
| `rtx4090` | Desktop RTX 4090 | `gemma4:e2b` | `qwen3:4b` | 4096 |
| `rtx4090_laptop` | RTX 4090 Laptop GPU | `chromie-qwen35-4b` (SGLang, Qwen3.5-4B AWQ) for all LLM roles | same | 4096 |
| `rtx5090` | Desktop RTX 5090 | `chromie-gemma4-12b` (Basalt for primary interpretation, SGLang for the other LLM roles) | same | 8192 |
| `jetson_orin_nano_super` | 8 GB shared-memory Orin edge target | `gemma4:e2b` | `qwen3:4b` | 2048 |
| `jetson_agx_orin` | AGX Orin | `gemma4:e2b` | `qwen3:4b` | 2048 |
| `jetson_thor` | AGX Thor placeholder profile | `gemma4:12b` | `qwen3:4b` | 4096 |

On the Ollama profiles the quality model is `AGENT_MODEL`, and the same model is
assigned to the deliberative roles (`AGENT_DELIBERATIVE_MODEL`: Social Cognition's deep client and
Reflection). The fast model is used by User Meaning Interpretation (Fast and Deep), Cognitive
Gateway attention, Goal Association and the Planner (including terminal Evidence
re-entry). RTX 4090 Laptop assigns every role to one SGLang engine. The RTX 5090 profile starts both engines through [the maintained Compose overlay](docs/CONFIGURATION.md#maintained-sglang-startup).

With the default CosyVoice TTS backend, `TTS_COSYVOICE_COMPACT_COGNITION=1`
(the `.env.common` default) makes the launchers replace every role model above
with `TTS_COSYVOICE_OLLAMA_MODEL` (`qwen3:4b`) so one Ollama model stays
resident next to CosyVoice. Only `rtx4090_laptop` and `rtx5090` set it to `0`;
on every other profile the quality/fast split applies only with
`--tts-backend oute|qwen3` or `TTS_COSYVOICE_COMPACT_COGNITION=0`.
That assignment is a maintained profile configuration, not a target-quality
claim. Camera frames are not yet part of the runtime input contract.
Input preflight
reserves each stage's full `num_predict` allowance and safety margin;
`done_reason=length`, exhausted output budgets, and prompt-context truncation are
fail-closed evidence, not user ambiguity.

## Detection order

Automatic detection prefers:

1. Jetson device-tree model;
2. exact NVIDIA GPU name;
3. compute capability and available GPU memory;
4. `default` fallback.

The RTX 4090 Laptop check occurs before the desktop RTX 4090 check. The same
system-information snapshot is used for both selection and generated evidence.

## Validation and failure behavior

Generation fails before Docker build/start when:

- a detected profile file is missing;
- a profile omits part of the model plan;
- profile name, CPU architecture, GPU vendor, or CUDA architecture contradicts
  detected hardware;
- `CHROMIE_ENV_STRICT=1` and `.env.local` contains a profile- or
  validation-owned key;
- a user-managed `.env` would conflict with the generated Compose environment;
- Docker Compose cannot resolve the generated configuration.

Without strict mode, conflicting profile-owned local keys are ignored with an
`[env][warning]` message. Inspect `ignored_local_overrides` in
`.chromie/runtime_profile.json` to clean them up later. After startup, container
verification fails if Agent or User Meaning Interpretation received a stale profile, stale
fingerprint, or different model assignment.

Inspect the active result with:

```bash
./scripts/show_profile.sh
./scripts/verify_runtime_profile.sh
cat .chromie/runtime_profile.json | python -m json.tool
```

## Detection limitations

- Multi-GPU systems currently use the first `nvidia-smi` result.
- Unknown vendor strings may fall back by compute capability and memory.
- `jetson_thor` uses a provisional CUDA architecture until verified on the
  actual toolchain.
- Jetson profiles do not prove that the current base images work on ARM64.
- A detected profile is configuration evidence, not target acceptance evidence.
