# Chromie Development Checkpoint

This is the stable resume boundary: active Issue, implemented contracts, evidence limits,
repairs and owner decisions. Replace it on delivery. [STATUS](docs/STATUS.md#current-open-work)
owns the ordered open-work list; [Handoff](HANDOFF.md) owns volatile identities/commands.
History belongs in Git and [CHANGELOG](CHANGELOG.md).
The current focus remains Goal-driven single-authority architecture.


## Pluggable inference runtime

This branch includes the evaluated runtime from `1d1788def`. The RTX 5090 working startup profile routes every cognitive role and warmup to one two-slot Basalt 0.7.1 service running Gemma 4 12B FP8. The startup cherry-pick preserves this branch’s role prompt and response Schema. The frozen semantic and citation adjudication passed 23/23 in each of two rounds at 2.638 s and 2.639 s median, with 9/16 context controls passed. The explicit outcome Qwen candidate passed 21/23 and 12/16 respectively. Retain the historical prompt, packets and receipts with that result. The main-based isolated startup completed a real Basalt warmup. Seven paired simulator cases measured whole-turn latency on the shared RTX 5090. Cognitive qualification and physical voice evidence remain open. The [five runtime issues](ROADMAP.md#pluggable-inference-runtime) remain independent of the everyday delivery line.
For Basalt's bounded positional literal arrays, the adapter expresses each permitted
length as a closed tuple. The role schema remains the validation authority.
Two frozen Planner replays and the focused joke-before-wave simulator turn passed.
The SC prompt now distinguishes replay of an existing same-turn question from a distinct act.
The Basalt adapter also preserves required members of bounded string arrays in any order.
The integrated runtime retains two-slot Basalt with Gemma 4 12B. Muted turns
preserve requested physical work. For two assigned outcomes the primary
Planner now considers both before placing speech relative to Work. The live
observer checks every linked task playback interval against the matching
execution receipt. Acknowledgements, incomplete playback and gaps between
spoken chunks cannot satisfy the temporal contract.

Independent episodes on the local MuJoCo fixture now start at a verified
pose. Host teardown releases its sustained attention run. A refused
pre-dispatch action has a zero-length decision interval. The primary
Planner summarizes a single assignment before fixing the activity count,
and SC selects the message count for one completed result even when it
has several receipts. The dedicated pair and strict cohort both completed
the three-second gaze and two blinks concurrently without waving.

The 285-case diagnostic used the same frozen inputs, two slots on each
side, unchanged weights and isolated scene resets. Agent `52ab186c6012`
completed 21 focused cases followed by an independent 285. Strict results
were 15/21 and 195/285 against 17/21 and 211/285 on `149a361c79b6`.
There were 20 hard failures. No interrupted cases contributed to either run.

See the [handoff](HANDOFF.md#current-snapshot).

Reusing identical slot choices
in the Planner cut native timing-contract construction from 25.33 to 1.29 seconds
on the reconstructed three-responsibility workload. The original and repaired
requests produced identical contract and wire bytes. This measures CPU
construction. The [handoff](HANDOFF.md#current-snapshot) tracks live outcomes.

For a simultaneous request with a useful but incomplete physical alternative,
the approved behavior is to explain the unavailable effect and ask about
performing the remainder. A proposed walk must stay pending until the person
agrees. The branch connects the primary Planner output to the existing
scope-bound Host authorization. The revised live scenarios require the pending
request IDs, speech, and safe idle. The original paired fixtures remain frozen.

The Host now waits for each ordered chunk to release the speaker before timing the next. A 48.56 s captured seven-chunk story previously exceeded the single shared wait despite ongoing playback. Focused replay qualifies all chunks on the exact attempt and still withholds completion on a stalled chunk. A fresh simulator story (4bc3950f) played all ten narrative chunks with no failure notice and ended idle.

On replay, eleven retained observations with zero scheduled and zero played speech had counted a test notice as completed. The acceptance observer now requires recorded playback or a correlated successful speech receipt in older evidence without a playback log.

Two additional main follow-ups rejected a Social Cognition request on a character
estimate. Replaying the complete messages with the deployed pack's tokenizer
and chat template placed both within the 65,536-token budget. The adapter checks
the serving count and both limits before admitting an estimated overflow. The canonical local gate including 4,529 regressions and 177 benchmark tests passed.

The owner's five-layer diagram is embedded in the [Charter](docs/PROJECT_CHARTER.md#pluggable-inference-runtime).
The runtime resolves the logical model and its declared execution capabilities before dispatch. It owns request admission, the lifecycle and receipts. Each role still owns the
meaning of its output. Keep model, inputs, role budgets and adjudication fixed
when qualifying a backend. The retained 23-case before/after runtime migration comparison on SGLang with Gemma had zero newly failing cases and 12 shared semantic failures. The change adds one deployment key
(`AGENT_INFERENCE_CONFIG`, inventory 395 to 396), one request-runtime
architecture term, one supplied SVG and no new Markdown document. One binding map covers the
candidate engines in place of separate per-engine role variables. See [Handoff](HANDOFF.md#current-snapshot) for
observed identities and verification commands.

## Active Issue — everyday live-cohort root-cause repairs

The owner accepted the [Personal Mind design direction](docs/GOAL_DRIVEN_COGNITIVE_ARCHITECTURE.md#personal-mind).
Life Context carries the choices that still apply. Personal Deliberation
owns reconsideration. Memory retains experience and personal knowledge.
[Stage 1](ROADMAP.md#personal-mind) covers scenarios A–L in isolated tests.
The fixture accepts supplied decisions with explicit predecessors, checks
applicability separately from retention and rejects stale records after
expiry or withdrawal. Temporary unavailability and untrusted observations
leave existing choices or uncertainty intact. An independent promise
survives a change in personal direction. Fresh managers, a spawned process
and scripted recipients exercise continuity and disclosure. The offline
[handover checks](tests/test_personal_mind_handover.py) follow the existing
Social Cognition path to the serialized Basalt request and intercept HTTP
before transmission. In the [direct questions](HANDOFF.md#current-snapshot),
both local models initially treated an unavailable count as zero.
Social Cognition now distinguishes recorded amounts, decisions and gaps
when an answer is due and no work decision is pending. Its instructions
explain a choice label only after disclosure. The Host gains no authority
to infer meaning. On the 34 frozen cases, proposals satisfying the
answer criteria increased from 44/102 to 102/102 across three model
passes. These were synthetic cases seen during tuning.

The first linked comparison met 59 of 72 answer requirements. Older
delivered speech displaced current decisions in ten cases. For linked
direct recall, [Social Cognition](agent/app/social_cognition.py) now
quotes a bounded copy of already disclosed self records with the
interpreted question. It reads each fact independently. The next comparison
met all 156 answer requirements. Six accurate answers remained pending.
Each left an open count Goal. On one follow-up, Goal Association continued
that Goal for a different question and requested more speech.

For recall alone, truthfully reporting the limit of memory can fulfill
the need. If no self experience or choice is visible after disclosure,
the primary instructions now distinguish that answer from a receipt or
a clarification. Social Cognition owns coverage. The Host still requires
the matching need, responsibility and completed delivery. Pending work
keeps its existing rules. [The final comparison](HANDOFF.md#current-snapshot)
met both content and coverage criteria for all 168 answers across the
linked conversations and all 102 single-turn answers. In 48 turns with model-based Goal Association,
all 48 fresh direct Goals closed after simulated completion. The 24
follow-ups inherited no open Goal and requested no extra speech. No
interrupted replay closed a Goal. This closes the isolated Stage 1
evaluation. Personal choices remain confined to tests.

The [local audience regressions](HANDOFF.md#current-snapshot) now pass for
both writers. Short-lived interests inherit the intersection of grants on
selected Memory. Reflection lessons are restricted to the original speaker.
The Host captures the speaker before result planning. Unknown speakers grant
no access. Late results cannot cross managers or conversation resets.
A validated personal fact withdrawal now retires dependent short-lived
Memory and blocks late writes. Independent evidence for the same content
survives with its own audience and expiry. The [local checks](HANDOFF.md#current-snapshot)
cover session and protected profile sources. This grants no new persistence
for personal choices. Retain an originating episode and review existing
owners, privacy and safety under the Charter admission rules.
The [month-long scenario](docs/GOAL_DRIVEN_COGNITIVE_ARCHITECTURE.md#month-long-scenario)
connects all four stages. Four Stage 1 paths now cover days 7–30 and later
retention deadlines. A pause can survive loss of a story or become unknown
depending on its support. The drawing promise stays open in either case.
The [approval proposal](ROADMAP.md#approval-proposal) separates
the choice authority, admission through Activation, retention, trusted
writes, Charter review, delivery priority and qualification scope.
The owner granted a branch-specific exception for isolated Stage 2
admission review and offline controls on `chromie/personal-mind-architecture`
(G and H, milestones 2.0–2.2). The existing delivery priority remains in
force for integration. A, B and F1 are conditional on [Charter admission](docs/PROJECT_CHARTER.md#deferred-cognition-admission).
D and E specify a future design. C and F2 await review after 2.2.
No deployment, UMI change, production retention, independent scheduling
or physical execution is included.

[Current evidence](HANDOFF.md#current-snapshot) leaves admission open.
A temporary interest expiring as designed does not establish a lost
choice. Retain a real episode before introducing Personal Deliberation.
The two-subject review set has had no deliberation calls.

Stage 2.1 remains open. The [Social Cognition change](agent/app/social_cognition.py)
on `dbd498bf8` addresses a reproduced sensitivity to bookkeeping timestamps
and session IDs in direct answers. On the disclosed model copy, preserve
source grouping and relative recording order. Quote multiple attributed
experiences in creation order with their original turn references. Keep
the activation ranking intact. The Host still binds the full snapshot,
checks disclosure, enforces expiry and removes withdrawn support.
No change to the semantic authority, call count or durable retention.

In the [offline comparison](HANDOFF.md#current-snapshot), changing only the
administrative fields now yields identical requests for each of eight
tile questions. The 32 replays improved from 29 to 32 correct. All eight
water controls passed. With real Host state under fixtures, linked use
recovered from 7/8 to 8/8. All 16 lessons and 32 answers passed. Source
grouping and chronology alone left an error. The short quotation with
turn references was also needed in the tested series.

Next compare examples and explicit rules for the four remaining Mandarin
street corrections. Independent answers held at 28/32 and 38/56, with
only one fully correct response to eight refuted guesses. Reflection
held at 62/62 and 15/16. An English assignment history still produced an
entry. Require all controls before qualification.

Keep Goal-driven single-authority ownership, the 28 role budgets and the
owner-approved memory lifecycle. Preserve the current interpretation of
WHAT, Goal identity, Planner ownership of Work and SC ownership of wording.
The personal record belongs to the current speaker. The Host checks the
record identity, version, source evidence and delivery before applying a
proposal. The [memory lifecycle](docs/MEMORY_EXTRACTION.md) keeps at most
eight events per retained record, each with an operation and the Host
commit time. A correction keeps the replacement. A withdrawal removes
the former key and content. A later voluntary fact has a separate identity.

## Resume point — Planner grounding and cross-session safety

Previously two open Goals restored withdrawn content even when the
profile no longer included it. The Host now filters the original and
update source turns in task retention, history, discourse and model
projections. Runtime still sees the original work for cancellation and
version checks. Filtering a shared source may hide unrelated details in
that turn. Per-file replacement cannot guarantee cross-file crash atomicity.
These protections apply to application memory. Keep private traces separate.

Primary and deep interpretation now put the current source and its
citations before contextual material, independent of envelope presence.
The existing guidance on one person's update and its privacy condition
stays immediately before responsibility construction. The first-turn
layout matches the 211/285 reference. The active profile guidance position
differs from that reference. Retain both the gesture omissions and the
memory grouping failures as controls. SC can quote a short replacement exactly. At delivery
it distinguishes the current withdrawal from a later question using
the projected event source. Planner grounds accepted work separately
from possible offers. Its ordered dependencies and alternatives have
tighter constraints. The Basalt adapter shares repeated definitions after
tuple lowering. No additional model decision or training was introduced.

SC and the Host preserved the current name, two habitual preferences
and a dated withdrawal without the withdrawn value in both simulator
runs. The 40 fresh requests had the right speaker record. The separate
consecutive correction probe predates this revision. The first reply
in 271 overpromised. In 274 value review was missing in both runs and
only the focused answer recommended an adult.

Soridormi preserves zero forward velocity and declares integer repetition
counts. Its live catalog supplies preconditions, limits and resource facts
to the Planner and eligible SC projections. The Host supplies attention
limits. Weather measurements distinguish observation and forecast. No
new semantic decision or model invocation was added. Reviewed offline
request freeze 54 retains the existing reference answers and assertions.
Chromie's canonical local gate and all 45 Level A checks passed after
that refresh. Local verification leaves the simulator failures open.

Review of the 36 strict losses identified five rejected substitutions
among six full-run timing conflicts. The SC revision awaiting live verification binds
the existing fitting ability requirement to the providers admitted by each
native timing alternative. The Host retains its per-action identity check.
All 45 full-run Evidence re-entries had zero method candidates. Neither
full run showed a passive method projection. The selection view can now
use verified acquisition scope from the same Goal's provider. The original
Goal remains intact and the model decides whether to use a method.

The nine matching UMI outputs also had matching GA outputs. Five plans
listed ordinary speech as missing and three changed the selected movement,
including two in both groups. The other failures involved a read-dependent
answer, a proposed unobserved object and a claimed search service. The
current assignment separates built-in speech from external needs without
duplicating provider constraints. SC now receives a bounded copy of the
current question with its receipts or the Planner's limitation facts.

The owner authorized publishing each local branch and integrating all branches
into main after local checks. The integrated source combines `aab37efbe`,
SC `f748c99ee`, [offline tools](scripts/finetuning/README.md) `4911c7d42`
and Host context and Memory `81fdfe884`. Preserve the one-service RTX 5090
startup and keep SGLang candidate comparison isolated. The combined local gate, Level A and all 6,000
offline workflows passed. The nine-case live comparison remains open.
The configuration inventory grew from 397 to 404 keys, with three simulator
settings and four offline tool settings. The public boolean count remains one.
The offline tool README brings Markdown files from 98 to 99. Keep its
operator commands there and the core reading path at 15. The retired
RTX 5090 SGLang startup overlay stays removed. No model training, promotion or deployment.

[Memory retrieval](docs/MEMORY_EXTRACTION.md#hybrid-retrieval) defaults to
lexical ranking. Optional local semantic scoring runs off the Host event
loop, rechecks audience and revisions, and reuses only complete unchanged
batches. In-place corrections and withdrawals retire affected vectors by
record ID. Fallback cues come from projected user history. A ranking match
does not establish answer support or authorize a disclosure. Retain the
current role budgets and keep speaker and audience verification with the Host.
See the [local evidence](HANDOFF.md#retrieval-evidence) for limits.

The adjacent Soridormi provider changes are local and
their separate identity must be checked before using the previous setup.
The candidate is unqualified. The provider suite also retains a Dockerfile
assertion failure reproduced on clean `a49a87f`. The six dedicated services
are stopped. Retain the single debug bundle and both isolated score sets.

Follow the [evidence](HANDOFF.md#retained-evidence),
[current open work](docs/STATUS.md#current-open-work) and
[resume commands](HANDOFF.md#resume-and-verify).

## Owner decisions in force

- One close-time summary may recover a missed enduring self-fact from the original user
  utterance. Validate this independently, retain provenance and respect withdrawals.
- Keep complete WHAT-only UMI, Planner HOW/Skills, SC expression and model/budgets/rules.
  The owner authorized local integration and local verification. Keep training,
  online inference, simulation, physical audio, hardware and release paused.
- Pure action demonstrations are functional tests and remain in Smoke; artificial
  compound/ordering probes remain functional Core. Daily scenes need plausible life
  or communication motivation. Do not remove failed cases to raise reported quality.
- Current keep-going completes diagnosis but waives no hard gate. Next general repairs
  follow STATUS in existing owners; global cardinality/meaning/lifecycle changes require
  an explicit concrete amendment. The owner capped this comparison at eight optimization iterations.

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
  LLM-integrity failures remain hard gates. The current owner-authorized diagnostic run uses
  keep-going to retain all cases without treating those failures as passes.
- A person beyond the head's turning range is looked at by turning the body first, inside
  Soridormi (owner decision 2026-10-20). A standalone `look_at_person` turns on a walking
  arc at the slowest gait pace, because pure in-place yaw barely turns this gait. It keeps
  0.5 m clearance and never turns during a locomotion overlay.

## Next work

Ordered next work and blockers: [STATUS — Current open work](docs/STATUS.md#current-open-work).

Claim boundary: no qualified cohort, no physical evidence and no release. Do not
claim a native semantic pass or behavioral improvement beyond the judged runs.
