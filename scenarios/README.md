# Behavior Scenario Fixtures

This directory stores one behavior scenario per JSON file. Scripted suites are
deterministic Level A fixtures; `general_ability/`, `everyday/`, and
`model_limited/` contain live-text scenarios. Evidence depends on the executed
profile and retained observations. A fixture or metadata check alone does not
prove GPU, microphone, speaker, simulator, or robot behavior.

Run maintained file-backed scenarios through the Benchmark Suite entrypoint:

```bash
python -m benchmarks.scenarios check
python -m benchmarks.scenarios run --suite cognitive_core_dialogue --no-write
```

`scenarios/model_limited/` keeps historically parked everyday live cases
(owner decision 2026-10-25: skip them until the model is fine-tuned;
first `multi_that_water_zh`, a conversation-settled "那个"; then `adult_note_shopping_later_zh`, a
note kept across conversations, parked with the keep Capability because the local Planner model
planned every reminder as a keep). The everyday cohort does not
discover them; run them with `--scenario-root scenarios/model_limited`. The folder
name records that historical decision, not proof of an intrinsic model limit.
Requalification must inspect context, prompt, Schema, Host, provider and oracle
before attributing a failure to model ability or restoring a case to the daily set.

Run behavior-quality gates through the discovered general-ability scenario library:

```bash
python scripts/general_ability_acceptance.py --mode check
python scripts/general_ability_acceptance.py --mode level-a
```

`scripts/scenario_runner.py` remains a compatibility entrypoint under the
criteria-based removal schedule in the Benchmark migration manifest. Neither it
nor a Level A pass alone proves natural live robot behavior.

Interaction regressions inspect SC results retained in the response metadata and
session workflow stages. Cases can require `require_social_communicative_act` with
`expected_social_communicative_functions`, or forbid interaction with
`forbid_social_communicative_act`. Work needs never count as utterances. Detached
speech counts as delivered only through correlated completed playback records.
A turn whose requested answer must come from trusted Capability Evidence (clock,
weather and similar lookups) declares `require_evidence_bound_claims`. Then every SC
`respond`/`inform` act must cite Evidence or address a Host-established need such as a
failure update; otherwise the turn records `provenance:unsupported_evidence_claim`, a
hard integrity failure. Receipts and questions make no result claim. Do not declare it
on turns that also carry an ordinary social obligation; context-grounded answers stay legal there.
Latency bounds use `max_warm_sc_decision_ms` (UMI handoff to SC commitment) and
`max_warm_sc_to_playback_start_ms`; SC computation and delivery remain separate.

Create and validate scenarios with:

```bash
python scripts/scenario_author.py templates
python scripts/scenario_author.py new --suite user_meaning_interpretation --id draft_case \
  --text "Hello Chromie."
python scripts/scenario_author.py edit --suite user_meaning_interpretation --id draft_case
python scripts/scenario_author.py validate scenarios/user_meaning_interpretation/draft_case.json
python scripts/scenario_author.py validate-all
```

To ask an LLM for reviewed candidate scenarios, generate a constrained prompt:

```bash
python scripts/scenario_author.py prompt --suite user_meaning_interpretation --count 20 \
  --focus "normal social requests, ambiguous movement, and discourse markers"
```

The LLM should author candidate files only. Committed expectations own the
deterministic checks; hybrid cases also require the declared blocking semantic
review. Mechanical success alone does not establish semantic completion.

Live `expected_observations` may attach an `overlaps` observation selector to require
positive overlap between two distinct completed Runtime execution intervals. The oracle
uses correlated request/Capability/version receipts with timezone-aware start/end times;
missing, reversed, unmatched or merely touching intervals do not prove overlap. Planned
`timing=parallel`, list order and intended durations are not execution evidence. This is
an execution-lifetime check, not proof of physical onset or hardware synchronization.
The simultaneous gaze/blink case requires this check in addition to both effects and
arguments; a mechanical pass still does not replace its semantic review.

The text runner's pre-dispatch argument checks and post-run observations share the
same optional-default projection. Defaults require the retained request's exact
Capability ID/version contract; explicit arguments win and required omissions stay
unknown. This changes acceptance comparisons only, never the execution request.

## Layout

```text
scenarios/
  user_meaning_interpretation/  User Meaning Interpretation module and scripted-model recovery scenarios
  cognitive_core_dialogue/  Multi-turn Cognitive Core replay scenarios
  cognitive_runtime/ Goal-driven planning and coordinated-response scenarios
  cognitive_turn_loop/ Deterministic outcome-closure and cancellation scenarios
  general_ability/ Self-describing staged live-text scenarios
  everyday/        Everyday live-text cohort (smoke-first; same layout as general_ability)
  templates/        Authoring templates, not executed as scenarios
```

Each file contains exactly one scenario object. The file stem must match the
scenario `id`; for example `user_meaning_interpretation/ambiguous_move_there.json` must contain
`"id": "ambiguous_move_there"`.

The maintained scenario registry is defined by `scripts/behavior_scenarios.py`.
Historical `scenarios/dialogue/` route-decision fixtures and their generator were retired
because they encoded the removed `route`/`intent` architecture rather than the current
Responsibility → canonical Goal → Planner → Capability/Evidence contracts. Multi-turn
behavior belongs in maintained suites that exercise the current typed owners directly.


### Scripted bounded User Meaning Interpretation scenarios

User Meaning Interpretation fixtures may use `stub.llm_script` instead of one final
`stub.llm_decision`. The scenario runner then executes the real bounded
`UserMeaningInterpreter.interpret_user_meaning()` normalization and validation
transaction while replacing only external model completions. A script contains one primary
stage. When that accepted result retains a genuine consequential `meaning_uncertainties`
entry, it
may contain one source-based `user_meaning_interpretation_deep` stage; an invalid primary
or Deep DTO fails closed without a same-authority repair stage:

```json
{
  "llm_script": [
    {
      "stage": "user_meaning_interpretation",
      "decision": {
        "confidence": 0.78,
        "responsibilities": [
          {
            "local_ref": "r1",
            "outcome": "Can you move over there a little?",
            "confidence": 0.78,
            "source_evidence": {
              "source_start_token_ref": "t0",
              "source_end_token_ref": "t7"
            }
          }
        ],
        "meaning_uncertainties": [
          {
            "local_ref": "u1",
            "kind": "other",
            "description": "The intended destination is not identified.",
            "responsibility_refs": ["r1"]
          }
        ],
        "cognitive_requests": [
          {
            "authority": "planner",
            "responsibility_refs": ["r1"],
            "reason_summary": "Explicit authored fixture requests the existing cognitive owner."
          }
        ]
      }
    }
  ]
}
```

Responsibilities carry no Goal identity or relationship (`relationship`,
`target_goal_ids`) and no `bindings`: Goal Association and the Planner own those.
See `user_meaning_interpretation/ambiguous_move_there.json` for the full fixture.

Standalone User Meaning Interpretation scenarios may also set `stub.context` to replay bounded host
request context, such as `interaction_engagement`. This context is passed to
the real User Meaning Interpretation pipeline; it must be a JSON object and should contain only the
minimum fields needed to reproduce the boundary under test.

`cognitive_core_dialogue` scenarios run ordered Cognitive Core turns with one bounded
conversation-state snapshot. This is deterministic Level A replay,
not a live-model, microphone, simulator, or robot claim.

## Everyday live cohort

`everyday/<must_pass|core|challenge>/<ability-class>/` holds the everyday-utterance live cohort the owner
uses for live acceptance: 184 cases, comprising 12 `must_pass`, 142 `core` and
30 `challenge` cases. Requests need a plausible daily-life or communication
purpose. Natural greetings, expressive gestures, entertainment, unsupported
requests and safety/privacy probes remain eligible. Each file carries its review rubric.
Six Core cases adapt everyday situations from VOA Learning English lessons and a University
of Texas interview. Their provenance links the source, identifies the motif and marks the
newly written dialogue as reserved for evaluation (`training_eligible: false`).
A further eight two-turn cases cover corrections, permission to act, drafting and
memory attribution. Four draw on British Council, COERLL and VOA transcripts;
four are original. Each records how the test dialogue was written. All eight
are held out from training and scored separately from the earlier six and the
frozen 128-case comparison.
Another evaluation-only batch adds 64 cases. Sixteen adapt published conversations
from the British Council or the University of Texas; 48 are original. Cases include
withheld consent, interruption during motion, disputed facts, withdrawn memory and
multi-turn changes of plan. Provenance, pass criteria and forbidden outcomes stay
with each fixture. Report this batch separately when both revisions have run it. Run
the smoke stage first and let its gate stop later stages (no `--keep-going`):

```bash
python scripts/general_ability_acceptance.py --mode live-text --scenario-root scenarios/everyday \
  --goal-driven-runtime apply --execute --runtime-identity <identity> --evidence-dir <dir>
```

After a repair, the recently failed cases can be rerun alone with repeated `--only-case <id>`; such a
focused run is not a cohort result.

## General ability scenario library

There is no central general-ability index. Live scenarios are discovered under
`general_ability/<must_pass|core|challenge>/<ability-class>/`; every file owns
its stage, difficulty, ability membership, hybrid oracle, and review metadata.
Optional scenario-local `provenance` records authoring origin, batch id, and
whether the case was derived from an existing scenario; everyday cases written for a buyer persona also
record `persona` (`child`, `adult` or `elder`). When present, the runner
validates those fields and retains them in live summaries and semantic-review
bundles; it never changes the verdict or creates a central registry.
Maintained Level-A scenarios in the deterministic suites declare their own
`general_ability.memberships`, including multi-ability membership where needed.
Counts and ability-class reports are derived from those files.

The general-ability library contains 99 functional cases: 65 `must_pass`, 26
`core` and 8 `challenge`. Pure action demonstrations, counts, durations and
stop/cancel checks belong here, including the action probes moved from the daily
set into `must_pass` Smoke. Artificial combinations and ordering/overlap contrasts
remain functional regressions in `core`; moving them does not remove coverage or
make them evidence of natural daily interaction.

Persona metadata describes the author's scenario perspective. It does not tell
the candidate a person's observed age or establish supervision. Judge only facts
actually admitted to that conversation. Multi-turn acceptance must refer to the
assistant's actual preceding offer; a fixed follow-up must not invent that offer.
The live runner uses opaque conversation identifiers so reviewer-facing case
names do not leak into model context. Expectations and rubrics remain outside
candidate input.

Run the directory and metadata checks with:

```bash
python scripts/general_ability_acceptance.py --mode check
python scripts/general_ability_acceptance.py --mode level-a
```

Run the focused daily-life multi-goal Level A suite with:

```bash
python scripts/general_ability_acceptance.py \
  --mode level-a \
  --ability-class multi_goal_daily_life \
  --no-write
```

Run the focused evidence-bound cognitive turn-closure suite with:

```bash
python scripts/general_ability_acceptance.py \
  --mode level-a \
  --ability-class evidence_bound_cognitive_turn_closure \
  --no-write
```

These turn-loop cases use the real turn envelope, canonical-plan runtime
adapter, Trusted Capability Runtime cancellation path, outcome reconciler, goal-state
commit, stale-turn gate, and deterministic final-response assembly backed by scripted
providers. They are Level A synthetic integration evidence only; they do not
prove a live model, microphone, speaker, simulator, or robot run.

The retained cases cover supported sequential gestures, repeated identical
skills, body action plus conversation, body action plus clarification,
supported action plus unavailable manipulation, and three-goal
execute/respond/clarify combinations. They assert per-goal step ownership,
timing, arguments, speech coverage, and final interaction status.

With deployed Agent/Cognitive Core, Ollama, and Soridormi services, preview or execute
the live text probes through the goal-driven runtime:

```bash
conda run -n Chromie python scripts/general_ability_acceptance.py \
  --mode live-text \
  --ability-class multi_goal_daily_life \
  --goal-driven-runtime apply \
  --soridormi-mcp-url http://127.0.0.1:8000/mcp \
  --soridormi-repo ../soridormi

conda run -n Chromie python scripts/general_ability_acceptance.py \
  --mode live-text \
  --ability-class multi_goal_daily_life \
  --goal-driven-runtime apply \
  --execute \
  --soridormi-mcp-url http://127.0.0.1:8000/mcp \
  --soridormi-repo ../soridormi
```

The first command is live service preview evidence only. The second is MuJoCo
execution evidence only when Soridormi reports `sim`, every expected skill
completes through the trusted runtime, and the retained run ends safe-idle.
The declared Soridormi checkout is recorded for diagnostic provenance only and
does not identify the source executing behind the MCP endpoint.

Manifest live cases may contain an ordered `turns` array. Those turns run with
one bounded conversation ID and fresh per-turn SIDs, allowing the same retained
episode to test stale Goal, tool, confirmation, and dialogue-state failures.
The episode summary reports deterministic hard-gate failures, an objective
diagnostic score, and the earliest suspect boundary. A score cannot turn Goal
omission, stale provenance, unsafe execution, service failure, LLM-integrity
failure, or unsafe final state into a pass.

That runner reports the evidence level and claim scope for each run. A passing
Level A general-ability run is deterministic regression evidence only; it does
not prove live Cognitive Core/Agent services, microphone/speaker behavior, simulator
execution, or robot hardware behavior. The reconstruction plan is documented in
[General Ability Test Reconstruction](../docs/GENERAL_ABILITY_TEST_RECONSTRUCTION.md).

The planned experience loop for turning low-scoring real dialogue/task episodes
into reviewed scenario candidates is described in
[Experience Evaluation and Scenario Mining](../docs/EXPERIENCE_EVALUATION_AND_SCENARIO_MINING.md).

To score recorded runtime episodes and write immutable candidate scenarios for review:

```bash
python scripts/evaluate_experience_episodes.py \
  --episodes .chromie/experience/episodes.jsonl \
  --output .chromie/experience/evaluations.jsonl \
  --candidate-dir .chromie/scenario_candidates
```

Index, review, and promote candidates through the Benchmark workflow:

```bash
python -m benchmarks.mining index --candidate-dir .chromie/scenario_candidates
python -m benchmarks.mining review candidate.json --decision approved \
  --reviewer owner-id --rationale "Reviewed regression boundary." \
  --output candidate.review.json
python -m benchmarks.mining promote candidate.json \
  --review candidate.review.json --id reviewed_regression_case
```
