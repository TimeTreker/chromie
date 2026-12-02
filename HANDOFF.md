# Chromie Handoff

This file owns the volatile operational snapshot. [STATUS](docs/STATUS.md) owns current
four-axis state/open work; [Checkpoint](DEVELOPMENT_CHECKPOINT.md) owns stable decisions.
Replace current facts; history remains in Git and [CHANGELOG](CHANGELOG.md).


## Current snapshot

The evaluated worktree used `codex/sc-context-budget-failure-notice` at parent
`83970ef7b` in `/home/chromie/github/chromie`. The retained main comparison is
`55f5587d4`. Agent source digest is
`99e408978e12e48b6d727db8ba370f9425a53aef4d0fd3b82f864efa13f74d21`.
The common run identity is `93fdc49c38bd563200d4c3a8402343b44124811e56f73f4968408f58a18c4b35`.
Gemma 4 12B revision `707f0a3b8a3c7ad586ed01e27eafbad8a27dd0f7`,
Soridormi `a49a87f68`, effective role models and 28 budgets matched.
The original Agent image `sha256:f9138d8641f0` was restored and all six
test services stopped. Resume from the feature commit containing this handoff. Its parent
`83970ef7b` retains the 99/128 comparison.

## Retained evidence

The current local evidence root is `.chromie/acceptance/sc-ingress-delivery-20261202/`.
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

```bash
set -e
cd /home/chromie/github/chromie
proof=.chromie/acceptance/sc-ingress-delivery-20261202
cat "$proof/live/full/exits.json" "$proof/extension-resume/focused/exits.json"
cat "$proof/实时归因.md" "$proof/原始对话复核.md"
cat "$proof/128例实时复核.md" "$proof/扩展79例实时复核.md"
python -m pytest -q tests/test_social_cognition.py tests/test_planner_streaming_commit.py
python scripts/check_repository_policies.py
./scripts/run_tests.sh
python scripts/check_docs.py
```

Inspect the existing primary inputs and delivery receipts before another live run.
The feature retains eight main-only misses and five losses against the previous
feature. The original dialogue, extension evaluation, voice and hardware work remain
open for qualification.
