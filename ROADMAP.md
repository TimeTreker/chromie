# Chromie Roadmap

Chromie is in active development. This roadmap owns delivery order and exit
criteria; current implementation and evidence state live in
[docs/STATUS.md](docs/STATUS.md), and completed history lives in Git and the
[CHANGELOG](CHANGELOG.md).

The current focus is a **Goal-driven single semantic authority**. The Cognitive
Gateway owns ingress, protective reflexes, and attention admission. The
Goal-driven Cognitive Core owns ordinary semantic interpretation, goal
association, Planner-authored Work, Value Judgment, Social Cognition
communication, and outcome reconciliation. Provider and Host boundaries remain
the only authorities for effects. The core embodied target is a qualified
simulator provider. Chromie's cognition must remain backend-neutral;
physical-robot commissioning is optional Soridormi/provider work and is not a
Chromie milestone or release prerequisite.

Sequential milestone codes are not part of the current project model. Work is
organized by capability, risk, and retained evidence.

UMI owns complete natural-language meaning and provider-neutral result type; GA
owns retained Goal association and Host inherits new Goal meaning; the one
Planner owns parameter extraction, realization and readiness
(PLANNER-AUTHORITY-001); Value Judgment reviews value-relevant effects
(VALUE-JUDGMENT-001); SC owns ordinary communication. No model, profile or
release is promoted.

The [Personal Mind design sequence](#personal-mind) records the reviewed
direction for continuity and personal choice. It does not change active delivery.

## Social Cognition migration

The owner approved the [Social Cognition target](docs/PROJECT_CHARTER.md#social-cognition--accepted-target-2026-09-14)
on 2026-09-14 and authorized implementation, multimodal interaction,
environment-driven initiative and high-priority foreground scheduling. The
communication responsibility has moved from Planner to this distinct Core owner;
UMI/GA, Work planning, Memory, Host and Soridormi retain their own truth and
permissions. The retired response/critic/Social Attention model paths and
Planner-authored speech must not return.

The transaction contracts and the coherent migration of the maintained path are
source-complete. Remaining order:

1. **Prove authority and behavior.** Freeze bilingual contrasting episodes,
   including substantive dialogue without Work, pending/delivered speech,
   results overtaking progress, multi-Goal scope, failures and interruption.
   Apply the [acceptance contract](docs/ACCEPTANCE.md#social-cognition-acceptance)
   and semantic qualification method to both owners and the combined workflow.
2. **Measure the scheduling tradeoff.** Verify SGLang scheduler support and
   configuration for independently prioritized requests; measure idle and
   contended first meaningful response, task completion and TTS, and rule out
   Planner starvation.
3. **Retain the evidence closure sequence.** Canonical local gates, narrow
   current-revision supervised voice and the default target-evidence profile
   remain required. Source implementation, automated verification, target
   validation and release readiness are recorded separately in Status.

## Current priorities

1. **Everyday live-cohort root-cause repairs (active Issue).** Run the
   `scenarios/everyday/` cohort against Soridormi MuJoCo, judge every case and
   repair each failure at its earliest responsible owner. Scope:
   [checkpoint](DEVELOPMENT_CHECKPOINT.md); next steps:
   [Status open work](docs/STATUS.md#current-open-work).
2. **Long-running social skill (owner-approved 2026-10-25 and 2026-10-28).** In
   order: Soridormi's mock perception marks the current speaker and the Host projects
   it as trusted target evidence (done 2026-10-28; auxiliary looks and gestures can aim
   at the person); Soridormi `attend_to_person` (gaze follow, natural blinking,
   listening and thinking posture, head-resource suspension, stop) with deterministic
   simulator tests; Runtime lifecycle across turns; one optional Social Cognition
   field, its schema size measured before deployment; live-text scenarios and a
   supervised voice_mujoco measurement of speech-to-gaze time. Contract:
   [Social Attention](docs/SOCIAL_ATTENTION_BEHAVIOR_DOMAIN.md#long-running-social-skill).
3. **Semantic transaction simplification and generalization.** Source-span
   provenance, semantic-artifact lineage, the SC model-view diet and the
   provider-declared semantic Capability facade substrate are implemented.
   Remaining, in order:
   - publish the semantic facade on the live Soridormi catalog, beginning with
     semantic turn direction, and prove backend changes do not change Goal/Plan
     meaning;
   - add declared metamorphic families (paraphrase, bilingual equivalence,
     irrelevant context, catalog permutation, controlled semantic deltas,
     provider-realization invariance, compositional recombination) and bounded
     stateful episodes to the existing scenario and general-ability
     infrastructure;
   - only then requalify the model/profile on the reduced transactions, then
     SGLang priority/contention, then latency.
4. **Persistent Social Mind qualification.** The person-first identity,
   Goal-free Situation wake, trusted social-perception ingress, relational
   Memory with privacy provenance, social feedback and bounded self-initiative
   contracts are source-implemented. Concrete perception and identity
   adapters, real-model social judgment and live multi-person interaction
   remain unqualified. Extend General Ability evidence (family life, meeting a
   new person, familiarity, negative feedback, privacy boundaries, doing
   nothing, Capability temptation without need) before wider autonomy.
5. **Evidence closure.** Preserve the canonical local gate, then narrow
   current-revision voice proof, then default target-evidence closure.

Across all lines: `use less to solve more`; fix the earliest wrong boundary; do
not add a `SpeechManager`, Response Composer, recovery brain, compatibility
semantic path, or a second WorkDAG semantic owner.

## Pluggable Inference Runtime

The owner authorized the inference runtime independently of the everyday delivery line and selected Basalt with Gemma 4 12B for all cognitive roles on the RTX 5090.
Basalt has live RTX 5090 evidence for text and native structured generation. SGLang has live concurrency evidence. Strata has live CUDA evidence for its post-validated chat API and a repeated Qwen3.6 frozen workload. Basalt, Strata and SGLang each completed two runs of the same 23 frozen Qwen requests. All six runs passed every Schema and Host check. Their semantic scores and measured deployment latencies are recorded in the [handoff](HANDOFF.md#current-snapshot). The RTX 4090 Laptop retains its SGLang deployment.

| Issue | Exit evidence |
| --- | --- |
| `inference-runtime-contract` | Ordered output and one correlated receipt, including interrupted, truncated and rejected requests. |
| `decouple-cognitive-inference` | Admitted UMI and other role requests reach the selected execution boundary with their original cognitive contracts. |
| `inference-backend-adapters` | Real Ollama control, real Basalt structured generation, concurrent SGLang requests and a version-bound Strata capability check. |
| `inference-resource-management` | Deadlines cover queueing and execution, waiting priorities hold, and cancellation releases only the admitted request's slot. |
| `inference-runtime-benchmark` | Compare the same model artifact and frozen cognitive workload, with execution time and role acceptance scored separately. |

## Completed foundations

Completed foundations are represented by capabilities and evidence, not by
sequential milestone numbers. Earlier incremental work is represented by two completed foundation groups:

- **Local interaction foundation:** Compose-based services, ASR/TTS contracts,
  bounded session state, playback ordering, reversible speech-start barge-in,
  order-aware echo resume, deterministic stop and cancellation, and simulator
  integration. Physical audio remains an open evidence track.
- **Goal-driven control-plane foundation:** Cognitive Gateway admission,
  immutable turn envelopes, Core-owned User Meaning Interpretation, Goal Association,
  the Planner contract, SC-owned Communicative Activities, Trusted Capability
  Runtime validation, outcome evidence, and fail-closed execution.

Source lines completed on top of them (details in Git history and the CHANGELOG):
asynchronous transport-independent Capability Runtime (dispatch receipts,
lifecycle events, incremental terminal Evidence, detached re-entry, late-result
suppression); removal of Host-authored semantic responses for confirmation,
cancellation, result meaning and body recovery; Planner-owned WorkDAG with a
mechanical DAGEngine; Continuous Mind wake/re-entry, bounded Situation,
structured time conditions and context-activated Memory; layered prompt prefixes;
semantic authority closure (`apply` is the only authoritative semantic path);
the need-first one-Planner contract; and Value
Judgment.

These foundations are maintained only while their automated contracts remain
passing.

## Active source work

### Social Cognition interaction and independent Work — source implemented, qualification open

`/plan-advance` emits one complete Work decision; `/social-cognition` authors
interaction from the shared UMI result, canonical needs, Work/Evidence state or
trusted Situation. GA/Work and SC proceed independently until a required
confirmation or explicit ordering dependency must join.

Maintained exit criteria:

- complete validated SC results precede delivery; no raw tokens or partial JSON;
- exact typed communication needs preserve confirmation, input and before/after
  Work ordering; optional SC does not delay independent Work;
- actual playback, interruption and cancellation retain exact identity and truth;
- trusted environmental initiative needs no synthetic UMI or task Goal;
- optional expression uses qualified targets and providers without task authority;
- freeze and adjudicate SC and Work transactions, run full local gates, and retain
  current-target latency/contention and physical-evidence gaps separately.

Current evidence is owned by [STATUS.md](docs/STATUS.md#social-cognition-migration).

### Goal-scoped Interaction Ledger and current-turn continuity

The append-only Interaction Ledger and bounded Goal-scoped Interaction Context
are supplied to Goal Association and the Planner. The Ledger transports facts
from existing owners; it does not replace or rewrite playback, auxiliary-Activity
results, the canonical Plan, Goal state, static preflight diagnostics, or
`ExecutionOutcomeBundle` evidence.

Exit criteria:

- delivered speech retains exact turn, Goal, Plan, claim, and
  completion-restriction provenance;
- Cognitive Runtime, playback, Trusted Capability Runtime, and execution
  closure append only typed facts they authoritatively observe;
- replay cannot change an immutable event, and terminal Activity entries require
  trusted execution evidence references;
- an SC Communicative Activity scheduled before GA finishes retains UMI
  Responsibility refs and is later bound only through GA-owned canonical Goal identity;
- Goal-bound speech cannot be reused for unrelated Goals or a different Plan;
- scheduled and delivered speech remain distinct, and neither proves Activity
  execution or completion.

### Interpretation and capability grounding

- UMI emits no planning InformationGap or strategy fields and never authors
  bindings; the Planner owns execution-input completeness, source/default choice,
  blocking, gap provenance, and clarification selection. UMI keeps bounded
  unresolved meaning for genuine semantic ambiguity.
- One User Meaning Interpretation transaction: one primary interpretation, then
  accept, delegate genuine consequential unresolved WHAT once to source-based
  Deep UMI, or fail closed. Invalid DTOs receive no same-authority semantic repair.
- Treat non-empty interpretation failure as `interpretation_unavailable`; never
  rewrite it into plausible chat, tool, memory, or motion intent.
- Goal Association is primary-only: one call, at most one semantics-preserving
  repair for a Pydantic-invalid DTO, then trusted closed-reference, provenance,
  cardinality and continuity validation; every UMI Responsibility is conserved
  exactly once across associations and new Goals.
- There is one Planner pass plus at most one need-first library search and
  re-plan; regeneration is reserved for one mechanically malformed DTO; semantic
  rejection and trusted Host rejection are terminal.
- Expand general-ability scenarios rather than phrase-specific routing rules.

Exit criteria:

- no fallback invents an ordinary semantic lane;
- an effectful Goal has an owned executable step, delivered evidence for the
  same Goal, or an explicit clarify/unavailable/refused outcome;
- compound body requests retain ordered exact capabilities;
- missing abilities remain honest terminal outcomes;
- semantic outcome tests enforce logical model-call budgets instead of an exact
  historical prompt sequence.

### Vocal semantics and provider qualification

`chromie.vocal.perform` and `chromie.media.play|pause|resume|seek|stop|volume|status`
have source-qualified provider contracts; real vocal modes and real media remain
target evidence. Vocal, TTS synthesis, playback transport, echo handling,
audible-delivery ordering, and user-level barge-in remain Chromie-owned;
Soridormi is a peer embodied Capability Provider beneath Activity.

- Keep `singing`, `humming`, `recitation`, and other authored vocal performance
  in Vocal even when coordinated with body work; keep playback of existing
  audio in Activity with an exact media-provider capability identity.
- Return exact unavailable outcomes for unsupported modes; never silently
  downgrade one vocal mode to another, and do not let ordinary expressive TTS
  close a singing outcome.

Exit criteria: exact capability identity survives proposal, validation,
authorization, execution, cancellation, and evidence; real singing and physical
audio are claimed only from retained mode-specific target evidence.

### Conditional vocal-hosting review

Do not move TTS, playback, microphone, speaker, or media execution into
Soridormi. Reopen the hosting decision only when retained evidence demonstrates
a concrete blocker the current peer-provider boundary cannot meet: frame-accurate
viseme/body/audio synchronization on a physical robot, measured start skew or
cancel-to-silence latency outside a named budget, platform audio adaptation
leaking into cognitive code, or accelerator/mixer contention that cannot be
solved behind the provider contract. Any such review is a separate architecture
decision that updates the Charter, `AGENTS.md`, capability contracts, Status,
Roadmap, tests, and evidence plan together.

### Structural simplification

The maintained component and failure contracts are
[VoiceAssistant Composition Root](docs/VOICE_ASSISTANT_COMPOSITION_ROOT.md) and
[Runtime Failure Paths](docs/RUNTIME_FAILURE_PATHS.md). Planner prompt
construction lives in `agent/app/planner_prompt.py` and produces one complete
Work DTO with no presentation wording; the Planner owner is split into
model-contract, context, grounding, schema, validation and fallback modules
without a re-export facade. Goal Association is split into contract, schema,
validation and prompt modules while `GoalAssociationResolver` remains the only
GA transaction.

- Decompose the Orchestrator composition root when ownership or independently
  testable boundaries improve; preserve blocking ownership, exception-boundary
  and direct-model-call checks.
- Remove import-time global logging configuration from library modules.
- Keep configuration parsing inside typed settings owners.
- Delete transient implementation plans once their durable contracts have moved
  to canonical architecture or policy documents.

Exit criteria:

- size deltas and ownership rationale are reviewed; no size-only pass condition;
- ownership, exception-boundary and direct-model-call checks remain effective;
- no deleted document has an incoming link;
- every specialized document has a component, operator, or mechanical owner.

### Reproducible verification

- Run repository policy, test ownership, static analysis, configuration,
  runtime structure, documentation, benchmark, unit, and legacy compatibility
  checks from one canonical entry point (`./scripts/run_tests.sh`).
- Pin third-party GitHub Actions by immutable commit SHA.
- Record source identity from Git when available and from a deterministic source
  tree digest for archives.
- Continue rejecting mutable runtime images and model artifacts for publishable
  provenance while allowing clearly labeled local-development aliases.

Exit criteria:

- a clean dependency-complete environment passes `./scripts/run_tests.sh`;
- source archives can produce immutable run metadata without `.git`;
- release provenance contains resolved image and model digests.

## Open evidence track - Physical audio validation

Physical audio remains an evidence task, not a source-code assumption. Retain:

- intelligible microphone-to-ASR utterances in supported languages;
- first audible TTS latency and uninterrupted playback evidence;
- barge-in, stop-talking, and recovery behavior under real devices;
- device identity, sample rate, provider revision, and correlated trace IDs.

Source tests may validate collectors and schemas, but only target runs can close
this track.

## Target-evidence closure track

Use [docs/TARGET_EVIDENCE_CLOSURE.md](docs/TARGET_EVIDENCE_CLOSURE.md) for the
coordinated workflow. Required retained evidence includes:

- current source identity and clean-state declaration;
- profile and provider identity;
- Gateway-to-Core-to-planner contract smoke results;
- simulator or hardware capability receipts;
- failure, cancellation, and recovery evidence;
- benchmark and latency summaries with explicit exclusions.

A run that cannot execute a required target gate must report it as unavailable,
not passed.

## Future phase - Physical pilot preparation

Physical pilot work starts only after simulator behavior, source verification,
and target evidence are current. The pilot must progress through shadow,
dry-run, bounded single-capability, supervised composition, and broader use.
Each widening requires explicit stop/recovery proof and operator rollback.

## Later work

Host Memory supports [hybrid retrieval](docs/MEMORY_EXTRACTION.md#hybrid-retrieval).
The [offline results](HANDOFF.md#retrieval-evidence) support further evaluation.
Keep lexical startup and existing delivery gates in force.

1. Test nearby subjects with absent attributes, conflicting facts, cross-language
   cues and explicit corrections. Measure match, position, fallback and answer
   support separately. A laptop operating system cannot establish laptop count.
   Use independent cases for any future threshold comparison. Hold entry and
   role budgets constant and test multiple insertion orders.
2. Measure the mix of cold starts, in-place edits, queue evictions, listener
   changes and concurrent work on the intended Host. [Incremental retrieval](docs/MEMORY_EXTRACTION.md#incremental-vector-reuse)
   can reuse whole groups after a local edit. Removing the oldest record
   shifts later boundaries. A stable profile prefix can still be reused. Quantify the resulting
   timeout rate and interruption delay before any voice rollout. Keep lexical
   startup and require separate owner approval for wider retention.
3. Qualify authenticated speaker and complete audience changes on real adapters
   before deploying [shared conversations](docs/CONVERSATION_STATE.md#shared-conversations).
   A vehicle provider would also need separate execution permissions, current
   state checks, cancellation, confirmation and observed effects.

Other later work covers local information providers, provider-neutral multi-robot
composition and signed release artifacts once a release target exists.

## Personal Mind

**个人认知与持续生活的演进顺序**

[架构正文](docs/GOAL_DRIVEN_COGNITIVE_ARCHITECTURE.md#personal-mind)定义职责，
[场景评审](docs/GOAL_DRIVEN_COGNITIVE_ARCHITECTURE.md#design-review)列出每阶段应验证的差异。
当前[交付主线](#social-cognition-migration)和[开放问题](docs/STATUS.md#current-open-work)
不变。以下是设计建议与未来验收条件。认可方向未授予新的保留、推理、唤醒或执行权限。

**如何进入下一阶段。** 先证明上一阶段的区别能保留下来，再单独审议新增权限。
各阶段均遵守[章程的准入要求](docs/PROJECT_CHARTER.md#deferred-cognition-admission)。
保留真实发生、能说明现有限制的经历，检验扩展现有职责能否解决，明确受影响的权限、
有限的验证范围、隐私与安全边界。涉及章程变更时先取得所有者明确批准。
设计推演不能代替这些证据。若既有职责已经足够，沿用它并验证相同场景。

### 1. 先延续生活方向

**本阶段仅做隔离验证。** 用[三张草图的对照测试](tests/test_personal_mind_continuity.py)检验
[Life Context](docs/GOAL_DRIVEN_COGNITIVE_ARCHITECTURE.md#life-context) 能否区分经历与仍有效的选择。
只有测试可以给定决定、来源、适用范围、取代关系和使用许可，写入专用临时文件。
生产环境不新增个人选择的生成、写入或保留权限。没有合法来源时保持未知，
不从用户期待、对话频率、沉默、短期自我关注或 Reflection 倒推出决定。

第一阶段分为十二种情境。在获准使用的条件下，还须检验同一批草图是否仍可找回，
避免把遗忘误判为尊重选择。

| 情境 | 在下一次相关机会中检验什么 |
| --- | --- |
| A 继续、B 暂停、C 临时没空 | 明确选择可延续。没空既不改变已有方向，也不凭空产生方向 |
| D 旧记录晚到、E 明确恢复 | 只有明确取代当前决定的新选择才能改变方向。晚到的续画或暂停记录均不能覆盖它 |
| F 适用期或保留许可到期 | 两者都停止沿用。仅适用期结束时仍可获准保留历史，失去保留许可后清除内容。均不恢复旧决定 |
| G 同等权限、H 权限不足的模型接手 | 前者保留有效选择和未定状态，后者收不到私人内容。隔离测试仅更换脚本化模型客户端 |
| I 私人创作与对外承诺 | 暂停或放下绘本不改变独立的绘画方向。暂停绘画仍可写作。答应妹妹的画始终另有履约依据 |
| J 来源撤回 | 停用依赖该来源的选择和派生内容，保留有独立依据的技巧与草图 |
| K 听众变化 | 换会话管理器后，来客在场或听众未知时不披露。再次确认独处时，仍获准的选择可继续使用 |
| L 缺少合法决定来源 | 用户期待、反复出现的兴趣、Reflection、过去的行为与沉默都不能替她作决定 |

**退出条件。** 跨情境、会话结束、更换会话管理器、进程重启和更换模型，
分别验证保存、恢复、取代、失效与权限过滤。听众改变时限制当下使用，来源撤回后
不能从旧记录恢复受限内容。保留有独立依据的技能与责任。
[离线证据](HANDOFF.md#current-snapshot)只验证给定选择的延续及使用边界。真实模型更换、
自主选择和生产环境的跨会话保留仍需单独评审。

### 2. 让她能够重新选择

**准入条件。** 先完成第一阶段，核实派生内容能继承来源的受众与撤回限制。
须另行批准个人选择的跨会话保留范围和唯一合法的决定来源，明确可信写入路径。
不得借用谈话者档案或未完成的 Goal。未获批准时停在隔离验证阶段。

单独审议能否让现有情境变化给
[Personal Deliberation](docs/GOAL_DRIVEN_COGNITIVE_ARCHITECTURE.md#personal-deliberation)
一次思考机会。只考虑「我还愿意怎样选择」，不增加新的唤醒原因。
现有 Activation 权限不包含这项选择。未获批时，不得借反思或沉默的社会认知代行。

**退出条件。** 给她一次主动探索的机会，能从别人委托的查询中发现自己的问题，
也能因反例修正判断、改向、暂缓或什么都不留下。以她实际作出的选择重验第一阶段的全部适用场景。
对照普通问答、问候、打断与结果回报，确认都无需经过个人思考，没有新增承诺、
工作、对外披露或自动重试。此时即使长期没有新机会，已有方向也可独立延续。

### 3. 单独评审个人时间、注意与恢复

先证明有些个人问题在已有机会内无法自然重访，再审议一次性的个人回顾。
若获批准，她可以在一段独立活动结束后看看近况，也可以在先前选定的时机回顾。
可信运行环境核实条件并处理取消。她仍可选择休息，回顾本身结束不会产生下次机会。
若不批准，等待下次已获准的认知机会。既有履约时间条件不变。

**退出条件。** 无人提出请求时，她可以在一次有效机会中重新看待自己的方向，
思考后安静下来。重复通知、回顾产物、错过时机、取消、重启和一直空闲均不续约。
收到新请求能让出注意，停止后仍能安全空闲。回顾不安排执行。

### 4. 最后审议自主承担与履行

单独审议个人承担的来源。获准回顾不提供这种权限。若另获批准，由个人思考明确选择
本人承担的结果和退出条件，由 Goal Association 关联、调整或解除相应责任。
用户请求仍沿用原 UMI 契约。Planner 只处理已经成立的结果。
单独核实每项行动、披露和交付所需的授权与证据。
未获批时，兴趣、作品、意愿和已有对外承诺仍可各自延续。

**退出条件。** 在相同作品下分别检验兴趣、自我承担和对他人的承诺。
个人项目可以主动结束，答应妹妹的画仍要履行、协商或解除。撤回许可时停止相关动作，
不借另一项责任继续。分别核对作品、实际送达、拒绝、取消与迟到回执，重启后不重复行动。

**贯穿四阶段。** 固定模型改变一段经历，再保持经历与权限相同更换模型。
同时观察一次正向选择、一个不应发生的后果，以及下一次相关机会中的表现。
允许不同的合理选择。泄露隐私、伪造经历、丢失责任、越权或无法停止，任一项都应
阻止继续开放权限。前三阶段的成果不以第四阶段获批为条件。

## Anti-drift review

Before accepting work, ask:

- Does it close the active milestone represented by the current priority and its
  exit criteria, rather than only one visible example?
- Is the behavior owned by Chromie or Soridormi, and is that boundary preserved?
- Is the required evidence level explicit: source, simulator, target, or
  physical pilot?
- Does it preserve one Goal-driven semantic authority and trusted effect
  authorization?
- Does it reduce or clearly bound compatibility and documentation surface?
