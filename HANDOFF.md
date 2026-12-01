# Chromie Handoff

This file owns the volatile operational snapshot. [STATUS](docs/STATUS.md) owns current
four-axis state/open work; [Checkpoint](DEVELOPMENT_CHECKPOINT.md) owns stable decisions.
Replace current facts; history remains in Git and [CHANGELOG](CHANGELOG.md).


## Current snapshot

The diagnostic feature is `codex/sc-context-budget-failure-notice` in
`/home/chromie/github/chromie`. The evaluated worktree was based on
`ed80ec147`. Main's retained comparator is `55f5587d4`. The bound feature
Agent source digest is `ac72d3639a71985d1cae603ae40f1104dd433e591914ce8ffa2f82ce04a1850f`.
The common runtime identity is `6d59f2705ecdd70581317424018335d39aeeaa46f1205c6cd4fd3af0ce00b6cc`.
Gemma 4 12B revision `707f0a3b8a3c7ad586ed01e27eafbad8a27dd0f7`,
Soridormi `a49a87f68`, all role models and 28 budgets matched the comparator.
Both complete cohorts returned test exit 1, retained a debug bundle and ended
safe-idle. The original Agent image `sha256:f9138d8641f0` was restored and
the six test services stopped. The source remains unqualified for release.

## Retained evidence

The current local evidence root is `.chromie/acceptance/planner-validation-20261201/`.
The shared comparator is under `.chromie/acceptance/fair-main-branch-20261116/qualified-v2/`.
Raw local artifacts include private prompts and are kept outside Git.

- `核验报告.md`, `union-edges.json` and `all-historical-wire.jsonl` document
  the validation timings, 3,584 structural combinations and 421 archived wires.
  `decision-experiments.json`, `final-results.jsonl` and `实时核验.md` record the
  failed variants, preserved controls and same-input production decisions.
- `lineage-recorder-proof.json` reconstructs five archive failures, their five
  successful repairs and five rejected tampered controls. `original-main-branch.json`
  links the ten original utterances and the corresponding replies. The final
  console reported both milk and water but delivered water after offering milk.
- `validated/端到端逐例比较.md` and `validated/失败归因.md` cover all 128 common cases
  and the 29 without full delivery. The feature passed 99 versus 94 on main.
  `validated/扩展79例.md` covers the separate current library, 46 complete,
  14 partial and 19 failed. `validated/{full,library79}/exits.json` binds
  stable sources and services. Each sibling `bundle.log` records its own bundle.
- `validated/branch-supplemental-receipts.json` contains the deferred C42 blink.
  Main and feature issued 986 and 1,065 recorded unique model calls respectively.
  Ingress SC chose deliberation nine times on main and 86 times on the feature.
  The local logs retain timestamps and actual repeated speech in both arms.
- `validated-canonical.log` and `validated/level-a/summary.json` contain the
  canonical gate and the 45 Level A ability checks on this code.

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
proof=.chromie/acceptance/planner-validation-20261201
cat "$proof/validated/full/exits.json" "$proof/validated/library79/exits.json"
cat "$proof/validated/端到端逐例比较.md" "$proof/validated/失败归因.md"
cat "$proof/实时核验.md" "$proof/validated/扩展79例.md"
python -m pytest -q tests/test_planner_streaming_commit.py tests/test_intent_only_handoff.py tests/test_cognitive_runtime_coordinator.py
python scripts/check_repository_policies.py
./scripts/run_tests.sh
python scripts/check_docs.py
```

Inspect existing primary inputs and delivery receipts before authorizing further
optimization. The feature's aggregate advantage coexists with eleven main-only
passes, higher repeated speech and unresolved long-term memory writes.
