# Chromie Orchestrator

[Social Cognition](../docs/PROJECT_CHARTER.md#social-cognition--accepted-target-2026-09-14)
plans interaction independently of Work. The Host supplies shared conversation,
Goal/Work/Evidence and trusted Situation state, and owns privacy, exact joins,
freshness, confirmation, cancellation and ordered delivery. It has no semantic
wording authority. See the [lifecycle](../docs/COGNITIVE_TURN_LOOP.md#social-cognition-lifecycle)
and [current evidence](../docs/STATUS.md#social-cognition-migration).

The Orchestrator is Chromie's host-side realtime runtime. It stays outside
Docker because it owns microphone capture, VAD, utterance boundaries, speaker
playback, barge-in, short-term conversation state, and Trusted Capability Runtime
coordination.

For authoritative architecture, status, and configuration, see:

- [`../docs/COGNITIVE_GATEWAY.md`](../docs/COGNITIVE_GATEWAY.md)
- [`../docs/COGNITIVE_TURN_LOOP.md`](../docs/COGNITIVE_TURN_LOOP.md)
- [`../docs/STATUS.md`](../docs/STATUS.md)
- [`../docs/CONFIGURATION.md`](../docs/CONFIGURATION.md)
- [`../docs/ACCEPTANCE.md`](../docs/ACCEPTANCE.md)

Runtime retains validated pre-GA preparation, admits only contract-declared safe reads early, and binds independent Planner submissions to Goal/Work snapshots and exact Plan identities. Reuse preserves original execution; explicit scoped cancellation closes before replacement. See [Cognitive Turn Loop](../docs/COGNITIVE_TURN_LOOP.md) for commit ownership and [Memory Extraction](../docs/MEMORY_EXTRACTION.md) for cognitive memory projections.

## Service boundaries

- ASR converts complete PCM utterances to final text.
- User Meaning Interpretation produces typed WHAT-only goal interpretation decisions and Responsibility candidates.
- Agent exposes schema-constrained Goal Association, Work Planning, Value Judgment and
  Social Cognition. SC owns exact Communicative Activity wording and optional
  social expression. Terminal Evidence re-enters the Planner for next Work, and
  when the Planner adds no communication for Evidence a Responsibility asked for
  (an `information` request), SC receives that Evidence directly with a Runtime
  result Need ([SPEECH-OWNER-001](../docs/PROJECT_CHARTER.md)).
- TTS delivers PCM synthesis chunks; on the first PCM chunk the Orchestrator
  queues the request for ordered playback and plays chunks as they arrive, before
  the provider `end` event. Barge-in and stale-playback checks apply while the
  stream is still arriving.
- The Trusted Capability Runtime resolves and schedules trusted named capabilities.
- Soridormi plans and executes embodied skills and owns physical safety.

The Agent does not call TTS or low-level hardware. Separately gated WorkDAG
read/planning/guarded endpoints may use MCP, but normal embodied apply is
adapted and authorized by the Trusted Capability Runtime. The language model is never
the final authorization boundary for a side effect.

## Cognitive ingress boundary

The [Cognitive Gateway / 认知网关](../docs/COGNITIVE_GATEWAY.md) is the logical
boundary between interaction transport and semantic cognition. It owns input
normalization, deterministic protective reflexes, attention review, bounded
context assembly, and turn admission. The Goal-Driven Cognitive Core owns
ordinary intent and goal understanding, SC-owned communication and Planner-owned Work,
execution coordination, and outcome reconciliation.

The frozen version 1 `UserTurnEnvelope`, shared deterministic reflex contract,
host admission adapter, source/freshness context references, and local
stop/suppression paths are implemented. The host begins stop/cancel handling
before User Meaning Interpretation model inference, records the requested and effective
cancellation scopes, and projects only admitted envelopes into the Core.
Output, embodied-motion, foreground-interaction, and global-emergency reflex
scopes are implemented. Exact named-Goal cancellation is also implemented in
the cognitive path: the Core selects semantic Goal IDs, the host resolves exact
plan/runtime bindings, validates Trusted Capability Runtime receipts, atomically reconciles
Goal state, and rebuilds an unaffected confirmation remainder when possible.
A shared-owner pending request fails closed without changing its token, while a
post-dispatch reconciliation failure is surfaced as an uncertain final state.
Input Normalization, Protective Reflex, Context Assembly, focused Attention
Review, and Turn Admission are physically distinct modules. Admission completes
before ordinary User Meaning Interpretation. The Core endpoint accepts only an admitted
`CoreTurnRequest`; it returns a Core-owned `CoreInterpretationResult`, and Goal
Association receives the typed `CognitiveWorkRequest` handoff. User Meaning Interpretation
has no route/intent compatibility projection and does not select executable capabilities.

## Current interaction paths

### Maintained goal-driven path

```text
microphone -> host VAD -> ASR -> Cognitive Gateway
  -> matched stop/cancel: interrupt current work and retain the envelope/outcome
  -> local suppression: record the envelope and start no ordinary cognition
  -> explicit text: transport-addressed admission -> admitted UserTurnEnvelope
  -> otherwise: attention review -> admitted UserTurnEnvelope
  -> User Meaning Interpretation: complete contextual intent + source evidence + unresolved meaning
  -> same UMI result, concurrent fan-out
       |-> SC: complete interaction + optional expression -> validated delivery
       |-> Planner: input resolution + exact Capability Work + communication Needs
       |     `-> unmet ability: need-first library search, one more pass with loaded contracts
       `-> Goal Association: sole canonical Goal commit/version authority
  -> SC acts may include optional auxiliary social expression
  -> bind Activities into one Runtime task-list view per Goal
  -> start ready side-effect-free reads; hold effects for Goal/confirmation authority
  -> SC owns all ordinary wording against exact Needs and trusted facts
  -> InteractionCoordinator -> Trusted Capability Runtime
      -> Soridormi or peer provider
  -> exact plan/request/result/trace join -> per-Goal outcome/Evidence update
  -> Goal-bound CognitiveOpportunity -> Planner Work/needs + SC interaction / wait / silence
  -> Goal-free trusted Situation -> CognitiveOpportunity -> same Core situational cognition
       -> silence or qualified interaction through SC; never requested Capability Work
  -> validated Core-authored speech -> TTS -> playback
```

For an effectful cognitive response, the Orchestrator commits requests only
when plan ID/fingerprint, step, capability, arguments, timing, goal ownership, and
output-schema identity match. Terminal `CapabilityResult` and `CapabilityTrace` records
then produce an immutable `ExecutionOutcomeBundle`; missing results become
`not_run`, and trusted terminal truth is projected as Evidence for the same Planner.
Any result speech must therefore be SC-authored and Evidence-bound. A pre-authored
answer held behind an information-acquisition step for the same Goal is deferred
to terminal Evidence re-entry. An independent conversational response can still
retain its explicit order relative to Work. Barge-in may invalidate stale audible
output, but an ordinary newer turn does not cancel the earlier routed turn or discard its Goal
and outcome evidence. Explicit deterministic control or a Core-authorized
foreground interruption may cancel only its bound scope. A recoverable
Soridormi failure remains trusted terminal Evidence. Provider-declared
recoverable/retryable/failure-class facts are projected without interpretation;
Goal/Work/Situation then re-enter the same Planner, which may author retry, an
alternative, clarification, waiting, or no new Work. Runtime and Soridormi still
own physical validation, confirmation enforcement, preflight, and execution. Host
does not synthesize a retry plan or recovery prompt. When an incremental Planner
decision is rejected, its terminal Evidence is consumed. Aggregate closure keeps
the operational failure notice and still handles any independently pending results.

The common safe base enables this single path with local capabilities limited to
explicitly registered safe providers. The Soridormi launcher adds the trusted body
provider; the Host does not widen a semantic lane, it simply makes those declared
body capabilities available to Planner/Runtime validation:

```env
ORCH_ENABLE_INTERACTION_RESPONSE=1
ORCH_ENABLE_SORIDORMI_CAPABILITIES=1
ORCH_COGNITIVE_RUNTIME_MODE=apply
SORIDORMI_MCP_URL=http://127.0.0.1:8000/mcp
```

The maintained Host path uses the typed User Meaning Interpretation, Goal Association,
the Planner, Value Judgment, and Trusted Capability Runtime contracts directly. A retired
Agent interaction endpoint is not a semantic rollback surface.

Use `ORCH_ENABLE_SORIDORMI_CAPABILITIES=0` for speech-only rollout. Named body skills
fail closed when their provider is disabled or unavailable.

Soridormi's live named-skill catalog supplies the effective confirmation
requirement for each skill. Chromie does not inspect simulator or hardware mode
to add or remove authorization. Interaction-level rules such as material
alternatives and post-interrupt physical resume may still require fresh user
confirmation regardless of the provider declaration.

### Maintained authority path

```text
ASR -> Gateway -> UMI -> independent SC / GA / Planner
    -> validated communication / Goal commit / Work -> Runtime -> Evidence
    -> scoped Planner Work and independent SC interaction
```

If the Goal-driven Runtime is disabled or fails after admission, ordinary cognition
fails closed and retains typed operational failure evidence. Host does not manufacture an
ordinary semantic explanation; only the separately documented tiny protective/operational
fail-safe exceptions may speak. The Host never switches to a direct-LLM or retired Agent
semantic path for a user turn, and makes no model call of its own: the opt-in startup
greeting (off by default) is authored by Social Cognition (see
[composition root](../docs/VOICE_ASSISTANT_COMPOSITION_ROOT.md)).

`orchestrator/runtime/observability_recording.py` owns fail-soft recording containment for Experience/Episode and Cognitive Evidence writes plus optional accelerator sample scheduling/task tracking/trace attachment; it is not a semantic owner and observability failure cannot alter Goal, Planner, speech, or execution truth.
`orchestrator/runtime/shutdown_lifecycle.py` owns only final process teardown sequencing. It reuses the existing InputTurn/Playback/Session owners, closes concrete transports/resources, and may abandon unfinished session traces during process exit; it cannot interpret user intent, cancel Goals semantically, author speech, or fabricate completion Evidence.
`orchestrator/runtime/confirmation.py` also owns the mechanical lifetime and fixed-reflex revocation/audit policy for request-bound confirmation tokens. Goal Association still interprets confirmation meaning, SC owns confirmation wording, and the Host/runtime still owns cancellation effects.

`orchestrator/runtime/planner_reentry.py` owns the pure mechanical policy used when
terminal Runtime Evidence may reactivate Planner. It checks the exact current
Goal/Plan/request binding, reuses only the originating UMI Responsibility provenance,
constructs an immutable typed scope for the exact affected Goal/Evidence/Plan set,
rejects repeated completed Work, and leaves validated SC speech intact. Related
same-turn speech facts are read-only context and do not widen the re-entry scope.
It does not decide whether Evidence is interesting, reinterpret a Goal, author a
response, or execute Work. Missing Responsibility provenance retains the Evidence but
suppresses that cognitive re-entry rather than inventing a synthetic callback request.

Playback delivery owns atomic Activity lookup/scheduling, immutable wording per identity,
and ordered playback facts. Dispatch in the current session preserves allocated orders
and queued audio. Retiring a previous session's output advances the playback generation
before reusing order numbers, so a delayed completion can only settle its original order.
Same words under a new Activity are allowed. Completed
conversation history and Fast speech-Goal completion require every audio chunk to finish;
started, interrupted, failed or merely released playback cannot supply that proof.
The existing playback-start barrier still controls action startup independently.

## Configuration precedence

At startup, the recommended scripts generate root `.env.runtime`. The
Orchestrator then fills still-unset host values from
`orchestrator/.env.local`. Values already exported by the launching process
retain precedence. `scripts/start_orchestrator.sh` can additionally source an
`ORCH_RUNTIME_OVERRIDE_FILE` after `.env.runtime`; this is intended for
acceptance runs that must not rewrite local configuration.

Prepare the host environment with the
[Runbook host-audio steps](../CHROMIE_RUNBOOK.md#4-configure-and-start-host-audio).

Python 3.11 is the minimum supported host runtime. Both supervised voice
preflight and `scripts/start_orchestrator.sh` validate the selected Conda
environment before evidence creation, dependency installation, or model
warm-up. To use another conforming environment, set `CHROMIE_CONDA_ENV` explicitly; an older environment is rejected rather than
treated as partial runtime evidence.

For normal plug-and-use operation, select the preferred microphone/headphones in
the operating system and leave `ORCH_INPUT_DEVICE`/`ORCH_OUTPUT_DEVICE` empty or
set to `default`/`auto`. The Host resolves and validates those OS defaults before
opening streams, then follows later OS-default changes while it is running.
PortAudio defaults are polled and PipeWire metadata is observed read-only when
available. An affected input stream is reopened with its unfinished VAD segment
discarded; output rolls over between ordered playback items. Explicit device
names or indices remain pinned and fail clearly when unavailable rather than
silently falling back. Chromie never changes the OS route, default, mute, or
volume. Relative `RECORDINGS_DIR` paths are resolved from the repository root.

Conversation state uses the typed `ORCH_CONVERSATION_*` settings documented in [`../docs/CONFIGURATION.md`](../docs/CONFIGURATION.md). The former `ORCH_CONTEXT_*` aliases are not part of the maintained runtime.

## Acceptance audio modes

Normal operation uses:

```text
ORCH_AUDIO_INPUT_MODE=device
ORCH_AUDIO_OUTPUT_MODE=device
```

For a separate dialogue-only terminal, `./scripts/start_chromie.sh --text-console`
launches the existing text Host runner under the normal startup environment and
Orchestrator lock. The default `scripts/chromie_psm_live_text_console.py` invocation
is a local client, not another Host. Diagnostics stay in the startup terminal;
only recorded assistant dialogue crosses back to the client. This transport skips
microphone/VAD/ASR and preserves `handle_routed_text(..., channel="text")` admission.
See the [local text transport contract](../docs/API_REFERENCE.md#local-text-console).

The automatic voice acceptance runner can instead set:

```text
ORCH_AUDIO_INPUT_MODE=stdin
ORCH_AUDIO_OUTPUT_MODE=discard
ORCH_DISCARD_PLAYBACK_REALTIME=1
```

In stdin mode the Orchestrator accepts a bounded binary PCM16 framing protocol
only through its inherited standard input. It does not open a network test
endpoint. The injected stream is resampled and fed through the same VAD and ASR
path used by the microphone. Discard output mode keeps playback timing and
interruption checks while avoiding a physical speaker.

`virtual-mic` acceptance keeps `ORCH_AUDIO_INPUT_MODE=device`, sets
`PULSE_SOURCE` to a temporary null-sink monitor, and uses discard output to
avoid feedback.

## Start

Recommended:

```bash
./scripts/start_orchestrator.sh
```

This generates runtime configuration, activates the selected Conda environment,
checks Python 3.11+ support, installs changed requirements, warms Ollama, avoids
duplicate processes, and starts the module from the repository root.

One complete UMI result independently enables SC and GA/Work planning. SC may
acknowledge understanding while Work proceeds, and may also interact from trusted
state without a new UMI. Work results establish scoped answer/input/confirmation
needs; SC authors the corresponding acts. Host accepts only complete typed
results, preserves explicit communication-to-Work order, and suppresses stale
output. Raw tokens and partial JSON never reach playback or execution. Actual
playback receipts, rather than authored text, establish heard dialogue.

Manual development start:

```bash
./scripts/build_runtime_env.sh
python -m orchestrator.orchestrator
```

Do not run `cd orchestrator && python orchestrator.py`; package imports and
repository-relative files assume the repository root.

## Conversation state

The current store retains bounded turns, pending task hints, active interaction
metadata, compact task contexts, scoped discourse referents/focus, a
provenance-only verified-tool-memory index, and one conversation identifier across
utterances until reset or expiry. Each utterance still receives its own SID.

State is process-local by default. Cognition distinguishes working RAM Memory from durable
long-term projections without creating another semantic owner. When
`ORCH_ENABLE_TASK_CONTEXT_STORE=1`, unfinished canonical Goals are saved locally and restored
as recoverable after restart; GA may compare their abstract durable summaries with current
working Goals, while physical work still requires fresh validation/confirmation and never
resumes blindly. Consent-bound personal long-term Memory remains owned by the protected durable
Memory store. See [`../docs/CONVERSATION_STATE.md`](../docs/CONVERSATION_STATE.md) and
[`../docs/DISCOURSE_REFERENTS_AND_VERIFIED_MEMORY.md`](../docs/DISCOURSE_REFERENTS_AND_VERIFIED_MEMORY.md).

## Scheduling, interruption, and cancellation

The microphone path keeps ASR decoding and routed-turn execution as separate
lifecycles. A valid barge-in immediately invalidates audible output but waits
for the transcript before choosing a cognitive or runtime cancellation scope.
If another VAD utterance closes while ASR is still decoding, the Orchestrator
retains the newest pending audio instead of dropping it; at most one pending
utterance is kept to bound memory and latency.

After transcription, independent ordinary routed turns are retained together;
launching a newer turn is not a cancellation operation. If protective reflex
work is active, every later ordinary transcript waits in FIFO order and is
released when the reflex closes successfully. Only an explicit deterministic
control scope or a Core-authorized semantic interruption cancels routed work.
`current_interaction` targets the foreground turn, while `global_emergency`
targets all eligible ordinary turns. Audible playback remains a shared ordered
resource, so a barge-in can silence stale audio without erasing the underlying
work.

Final outcome delivery separates obsolete audio from an independent Goal's
result obligation. When a newer ordinary turn changes playback generation, a
completed earlier Goal waits for the foreground session to finish and for an
idle output window, then delivers its evidence-bound result. Explicit scoped
cancellation or supersession invalidates the affected Goal; timeout is retained
as a delivery failure rather than being relabelled as success. Output-only
barge-in may silence current audio without cancelling the underlying work.

The Interaction Coordinator validates the response and submits speech and capability
requests to the Trusted Capability Runtime. Scheduling is bounded by
`ORCH_CAPABILITY_MAX_CONCURRENCY` and the complete trusted resource/exclusive-group
declaration across interactions. Resource waiters consume no execution capacity.
See the [shared arbiter contract](../shared/README.md#chromie_runtime) for exact-name
ownership and compiled-group acquisition.

Cancellation:

1. dispatches scoped runtime cancellation and dedicated E-stop work without
   waiting for audible-output device cleanup;
2. classifies a fixed reflex as speech output, media output, embodied motion,
   foreground interaction, or global emergency; `output_only`, `media_output`,
   and `current_interaction` remain distinct stop-talking, stop-media, and
   stop-all scopes;
3. selects both active and queued requests and prevents selected queued work
   from starting;
4. asks only selected interruptible providers to cancel and records failures or
   non-interruptible work without claiming it stopped;
5. widens the effective scope explicitly when a provider, including current
   Soridormi motion cancellation, exposes only global-domain cancellation;
6. dispatches Soridormi's dedicated E-stop for global emergency, retaining its
   result separately from safe-idle proof;
7. calls the authenticated Agent WorkDAG cancel endpoint for selected
   WorkDAG work and treats a missing/negative cancellation receipt as failure.

WorkDAG execution itself is also terminal-evidence bound. Only explicit
`success` completes the CapabilityResult; absent, `pending`, `running`, or unknown
status fails closed. The provider exposes a closed summary/result contract to
the cognitive turn while detailed Agent-side WorkDAG traces remain the
authoritative execution record.

Independent unselected Trusted Capability Runtime work continues; existing sequencing,
dependency, and required-delivery barriers still apply. A request shared by
targeted and untargeted goals is reported as a conflict. Resource arbitration
is process-local; Soridormi is the cross-process robot authority.

## Confirmation status

The [spoken confirmation dialogue](../docs/COGNITIVE_TURN_LOOP.md#social-cognition-lifecycle)
requires full playback of the exact question before a matching Gateway
reply can reach Goal Association. Approval is single use, time limited
and bound to the unchanged requests. Denial and operational interrupts
remain fail closed. The provider contract and backend-neutral Host safety
rules determine when confirmation is required. Offline checks cover playback
and reply ordering. End-to-end and supervised evidence remains open.
One pending token may cover multiple requests. A motion stop revokes that whole
token if any confirmed request is motion-bound or cannot be safely classified;
this conservative widening can also revoke unrelated unused approvals and is
recorded separately from runtime execution cancellation.

## Diagnostics

Useful commands:

```bash
python orchestrator/list_devices.py
./scripts/show_profile.sh
./scripts/gpu_smoke_test.sh
python scripts/general_ability_acceptance.py --mode check
python scripts/general_ability_acceptance.py --mode level-a
python scripts/interaction_text_mujoco_check.py --no-speaker
```

Session timing logs can be enabled with `ORCH_SESSION_TIMING_LOGS=1`. Set
`ORCH_EVENT_LOG_PATH` to append correlated JSONL records containing UTC time,
SID, elapsed milliseconds, event name, rendered details, and severity. Evidence
writing is best-effort and never authorizes or changes execution. Suspicious
nodes such as speech-only `robot_action` routing or action-refusal speech are
logged as warnings; failed skill, runtime, or TTS nodes are logged as errors.
LLM budget failures are also promoted into visible session events: `done_reason=length`,
`eval_count >= num_predict`, or `prompt_eval_count >= num_ctx` produce red
truncation logs, while near-limit prompt/output budgets produce yellow pressure
logs with tuning suggestions. The operator CLI colors warning lines yellow and
error lines red when attached to a color-capable terminal. Set
`ORCH_CLI_COLOR=1` to force Orchestrator session color or `ORCH_CLI_COLOR=0` to
disable it. Agent and User Meaning Interpretation Ollama diagnostics also respect
`CHROMIE_CLI_COLOR=1` for forced color, falling back to the same auto/NO_COLOR
terminal behavior. Finished sessions also write `session_workflow` and
`session_workflow_graph` events plus paired JSON/Markdown reports under
`.chromie/evidence/cognitive-runtime/session-workflows/`. The reports show the
ASR, Cognitive Gateway, Goal-Driven Cognitive Core, Goal Association,
Planner, Value Judgment, canonical validation/rejection, Planner communication
validation, Trusted
Capability Runtime, TTS, playback, per-stage input/output, diagnostics, and
timing observed for that SID. They state whether validation blocked requested
Work and scope provider-start trace evidence separately to requested Work,
`chromie.speak` delivery, and any runtime provider; fallback speech cannot prove
that the requested capability dispatched. Abandoned sessions are retained too,
and each completed SID refreshes a rolling
conversation-correlated report so follow-up turns appear in the same ordered
flow. Raw conversation follows
`ORCH_COGNITIVE_EVIDENCE_INCLUDE_TEXT`; both formats are private evidence. The
operator console keeps only a compact `session_workflow_summary` line with the
slowest steps. `scripts/collect_debug_bundle.sh` includes the latest report
pairs.

Run the complete guided matrix with:

```bash
python scripts/voice_acceptance.py \
  --soridormi-mcp-url http://127.0.0.1:8000/mcp
```

The narrower proof-before-refactor profile uses no Soridormi authority:

```bash
python scripts/voice_acceptance.py \
  --mode supervised \
  --cases speech-only \
  --start-services \
  --acceptance-id <acceptance-id>

python scripts/verify_voice_evidence.py \
  .chromie/acceptance/voice/<acceptance-id> \
  --profile current-revision-live-voice \
  --require-clean
```

That profile proves only one source-bound physical microphone-to-audible chat
loop and always reports `release_qualified=false`. The verifier's default
profile remains the complete seven-case voice/MuJoCo matrix.

Operator/debug WAV retention is controlled by `ORCH_SAVE_AUDIO`. Policy-governed
Data Loop input audio is independent: it is default-off, reuses the exact
validated VAD buffer without another microphone path, and requires an enabled
`chromie.interaction_session_capture` snapshot. Both forms may contain private
speech and require governance review before collection or sharing. See
[Chromie Data Loop](../docs/SCENARIO_CANDIDATE_DATA_LOOP.md).

The Orchestrator does not maintain a second static execution-ability registry.
User Meaning Interpretation owns WHAT, Planner owns HOW, and executable availability comes
from the live canonical Capability Registry and trusted Runtime evidence.
