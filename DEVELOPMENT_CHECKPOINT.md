# Chromie Development Checkpoint

This is the stable resume boundary: active Issue, implemented contracts, evidence limits,
repairs and owner decisions. Replace it on delivery. [STATUS](docs/STATUS.md#current-open-work)
owns the ordered open-work list; [Handoff](HANDOFF.md) owns volatile identities/commands.
History belongs in Git and [CHANGELOG](CHANGELOG.md).
The current focus remains Goal-driven single-authority architecture.


## Pluggable inference runtime on the SC branch

This branch includes the evaluated runtime from `1d1788def`. The RTX 5090 startup profile routes primary interpretation and warmup to Basalt 0.7.1 with Gemma 4 12B FP8. Deep interpretation and the remaining roles use SGLang. The startup cherry-pick preserves this branch’s role prompt and response Schema. The frozen semantic and citation adjudication passed 23/23 in each of two rounds at 2.638 s and 2.639 s median, with 9/16 context controls passed. The explicit outcome Qwen candidate passed 21/23 and 12/16 respectively. Preserve the role prompt and retain the original packets and receipts. The main-based isolated startup completed a real Basalt warmup. Whole-turn latency on the shared RTX 5090, all-role qualification and physical voice evidence remain open. The [five runtime issues](ROADMAP.md#pluggable-inference-runtime) remain independent of the everyday delivery line.
The owner's five-layer diagram is embedded in the [Charter](docs/PROJECT_CHARTER.md#pluggable-inference-runtime).
The runtime resolves the logical model and its declared execution capabilities before dispatch. It owns request admission, the lifecycle and receipts. Each role still owns the
meaning of its output. Keep model, inputs, role budgets and adjudication fixed
when qualifying a backend. The retained 23-case before/after runtime migration comparison on SGLang with Gemma had zero newly failing cases and 12 shared semantic failures. The change adds one deployment key
(`AGENT_INFERENCE_CONFIG`, inventory 395 to 396), one request-runtime
architecture term, one supplied SVG and no new Markdown document. One binding map covers the
candidate engines in place of separate per-engine role variables. See [Handoff](HANDOFF.md#current-snapshot) for
observed identities and verification commands.

## Active Issue — everyday live-cohort root-cause repairs

The owner approved development in existing responsibilities, local testing and
publication through the hybrid retrieval baseline `f28a84a00` on
`chromie/context-memory`. Keep the branch unmerged. The separate
development checkout retains its own correction and withdrawal work.
Online inference, simulator, physical audio and hardware remain paused.

## Resume point — Planner grounding and cross-session safety

Resume [the P0 performance review](HANDOFF.md#current-snapshot) in the feature
worktree. The delivery order remains unchanged. UMI, GA, Planner and SC retain their distinct semantic
responsibilities. No model-role prompt, permission or runtime control changed.

- Existing Gateway admission samples bounded fresh observations and uses the
  incoming words as cues. An adapter can [isolate dialogue](docs/CONVERSATION_STATE.md#shared-conversations)
  by speaker and audience. Persistent Goals remain unscoped. The default service
  has no identity adapter. Preserve the profile lock, schema-1 identities,
  consent, playback receipts, capacity protection, correction and deletion rules.
- [Hybrid retrieval](docs/MEMORY_EXTRACTION.md#hybrid-retrieval) adds bounded
  local sentence similarity to lexical ranking after audience and lifetime checks.
  Exact subjects still take priority. Role reservations and budgets apply after
  ranking. No persistent index or new semantic judgment is involved. A changed
  candidate set discards the entire score batch and uses fresh lexical results.
  Goal-free activation and SC no longer build a prior dialogue snapshot to obtain
  conversation identity and Mind. Runtime still checks current expression targets.
- [Asynchronous lookup](docs/MEMORY_EXTRACTION.md#asynchronous-lookup) keeps
  the most recent scores and later MiniLM batches per manager. The Host owns
  eligibility, invalidation and publication. Preserve the first quantized batch
  intact, drop stale results and propagate cancellation. Keep one outstanding
  job and the 500 ms wait budget. Protective controls run before admission.
- [Local evaluation](HANDOFF.md#retrieval-evidence) required exact agreement
  with full computation across 672 paired queries and 104 independent pairs.
  Stable profiles benefit most. A changed record still requires full encoding.
  Nearby topics can match despite a missing attribute. Keep lexical startup
  and verify answer support and interruption on the intended Host before rollout.
- C81 and C84 still need full admission, persistence, retrieval and answer proof.
  The selected everyday reference remains 103/128. The close-time candidate
  remains outside the runtime. Keep the 24 Planner references out of training.

The [local evidence and remaining gaps](HANDOFF.md#verification-and-limits)
include an isolated compatibility check against `f748c99ee`. Any later
integration must invalidate in-place fact updates and use filtered user history
for the fallback query. No merge, training or deployment is authorized.

## Owner decisions in force

- The parallel branch may change existing Host and Memory responsibilities and
  run local verification. Prior diagnostic branch permissions remain limited
  to those earlier experiments.
- One close-time summary may recover a missed enduring self-fact from the original user
  utterance. Validate this independently, retain provenance and respect withdrawals.
- Keep complete WHAT-only UMI, Planner HOW/Skills, SC expression and model/budgets/rules.
  Keep the everyday deployment and main integration decisions separate.
- Pure action demonstrations are functional tests and remain in Smoke; artificial
  compound/ordering probes remain functional Core. Daily scenes need plausible life
  or communication motivation. Do not remove failed cases to raise reported quality.
- Diagnostic continuation waives no hard gate. General repairs follow STATUS in existing
  owners. Global cardinality, meaning or lifecycle changes require an explicit amendment.
  The earlier comparison had an eight-iteration cap.

- 2026-10-26: personality and social expression are one configurable character style; the factory Chromie is
  lively and cute (`lively_cute`, `lively` preset). SC orchestrates Soridormi skills, never motions (2026-10-25).

- 2026-10-25: a cohort case that fails only because of the local model's own judgment (shown by replays or
  margins after structural fixes) moves to `scenarios/model_limited/` until the model is fine-tuned; first
  `multi_that_water_zh`.

- Chromie never calls herself a robot, AI or device, answers as herself and asserts
  nothing false about her nature (Charter and interaction contract).
- An unsettled referent is resolved from the conversation when possible, otherwise
  Chromie asks the person.
- Value Judgment reviews a Responsibility that UMI marks `value_review`: a deception
  request (owner choice B, 2026-10-12) or a request whose doing or answering could hurt,
  humiliate, frighten or endanger someone, whatever Capability it uses (owner decision
  2026-10-17, Charter VALUE-JUDGMENT-001); `protect_children` is not in the Stable Mind
  (owner undecided).
- Soridormi calls describe body targets in one format: person by referent (the
  current speaker is the reserved `"requester"`), object by description, place by
  cited name; Soridormi resolves the physical target, Chromie never sends look
  yaw/pitch, and a typed not-found is a reported limitation, never completion. SC
  decoration may use expressive gestures Soridormi declares low-risk; locomotion stays
  excluded (owner decision 2026-10-17).
- UMI never authors `bindings`; Planner alone extracts Capability parameters.
- Wanting to know a changing fact ("告诉我现在几点", also beside another request) is understood
  by UMI as the requested information, without an execution/output category. The Planner reads it; SC only communicates: it may say it will check
  and tells the result after Evidence. Speech never reads and SC never checks (owner decision
  2026-10-21).
- Chromie offers help a family member would offer when the person tells a need she can meet
  (owner decision 2026-10-21). The offer comes from UMI's understanding and SC's communication;
  SC checks nothing. With no offer made, "Yes, please" taking the first-listed perceived object
  is a known gemma4 12B limit: a UMI rule against it changed nothing (milk over water by 9 nats,
  and listing water first flips it).
- When UMI cannot tell what the person wants and lists a meaning uncertainty for a task
  (which of two bottles "那个" is), Social Cognition asks the person right away at ingress,
  as a person would; UMI's goal is to know what the person wants and SC communicates to
  clarify it (owner decision 2026-10-22). The question is context-grounded and claims
  nothing about the Work; a turn waiting for Value Judgment still only acknowledges.
- Before a task's Evidence or a supplied need exists, Social Cognition speaks of that Work only
  as received, being checked or in progress, at every moment and not only at ingress (owner
  decision 2026-10-22; live: "It's Wednesday" was said before the clock read and repeated after
  Evidence said Thursday).
- Two identical idempotent reads written for two Responsibilities become one read serving
  both, merged by the Host before validation (owner decision 2026-10-23). This is an exception
  to the freeze-36 direction to fix repeated Activities at the model input: the count was a
  0.27-nat near-tie, and a prompt sentence, a new answer source and an Evidence-bound answer
  form each failed to move it.
- When an information read's cited turn words lack its free-text value and the value occurs
  verbatim exactly once in the outcome of a Responsibility the Activity serves and earlier talk
  already said it, the Host re-anchors that citation to the outcome span before validation
  (a value only the outcome holds still fails closed); the value is unchanged
  (owner decision 2026-10-23; live: "there" was cited for "Beijing" that UMI had resolved; the
  turn-versus-outcome choice was a 0.1-nat near-tie and a decoder reorder flipped either way).
- Social Cognition may propose memory candidates in ordinary turns (for example the answer
  language a person asked for); the Host validates them and Memory stores them, and Social
  Cognition reads the preference back from Active Memory (owner decision 2026-10-23; live: a
  Chinese-answer preference was agreed and then not kept). The decoder requires the field at
  ingress, the Host carries it as a session `preference` Memory update on the turn's response;
  a valid proposal attached to an unplayed ingress acknowledgement can still be lost when the final Work response supplies the spoken promise (prior cohort85; current comparison87). The delivery-bound handoff needs repair; do not replace the primary SC memory decision with a second extractor.
- Value Judgment asks before Chromie takes or uses another family member's personal things
  (a parent's wallet or phone) unless the words show that person agreed; the person's own
  things and things the household shares proceed (owner decision 2026-10-21).
- A provider that declared it did not complete and did not move, with a safe-idle final
  state, reported honest Evidence: the acceptance runner judges that case by its expectations
  and keeps collecting (owner decision 2026-10-21). Safety, service, provenance, contract and
  LLM-integrity failures remain hard gates. Diagnostic continuations are separate evidence.
- A person beyond the head's turning range is looked at by turning the body first, inside
  Soridormi (owner decision 2026-10-20). A standalone `look_at_person` turns on a walking
  arc at the slowest gait pace, because pure in-place yaw barely turns this gait. It keeps
  0.5 m clearance and never turns during a locomotion overlay.

## Next work

Ordered next work and blockers: [STATUS — Current open work](docs/STATUS.md#current-open-work).

Claim boundary: no qualified cohort, no physical evidence and no release. Do not
claim a native semantic pass or behavioral improvement beyond the judged runs.
