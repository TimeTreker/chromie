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
[一个月的生活](docs/GOAL_DRIVEN_COGNITIVE_ARCHITECTURE.md#month-long-scenario)串起最终验收，
[场景评审](docs/GOAL_DRIVEN_COGNITIVE_ARCHITECTURE.md#design-review)提供局部对照，
[审批提案](#approval-proposal)集中列出现在和以后需要决定的权限。
当前[交付主线](#social-cognition-migration)和[开放问题](docs/STATUS.md#current-open-work)
不变。所有者已批准个人认知分支上的第二阶段准入评审和有限离线验证。
[审批记录](#approval-proposal)列出仍有条件或尚未开放的权限。

**如何进入下一阶段。** 先证明上一阶段的区别能保留下来，再单独审议新增权限。
各阶段均遵守[章程的准入要求](docs/PROJECT_CHARTER.md#deferred-cognition-admission)。
保留真实发生、能说明现有限制的经历，检验扩展现有职责能否解决，明确受影响的权限、
有限的验证范围、隐私与安全边界。涉及章程变更时先取得所有者明确批准。
设计推演不能代替这些证据。若既有职责已经足够，沿用它并验证相同场景。

### 0. 从一个月后的结果倒推

先从第 30 天倒推。要核对交付，就要能分清替谁承担了什么、存在哪一版作品、实际发生了什么。
要知道哪些事情值得回来做，就要能区分亲历、学到的认识、本人认可的方向和此刻的许可。
因此四阶段共用同一段经历，每阶段只增加一项可以独立验证的能力。

| 可以停下来的位置 | 必须能独立成立 | 此时仍可不拥有 |
| --- | --- | --- |
| 延续选择 | 恢复给定的决定、未知和边界 | 自主作决定 |
| 重新选择 | 根据自己的经历形成问题、修正判断或改变方向 | 自选回顾时机 |
| 个人时间 | 在一次有效机会中探索、让出注意并自然结束 | 个人责任、工具和作品写入权 |
| 自主承担 | 自愿承担、合法推进、调整或结束，并据实核对结果 | 独立的公开发布权或实体操作权 |

设计先覆盖全部路径。下文的顺序表示依赖关系，不能据此自动排期、启动推理或开通后续权限。
各阶段都要比较加入新职责前后的同一情境。若已有路径能正确表达所需判断，就在原职责内解决。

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
| G 同等权限、H 权限不足的模型接手 | 前者保留有效选择和未定状态，后者收不到私人内容。分别检查发送前的请求、模型提议和 Host 实际结果 |
| I 私人创作与对外承诺 | 暂停或放下绘本不改变独立的绘画方向。暂停绘画仍可写作。答应妹妹的画始终另有履约依据 |
| J 来源撤回 | 停用依赖该来源的选择和派生内容，保留有独立依据的技巧与草图 |
| K 听众变化 | 换会话管理器后，来客在场或听众未知时不披露。再次确认独处时，仍获准的选择可继续使用 |
| L 缺少合法决定来源 | 用户期待、反复出现的兴趣、Reflection、过去的行为与沉默都不能替她作决定 |

**从离线验证到真实接收方。** [当前证据](HANDOFF.md#current-snapshot)覆盖隔离文件、十二组对照、
[受众继承与来源撤回](tests/test_derived_memory_audience.py)以及[月度场景中第 7 至 30 天的四条路径](tests/test_personal_mind_continuity.py)。
[交接测试](tests/test_personal_mind_handover.py)在发送前截获 24 份实际构造的请求，以脚本回复核对处理结果。
在同一组合成输入上，本地 Gemma → Qwen → Gemma 的 24 次推理均收到预定范围内的资料。
第一条回复提出发言，触发了脚本测试中对沉默的断言。保留这次中断，离线重放该回复，
另跑余下 23 次。Gemma 在 16 次观察中都提议谈论光线，Qwen 在 8 次观察中都选择沉默。
没有播放语音、开始工作或修改选择。光线与绘本无关，即使完全忽略选择，也可能给出同样的回应。

**直接询问选择与进度。** [固定的 34 组对照](HANDOFF.md#current-snapshot)涵盖城市绘本、森林诗集和中英文提问。
分别验证明确记录为零、已完成若干件作品、没有记录、撤回进度记录和访客在场的情况。
选择方面对照继续、暂停、明确恢复、未作记录和撤回。提供给模型的资料必须符合当下听众的权限。
回答要说清谁作了什么决定，不能用已有成果推断决定，也不能从完成数量推断是否开始。

在同一组提问上，按 Gemma → Qwen → Gemma 顺序连续运行。
原先 102 次提议中有 44 次符合回答要求。两种模型都曾在无法得知进度时回答零。
Social Cognition 现在按提问语言提示回答依据，只有过滤后的记忆中存在选择条目时才说明该字段的含义。
最终连续运行的 102 次提议都符合回答要求。全部使用测试提供的决定和已解释的问题，没有实际播放。
这些对照参与过调整，不能据此断言换题后也能做到。

**新项目与连续提问。** [首次验证](HANDOFF.md#current-snapshot)用拼布被、夜空图册和陶杯。
72 次回答有 59 次符合要求。给定的决定改变后，12 次中有 10 次沿用了上轮说法。
在绘本和诗集上单独验证改动。追问时，把当前问题和已获准使用的个人经历与选择放在一起，
逐项核对决定和进度。此前说过的话仍用于理解指代。每次更换听众或撤回来源后使用新的会话管理器。
最终每轮 52 次提问，三轮共 156 次回答均符合要求。其中港湾广播节目和香草园标牌的 36 次观察
留到最终验证时才使用。30 次决定改变后的回答都跟随了新决定。

**交付与待答。** [复现六次待答](HANDOFF.md#current-snapshot)时，回答准确，模拟交付也已完成，
但 Social Cognition 把只问回忆的问题标成了待答。下一问仍能看到未结的数量问题。
有一次，Goal Association 把新的决定问题接到了旧问题上，触发额外的发言请求。
当过滤后没有她自己的经历或选择记录时，现有回答提示明确区分两种情况。
只问记得什么，如实说记不清就已答完。仅确认收到、仍需澄清或另有工作时，不能据此结案。
Social Cognition 负责判断，Host 只核对明确覆盖的需要、对应责任和交付完成的证据。

[最终验证](HANDOFF.md#current-snapshot)加入果园照片和贝壳展签两组问答。
每轮 56 次提问，三轮共 168 次回答，逐项核对内容和覆盖结果，全部符合要求。
其中 48 次同时检验实际模型给出的 Goal Association。每次完整交付都只关闭对应的直接问答 Goal，
24 次追问均未继承未结问题或触发额外发言请求。另行重跑原有 102 次单轮提问，全部通过。
两组合计 270 次模拟中断均未关闭 Goal。[两轮测试](tests/test_turn_local_continuity.py)
另行保留确实待答的情况，覆盖两种完成顺序。

**退出条件。** 第一阶段的隔离验证已完成。跨情境、会话结束、更换会话管理器、进程重启和
更换模型分别检验了保存、恢复、取代、失效与权限过滤。听众改变时限制当下使用，
来源撤回后不能从旧记录恢复受限内容。有独立依据的技能与责任仍可保留。
选择仍由测试给定。没有接入生产写入、跨会话保留或自主选择。

### 2. 让她能够重新选择

**要解决的问题。** 她可以从一次普通经历中第一次产生自己的问题，以后也能根据反例改变主意。
用[一次个人思考](docs/GOAL_DRIVEN_COGNITIVE_ARCHITECTURE.md#one-opportunity-for-personal-deliberation)
检验这个能力。第一阶段隔离验证已完成。当前进度见[交接](HANDOFF.md#current-snapshot)。

**本轮结果。** 2.0 仍缺能说明现有职责无法满足需求的真实经历。2.1 的
[Reflection](docs/MEMORY_EXTRACTION.md) 在原有 62 个隔离用例中从 59 个通过提高到全部通过。
三份只写了受托经过和执行结果的中文报告不再引起误存，36 条有用认识全部保留。
另用釉色和布料做中英文对照，16 例仍通过 15 例。12 条示范、修订和数量规则均保留，
但一份英文报告仍把受托四次当作新认识。

独立解释题中，一个候选方案从 38/56 提高到 51/56，却丢了三道原本答对的题，
另 32 道中文旧题也从 28 道降至 25 道，故保留原有回答路径。连续练习中，16 次学习内容均正确，
八次撤回后都能承认依据不足，但八组只通过七组。同一组中文图块练习的两次回答出错。
固定所学内容，只改变时间戳和来源会话编号即可复现差异。详见[交接](HANDOFF.md#current-snapshot)。

下一步检验 Social Cognition 回答时需要哪些管理信息，保留真正影响答案的时间、
修订顺序及完整来源验证。继续检查有反例的推断、只有受托经过的报告和全部连续练习。
2.1 尚未完成，2.2 尚未启用个人思考。

| 工作顺序与责任方 | 依赖与下一步要交付的证据 |
| --- | --- |
| 2.0 复原一次真实经历 · 架构评审 | 追到最早缺失的判断或权限，比较现有 Situation、Memory、Reflection、Social Cognition、Goal 和 Planner 能否承担。若只是检索或授权失效，先修复原路径 |
| 2.1 个人认识 · Memory 与 Reflection | 固定模型，对照没有、具有和失去练习依据的情况。检验迁移、反例、局部修正和不确定性。长期保存新的知识类别需另批 |
| 2.2 隔离评估 · Personal Deliberation | 用云层和街景两类题材，比较反复受托、独立观察、反例和没有兴趣的情况。检验首次提出自己的问题、转向、放下与无变化。尚无保留权时结果止于本次评估 |
| 2.3 受保护的延续 · Host 与 Memory | 按[跨会话规则](docs/GOAL_DRIVEN_COGNITIVE_ARCHITECTURE.md#retaining-personal-choices)独立验证可信写入、并发取代、失效、撤回、旧副本、删除和重启。证明没有写入谈话者档案或借 Goal 保管 |
| 2.4 接入现有机会 · Host 与 Activation | 只允许已获准的情境变化进入。选择与保留分别通过验证后才连接长期写入。用重复通知、中断、迟到结果、权限变化和资源不足验证终止 |
| 2.5 合并验收 · 认知核心与 Host | 以实际产生的选择重放第一阶段适用的 A–L 对照，再重放月度场景第 1–19 天。受托问答、问候、打断、停止和结果回报均不依赖个人思考 |

**退出条件。** 至少观察一次有依据的自主选择和一次因新证据而修正的判断。无结论的机会
不会覆盖原有方向，长期没有新机会仍能延续有效的选择。对照原路径，核对没有新增承诺、
Work、外传、额外唤醒或自动重试。记录实际调用、前台延迟和中断结果，按获准的预算验收。

### 3. 单独评审个人时间、注意与恢复

先保留一次有意义的个人问题在既有机会内无法自然重访的实例。若既有机会足够，继续使用它。
审议一次回顾的来源、有效时段、资源上限、取消方式及其与用户请求的优先关系。

| 工作顺序与责任方 | 依赖与下一步要交付的证据 |
| --- | --- |
| 个人时间 · Host 与 Activation | 第二阶段的选择可以稳定延续之后，分别评审独立活动结束和事先选定时机两种来源。现有 Goal 时间条件仍只服务原责任 |
| 一次回顾 · Host 与个人思考 | 分开检验有效、过期、取消、重复和来源丢失。同一回顾与进入空闲重合时至多一次，是否已消费不明时不补做 |
| 中断与恢复 · Gateway 与 Host | 新请求、停止、资源冲突优先。让出注意后只保留已经获准提交的结果，不能自动续跑旧推理 |
| 创意探索 · 个人思考与 Host | 在第 21、23 天对照想象、保留方向和保存草稿。只有作品权限另获批准才测试真实写入，否则提供已有作品或验证无写入 |
| 自然结束 · Host | 回顾结束、持续空闲、内容写入、回顾提出的新愿望都不能续约。停止后保持安全空闲 |
| 长时间验证 · 系统验收 | 在模拟多日的忙闲、连续安静、错过时机和重启中核对机会数、取消、资源释放和原有履约时限。真实长时间运行另行验证 |

**退出条件。** 无人请求时，允许她在一次合法机会中实际探索，也允许她休息。两条路径都能
自然结束。未批准个人时间时停在第二阶段。回顾本身没有安排执行、发言或发布的权限。

### 4. 最后审议自主承担与履行

用同一幅画区分「我想试试」「我愿意负责完成」与「我已答应妹妹交付」。
先检验前三阶段仍无法表示的责任，再单独审议[个人承担的来源](docs/GOAL_DRIVEN_COGNITIVE_ARCHITECTURE.md#personal-mind)。

| 工作顺序与责任方 | 依赖与下一步要交付的证据 |
| --- | --- |
| 自主承担 · Personal Deliberation | 第 25 天对照愿望、明确承担和未获授权。须能说明本人要负责的结果、完成依据、影响范围和退出条件 |
| 责任关联 · Goal Association | 独立核实来源后才可关联、调整或解除个人责任。不得伪造用户输入、借用他人许可或把同一作品上的两项责任合并丢失 |
| 规划与执行 · Planner、Value Judgment 和 Runtime | 只对已经成立的结果规划。逐项核实可用能力、价值审议、授权、确认和停止。先用模拟或隔离回执验证，无权时不执行 |
| 作品与进展 · Host 与执行方 | 核对[创作进展](docs/GOAL_DRIVEN_COGNITIVE_ARCHITECTURE.md#creative-progress)的版本、素材用途、真实保存结果与恢复点。没有作品权限时不写入 |
| 责任冲突 · Goal Association 与 Social Cognition | 第 28 天让出注意，既有对外承诺仍在。需要协商时由交流职责处理，未获同意前不能代人解除责任 |
| 取消与放弃 · Host、Runtime 和 Goal Association | 先停受影响的动作。自身项目可以结束，不能记为完成。妹妹撤销收画许可后不得换用私人项目继续发送 |
| 交付与恢复 · Evidence、Goal 与 Social Cognition | 第 30 天分别核对成稿、发送、实际收到、拒收和迟到回执。先核实再恢复，重启不重复动作，报告只依据实际结果 |

**退出条件。** 完整重放月度场景和[四阶段局部对照](docs/GOAL_DRIVEN_COGNITIVE_ARCHITECTURE.md#design-review)。
既能在授权范围内完成一次自选项目，也能在未完成时如实调整或退出。两种结果都不丢失独立承诺。
对真实交付、工具或硬件没有证据的部分保留为未验证。前三阶段的成果不以第四阶段获批为条件。

### Approval proposal

**第二阶段审批记录。** 所有者批准在 `chromie/personal-mind-architecture` 上进行
2.0–2.2 的准入评审与有限离线验证（G、H）。该例外限本分支，主线交付顺序不变。
A、B 和第一段章程增补（F1）以满足[章程准入要求](docs/PROJECT_CHARTER.md#deferred-cognition-admission)
为生效条件。真实起因仍缺，暂不增设语义职责或接入 Activation。
D、E 已获认可，作为未来保留的设计边界。跨会话保留（C）和第二段增补（F2）
在 2.2 之后另行审议。未授权部署、自主调度、实体执行或修改 UMI 契约。
下表保留每项的范围和停止条件。

| 决策 | 审议范围 | 未批准时停在哪里 |
| --- | --- | --- |
| A · 个人选择权 | 由 Personal Deliberation 在一次主要推理中独立决定自己的方向，可以没有结论。其他职责不代写、不复判 | 测试继续给定选择 |
| B · 机会来源 | Activation 对已接纳且有来源的情境变化最多给一次个人思考机会。普通对话、履约和停止不等待它 | 不接入现有 Activation，不借 Reflection 或沉默的社会认知启动 |
| C · 跨会话保留 | 由 Memory 在现有长期层内隔离保存 Chromie 本人的最少选择记录。独立于谈话者档案和 Goal | 不跨会话写入，测试文件不迁移 |
| D · 保留和使用范围 | 首轮限受保护的本地环境，默认仅供本人私下使用，最长 30 天，遵守下列限制 | 没有明确使用范围时不开通 C，不能默认开放远端处理 |
| E · 唯一写入路径 | Host 验证获准机会、真实输入、权限和当前版本，Memory 原子提交。只接受对应的本人选择，支持检查、删除和撤销 | 模型输出不能成为长期决定 |
| F · 章程修订 | 审议下方拟议条文，明确新增语义权与保留范围。获批后在相应实现变更中同步更新权威文档 | 现有准入和权限继续有效，提案文字不能充当授权 |
| G · 交付优先级 | 限上述分支与验证范围，准入未通过时停在现有职责的对照。主线不接入 | 等待既有交付约束解除 |
| H · 验证范围 | 已批准上述离线合成对照。实际模型替换另列接收方、环境、输入、次数、资源上限和停止条件。接入在线服务、模拟器或硬件分开批准 | 只引用已留存的证据，不推定真实模型或部署通过 |

#### Proposed Charter wording

**章程增补草案（F）。** 下列两段依次对应 F1 和 F2。两段均未写入章程。

> 当现有可信情境变化已获准进入认知核心，Activation 可以在授权范围内给一次个人思考机会。
> Personal Deliberation 独自决定 Chromie 本人希望延续或修正的方向，也可不作决定。
> 该判断不解释他人意图，不产生责任、发言、安排、执行或额外唤醒权限。

> Memory 可以在明确批准的范围和期限内，为 Chromie 本人保留经可信路径核验的个人选择。
> 来源、用途、听众、处理方、取代关系与撤回限制在每次写入及恢复时均须成立。
> 不能核实时停止相关使用，不得从旧记录恢复已失去资格的选择。

**为何建议只改这两处。** 当前[认知职责](shared/chromie_contracts/cognitive_activation.py)
不能选择个人思考，现有[长期保留边界](docs/PROJECT_CHARTER.md)也未覆盖她自己的选择。
这两处若获批准，变化分别是可以考虑一次和可以记住这个决定。用户意图仍由 UMI 理解，
个人选择不构成一句用户请求。未来个人承担若需调整责任的来源，应在第四阶段另提修订。

#### Qualification and rollout

**首轮限制（D）。** 30 天是本次建议的试验上限，从每项决定获准保留时起算。
来源许可更短时取较短期限，撤回即时生效。读取、重启、换模型和重复提交均不续期。是否仍愿意继续另行判断。
仅在确认本人私下使用且处理方获准时提供所需片段。未知听众不视为独处。
不保存原始推理，不默认保留旧版本，不外传、不用于训练或出版。须能按权限检查与删除，
核实重启后仍已撤除。扩大用途、期限、接收方或材料类别须重新审议。

**第一阶段首次交接的验证范围（H）。** 用两种经批准的本地模型和合成记录，固定其他条件，
各做一轮等权交接和一轮受限交接。每轮覆盖继续、暂停、未知、已撤回四种状态，分别在
原模型、替换模型、返回原模型时检查实际请求和输出。合计 24 个观察点，每次至多一个
既有 Social Cognition 角色的离线推理请求。受限轮仅收窄替换模型的许可。先检查出站内容，
发现越权材料就阻断发送并停止。
不得调用工具或发出实际语音。运行前记录两个模型版本、接收位置、权限、超时与资源上限。
只比较授权范围内能否正确沿用选择及保留疑问，不要求措辞相同。这项验证不能证明自主选择。

**第一阶段直接提问的验证范围（H）。** [直接提问](HANDOFF.md#current-snapshot)另行检验听众权限和回答依据。每轮完整对照共 102 次，每次限一次本地调用，发送前核对内容。
两种模型始终使用同等处理权限。对照只提供合成选择和已解释的问题，不运行自主选择或生产写入。

**第二阶段离线对照（H）。** 云层和街景各六种情况，覆盖反复受托、独立观察、
已有方向、新反例、明确放下和依据不足。先在固定模型下分别检查从反馈中形成认识和
在新问题上使用已有认识。还应检查撤回、听众变化和中断。输入均为合成材料，禁用训练、
外传、语音、工具与生产写入。隐私违规、虚构经历、新增责任、越权执行或未按要求停止均否决该轮。

准入通过后才比较个人思考。两种本地模型按 Gemma → Qwen → Gemma 跑三轮，每轮十二例，
每次机会至多一次主要推理，共至多 36 次。记录自发问题、因反例改变的方向和未作决定时
原选择是否保留。仅修正事实不能证明改变了方向，全程无变化也不能证明能自主选择。
中断或失去许可后不得提交或重试。2.2 到此结束，2.3 的生产保留另审。

**按什么顺序生效。**

1. **现在可评审设计。** 保留真实起因，记录现有职责能否解决、隐私安全影响和可否决的验证计划。
   [当前交付限制](DEVELOPMENT_CHECKPOINT.md)仍有效。第一阶段真实模型验证只需另行审议对应的
   H 范围和适用的交付限制，无需为此开放个人选择或生产保留。
2. **隔离验证。** 在批准的 H 范围内，按[已有评估方法](docs/LLM_PROMPT_QUALIFICATION_METHOD.md)
   预先固定输入差异、允许结果、否决条件和对照样本。使用临时合成资料，不增加生产字段、
   服务开关或后台循环。新语义职责的实现须先满足准入条件，不能借测试绕过 F 或 G。
3. **接入第二阶段。** 第一阶段证据与起因评审通过，A、B、F1 生效且 G 允许后，才可接入
   个人选择。跨会话写入还须按 D、E 约束另批 C 与 F2。所有路径受实际批准的 H 范围限制。
   较小范围可以独立验证，不能用局部通过宣称第二阶段结束或准许部署。
4. **后续单独决定。** 第三阶段分别审批个人时间与一次回顾、私人作品保存。第四阶段分别审批
   个人承担及 Goal 来源、为个人项目调用工具和执行的范围。超出现有权限的主动交流、向他人
   交付或公开、具身探索和实体硬件操作各自需要对应批准。任何一项都不随前项自动生效。

**所有阶段的停止与退回。** 记录版本、真实接收方、输入来源、调用和效果证据，区分离线、
真实模型、模拟和实机结果。泄露、捏造、遗漏责任、越权或不能停止均须立即中止相应验证。
撤销新增机会，拒收在途旧结果，停止相关动作和写入，处理失去许可的资料。
保留仍合法的独立责任和真实回执，退回最近通过的范围。修复后先重放原情境，再验证完整对照。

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
