# Chromie 中文指南

本文是中文入口，不重复维护完整配置、API 和操作命令。项目目标以
[PROJECT_CHARTER.md](PROJECT_CHARTER.md) 为准，当前状态以
[STATUS.md](STATUS.md) 为准，里程碑以 [ROADMAP.md](../ROADMAP.md) 为准。

## 项目目标

Chromie 是一个本地优先、实时、可中断、可审计的语音与具身技能控制平面。
理解项目时，可以沿着同一个用户目标追踪四个问题。

```text
用户想要什么？    原话、已交付的对话、相关记忆和当前环境 → UMI
还有什么要做？    GA 关联目标，Planner 规划工作，SC 独立决定怎样交流
现在能否行动？    当前目标、权限、必要确认、资源和执行条件 → 可信执行
实际发生了什么？  执行回执与播放回执分别回流 → 更新相关任务和交流
```

例如，用户说“好啊”，要结合上一句实际说完的提议来理解。用户接受听取
建议时，给出建议就可以满足请求。用户接受关窗时，说“我去关”仍然留下
一项未完成的工作。能否马上执行还取决于权限和当前条件，能否报告完成
则取决于执行证据。

按[架构设计](GOAL_DRIVEN_COGNITIVE_ARCHITECTURE.md#end-to-end-design)
先确定各环节的职责，再贯通可执行和应当等待的两条路径，最后用具体场景
验证不同表述、打断和环境变化。详见[演进顺序](../ROADMAP.md#architecture-review-order)。

上层交互契约应同时适用于 MuJoCo 和未来实体机器人。语言模型不能看到或产生
原始电机、关节、力矩、执行器数组或总线命令。

## 职责边界

已批准的目标架构加入 **Social Cognition（社会认知）**：把与人的交流作为
有独立价值的认知职责，投入必要的注意力和计算资源。UMI 负责理解本轮意思，
GA 负责目标连续性，Social Cognition 负责是否、何时以及如何交流，Planner
负责行动规划。交流可以是深入讨论、必要的问题、进展或结果，也可以是沉默。
它们共享对话、相关记忆、目标和真实任务状态；并行推理不产生两套事实或人格。

SC 也可理解为面向人的交流与互动规划：读取同一套目标，跟踪待回答的问题、
交流承诺和需要交代的结果。它可以由可信的环境变化触发，无须先出现 UMI 输出。
表达包含语言、文字和能力允许的身体动作；用户明确要求的动作仍是 Planner
负责的目标任务。快速交流的推理调度优先级高于普通行动规划，深思仍使用有界预算。

SC 已接入普通对话、必需交流、结果回流和可信环境唤醒：所有面向用户的
Communicative Activity 都由 SC 生成，Planner 只返回 Work 和交流需求，旧的
Planner 生成话语路径已退役。当前版本的端到端与延迟验证仍未完成。详见
[权威定义](PROJECT_CHARTER.md#social-cognition--accepted-target-2026-09-14)、
[迁移时序](COGNITIVE_TURN_LOOP.md#social-cognition-lifecycle)和
[当前状态](STATUS.md#social-cognition-migration)。下文的已实现功能和历史证据
不能替代 SC 主流程、音频和实体机器人的验证。

Chromie 负责：

- 麦克风、VAD、ASR 协调、TTS 播放和打断；
- stop、cancel、emergency、silence 等确定性路径；
- 对话状态、原生结构化 Agent 输出和严格契约；
- Agent Skills：由 Agent 按需选择的无执行权任务方法，帮助生成 Plan；
- Capability / Tool：通过可信 Runtime 和 Provider 执行的原子能力；
- 可信能力运行时（Trusted Capability Runtime）的确认、调度、超时、取消和证据；
- 配置、验收与可复现开发制品工具。

Soridormi 负责：

- 具身规划和执行；
- MuJoCo 与实体 Provider；
- 机器人资源互斥、监控、停止、急停和恢复；
- 驱动、标定、状态估计与硬件投产。

## 当前状态

本地标准测试门禁通过；任何门禁声明都必须引用一次新的
`./scripts/run_tests.sh` 的精确输出，不在概览中维护容易过期的固定测试数量。
与当前源码一致的最小真实语音闭环 strict verifier 已实现；历史版本上保留过一次
受监督的物理麦克风到扬声器回合，但当前版本没有物理语音证据。当前优先级是
everyday 实时文本 cohort 的根因修复（见 [检查点](../DEVELOPMENT_CHECKPOINT.md)），
之后是当前版本语音证据和默认目标证据闭环。在此之前，除直接修复或明确的
安全/来源阻塞外，不新增功能架构、运行开关或术语。仓库使用
`development` 作为中性开发身份，当前没有版本发布或公开分发计划。

已完成的开发基础包括：

- Host 驱动的 Gateway/Core/Planner 原生交互闭环；
- Goal Association、Planner、Value Judgment、Social Cognition（Communicative Activity）与统一主机协调器；
- 公共安全配置使用统一权威 `apply` Runtime；维护的 Soridormi 启动器只是在注册可信
  body Provider 后增加其明确声明的 Capability，可执行范围由 typed Goal/Capability contract 决定；
- 请求绑定的口头确认与拒绝；
- Soridormi 命名技能；
- 打断、取消、停止与恢复；
- synthetic、virtual-mic、acoustic、supervised 四种语音验收工具，以及当前
  Goal-driven 文本到 MuJoCo 证据工具；
- 证据校验与 preview-only 开发制品打包工具。

RTX 5090 参考主机上的 GPU smoke、synthetic 七场景和 PipeWire virtual-mic
七场景均曾通过并保留历史证据。旧版本通过 Agent `/interaction`、可信
Skill Runtime、Soridormi MCP 到 MuJoCo 的 walk/nod/turn 链路也保留了历史证据；
该接口现已退休。那些证据只对其记录的源码与旧语义路径有效，不能证明当前统一
Goal-driven Runtime。仍须在干净、匹配的 Chromie 与 Soridormi checkout 上重新运行，
记录 `apply`、完成、`sim` 模式与 safe-idle 证据。

acoustic 模式使用 TTS 生成语音，通过主机扬声器播放并由配置的输入设备采集，
可以降低人工语音测试成本。真实人声、真实麦克风/扬声器支持声明和人工审核
需要单独完成 supervised 验收。现阶段不能宣称实体机器人支持。

## Agent Skills

Chromie 已接受 Agent Skills 架构：Agent 在自己的职责范围内，根据当前
Goal 和上下文选择零个、一个或多个 Agent Skills，并生成本次 Plan；Skill
只提供可复用方法和领域经验，没有独立 Goal、Provider 注册、权限或执行权；
Plan 最终仍只能通过 `capability_id` 调用已注册 Capability，并经过 Trusted
Capability Runtime（`CapabilityRuntime`）与 Provider/Soridormi 校验。
Chromie 的实时可执行合同只使用 `capability_id`；Soridormi 的 wire `skill_id`
仅在 adapter 边界翻译，Agent Skill 的 `agent_skill_id` 则属于独立认知命名空间。

该架构已经实现：当前输出和实时输入使用 canonical `capability_id`；仓库拥有只读 Loader、模型选择、按 Agent 职责投影、Plan
provenance，以及 grounded external information 与 weather 两个方法包。真实
模型选择和 Provider-backed weather 仍需保留当前版本的目标证据。详见
[Agent Skills Architecture](AGENT_SKILLS_ARCHITECTURE.md)。

## 开发主线

- **当前架构基线**：每轮被接纳且面向 Chromie 的话语都唤起 SC，由它决定是否、
  何时以及如何交流。GA 与 Planner 按需参与，可与 SC 并行。UMI 保留用户的完整意思，
  GA 决定目标关系，Planner 按需查阅能力契约并负责工作规划。价值判断审查指定的
  行动，Host 核验授权，Runtime 与 Provider 执行。经核实的结果可以再次触发认知。
- **架构评审**：感知可以持续更新，认知按需参与。计划失效时，用户的目标仍可能有效，
  已经发生的动作也不会随计划改变。以取指定的杯子为例，杯子移动后可以重新定位，
  换了接收人就要重新核对授权，交接时断线则要先查清杯子是否已经交出。上下文按角色
  和听众取用，运行时负责共用的执行与保护机制，换模型也不能扩大权限。详见
  [设计边界](GOAL_DRIVEN_COGNITIVE_ARCHITECTURE.md#decisions-when-the-world-changes)、
  [现状与缺口](STATUS.md#component-implementation-and-qualification)及
  [演进顺序](../ROADMAP.md#architecture-review-order)。
- **第一阶段**从正式语音确认开始。Host 核实本次问题已完整播放后，才会把同一对话中
  随后收到的回复交给 GA 判断。批准只适用于原请求一次，播放回执不能延长有效期。
  这一检查无法判断用户是否已经接受日常对话中的提议，也不能证明实物仍在原处。
- **下一阶段设计**：Epistemic Qualification 只负责“证据是否足以建立某个事实”，
  Forward Adaptation 只允许有界的未来认知上下文；二者都不是新的 owner。在线
  Reflection 不得修改共享认知深度策略、Stable Mind、全局 prompt/model、授权或
  Capability 语义，也不得学习 phrase→Capability / pattern→always-or-never-Deep
  这种 shortcut。
- **当前 Issue**：everyday 实时文本 cohort（`scenarios/everyday/`）的根因修复，
  见 [检查点](../DEVELOPMENT_CHECKPOINT.md)。
- **开放证据**：干净的 live-text、active cancellation、MuJoCo safe-idle、
  人工语义审核和来源身份必须按目标 profile 一起判断，历史成功不能代替当前证据。
- **已完成工程边界**：Host typed settings、playback/input lifecycle、受支持配置
  收缩和文档表面收缩已经实现。Mypy 范围以 `config/mypy_scope.txt` 为准，当前覆盖完整的 `shared/chromie_contracts` 包和三个脚本，见 [静态分析](STATIC_ANALYSIS.md)。
- **可选物理验证**：默认 profile 不要求物理语音或实体机器人。只有需要对应
  支持声明时，才运行 supervised 麦克风/扬声器或实体机器人验收。
- **实体准备与试点**：未来选择参考机器人后，从身份、安全、网络和无动作检查，
  再逐步进入受监督的低速单技能与多技能任务。
- **后续产品能力**：只有基础证据闭环稳定后，才评估视觉、复杂恢复和更高自治。

早期开发增量现在统一归入“实时交互基础”和“结构化具身基础”两项已完成能力，
不再使用顺序编号作为独立规划单位。语音验收使用功能化脚本名和
`.chromie/acceptance/voice/` 证据目录；文本到 MuJoCo 证据也只使用语义化名称。
当前工作的核心是用精确源码身份和执行证据证明受限的 MuJoCo 工程能力，再逐步
证明实体试点所需的安全、设备和 Provider 可替换性。

## 快速开始

组件启动步骤见 [README 的组件启动](../README.md#quick-start)，完整的安装、
模型预热、音频配置和恢复流程见 [运行手册](../CHROMIE_RUNBOOK.md)。

Chromie 会生成 `.env.runtime` 和被 Git 忽略的根目录 `.env`。不要直接编辑这些
生成文件；请使用 `./scripts/compose.sh`，不要使用普通 `docker compose`，
因为只有封装脚本会同时加入硬件 profile 的 Compose override 文件。

自动测试：

```bash
./scripts/run_tests.sh
```

完整启动、验收和恢复命令见
[CHROMIE_RUNBOOK.md](../CHROMIE_RUNBOOK.md)。环境变量见
[CONFIGURATION.md](CONFIGURATION.md)，接口见
[API_REFERENCE.md](API_REFERENCE.md)，证据等级见
[ACCEPTANCE.md](ACCEPTANCE.md)。

## 防跑偏原则

- 当前工程目标没关闭前，不用新功能掩盖证据缺口。
- Chromie 不实现实体机器人底层驱动。
- 不让 LLM 自我授权或绕过确认和安全策略。
- 仿真自动通过不等于目标设备验证，更不等于实体设备支持。
- 新能力必须说明所有者、失败语义、取消语义、证据等级和回滚方式。
