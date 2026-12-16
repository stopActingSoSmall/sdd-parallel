# 📖 SDD-Parallel — 领域词汇表 (Ubiquitous Language)

<p align="center">
  <b>🌐 语言 / Language:</b>
  <a href="../../../GLOSSARY.md">English</a> |
  <b>简体中文</b> |
  <a href="../es/GLOSSARY.md">Español</a> |
  <a href="../pt-BR/GLOSSARY.md">Português (BR)</a> |
  <a href="../ja/GLOSSARY.md">日本語</a> |
  <a href="../ko/GLOSSARY.md">한국어</a> |
  <a href="../ru/GLOSSARY.md">Русский</a>
</p>

面向规范驱动开发（Spec-Driven Development）的确定性并行波次调度器、隔离工作区槽位分配器与屏障合并门禁。`sdd-parallel` 核心（下文简称*核心*）在不调用语言模型的前提下运行，将外部规范工件转换为无冲突的并行调度计划，并防范二阶语义碰撞。

---

## 领域语言 (Language)

### 1. 工作单元与 SDD 工件

**SDD Kit**:
一种外部规范方法论，以其原生格式管理仓库中的路线图、设计契约和任务工件。当同一仓库中共存多个 **SDD Kit** 框架时，核心会激活一个包含未完成 **TaskNode** 单元的目标 **SDD Kit**，并针对其余框架发出共存诊断信息。
_Avoid_: backlog tool, tracker plugin, project manager

**Kit Adapter**:
面向特定 **SDD Kit** 的双向桥梁，负责在调度前从其工件中提取规范化的 **TaskNode** 单元，并在 **Barrier Checkpoint** 或 **LIFO Wave Rollback** 期间将更新后的 **TaskStatus** 值同步回其 **Status Tracker**。
_Avoid_: parser, connector, loader

**Epic**:
**SDD Kit** 中一组相关 **TaskNode** 单元的命名集合（例如某项举措、特性或阶段），用于限定其标识符的作用域，并可能在 **Wave** 启动前要求具备共享的 **Protected Contract**。
_Avoid_: feature folder, milestone, initiative

**TaskNode**:
核心内部唯一规范化的工作单元，提取自 **SDD Kit**，由其 **TaskStatus**、**Write Surface**、**Read Surface** 以及与其他 **TaskNode** 单元的依赖关系共同定义。
_Avoid_: story, ticket, issue, work item（仅在引用原始外部 **SDD Kit** 工件时使用）

**TaskStatus**:
**TaskNode** 在单调进度半格（monotonic progress semi-lattice）上的位置：经 **Monotonic Status Merger** 合并时，状态只会单调向前推进至完成；仅在发生 **Scope Escalation**、**Partial Barrier Merge** 期间被拒或 **LIFO Wave Rollback** 时才会向后重置。
_Avoid_: state, stage, triage label

**Write Surface**:
执行某个 **TaskNode** 时计划创建或修改的仓库文件集合。
_Avoid_: target files, touched files, write_files

**Read Surface**:
执行某个 **TaskNode** 时需要读取或导入、但无权修改的仓库文件集合。
_Avoid_: context files, read_files

**Status Tracker**:
归属于外部 **SDD Kit** 的共享工件，用于记录每个 **TaskNode** 的当前 **TaskStatus**；它在 **Wave** 期间由并行 **Track Worker** 进程更新（并由 **Monotonic Status Merger** 协调一致），或在 **Barrier Checkpoint** 处通过 **Kit Adapter** 集中更新。
_Avoid_: status file, progress log, backlog file

**Protected Contract**:
归属于外部 **SDD Kit** 的共享规划、架构或配置工件（例如宪章、**Epic** 上下文、全局配置或不可变的结构化 **TaskNode** 注册表），仅在并行执行之外的主分支上更新（在 **Wave 0** 期间或各 **Wave** 步骤之间），并在整个 **Wave** 期间对每个 **Track Worker** 锁定为只读。
_Avoid_: locked spec, static doc, forbidden_files

### 2. 文件分类与冲突图

**FileRole**:
仓库文件的架构分类——**Spine File**、**Additive Registry** 或 **Standard Module**——用于约束多个 **TaskNode** 单元如何并发地将其纳入各自的 **Write Surface**。
_Avoid_: file type, module category

**Spine File**:
一种基础数据模式、契约或高中心度核心模块，当它出现在多个 **TaskNode** 单元的 **Write Surface** 中时，必须跨不同 **Wave** 步骤进行严格串行化。
_Avoid_: core file, shared file, bottleneck

**Spine Bucket**:
存放有序连续工件的目录（例如模式迁移或架构决策记录），即使多个 **TaskNode** 单元的 **Write Surface** 中包含*不同命名*的新文件，只要落入该目录，也必须跨不同 **Wave** 步骤串行化，以防编号碰撞。
_Avoid_: migration folder, locked directory

**Additive Registry**:
一种入口模块，可在同一 **Wave** 内同时出现在多个 **TaskNode** 单元的 **Write Surface** 中，用于各自独立的命令注册或符号导出，并在屏障处由 **AST Registry Merger** 进行确定性协调合并。
_Avoid_: shared router, union file

**Standard Module**:
常规的业务逻辑、展示层或测试模块；两个 **TaskNode** 单元在此类文件上的任何 **Write Surface** 重叠均禁止它们在同一 **Wave** 中运行，除非静态证明满足 **Intra-File Function Isolation**。
_Avoid_: regular file, leaf file

**Intra-File Function Isolation**:
一种经静态验证的条件，证明两个 **TaskNode** 单元在 **Write Surface** 中的修改目标指向同一 **Standard Module** 内互不相同的既有函数，且它们之间不存在直接或传递的文件内调用依赖。
_Avoid_: line-level scope, function lock

**Symbol Linking**:
将 **TaskNode** 规范中提及的类名、函数/方法名及经筛选的大写常量名静态解析为仓库文件路径，并对多文件同名符号执行歧义剪枝；该机制严格以仅影响（Impact-Only）模式运行，仅将解析结果加入 **Impact Radius**，绝不修改 **Write Surface**，并在 **Write Surface** 为空时提供非 **Spine File** 路径建议（在准备 **Track Slot** 前按 **Wave** 拦截检查）。
_Avoid_: fuzzy matching, text search

**Impact Radius**:
围绕 **TaskNode** 的 **Write Surface** 的调用图与导入图邻域，涵盖所有可能因修改这些文件而在语义上受影响的下游模块。
_Avoid_: blast radius, dependency tree

**Namespace Token**:
在 **TaskNode** 规范中声明的全局外部接口标识符——例如命令行标志、环境变量或 HTTP 路由；即使两个任务的 **Write Surface** 集合互不相交，跨任务匹配的 **Namespace Token** 条目也会触发 **Type-2 Collision** 及阻塞性的 **ConflictEdge**。
_Avoid_: global key, symbol name

**Type-1 Collision**:
两个 **TaskNode** 单元在 **Additive Registry** 文件和 **Intra-File Function Isolation** 范围之外的直接 **Write Surface** 交集，若并发执行将产生文本合并冲突标记。
_Avoid_: git conflict, file overlap

**Type-2 Collision**:
二阶语义冲突——亦称*语义合并炸弹（Semantic Merge-Bomb）*——指并行的 **Track Branch** 提交在合并时毫无文本冲突标记，却破坏了编译、类型检查、运行时不变量或系统架构。它划分为八个互斥类别：(A) *签名与类型破坏*、(B) *行为与默认值漂移*、(C) **Spine Bucket** *序号碰撞*、(D) **Namespace Token** *碰撞*、(E) *共享资源与生命周期争用*、(F) *语义辅助函数重复*、(G) *跨分支循环导入* 以及 (H) *依赖清单与锁文件漂移*。
_Avoid_: silent bug, logical conflict

**ConflictEdge**:
核心冲突图中连接两个 **TaskNode** 单元的约束边，禁止将它们放入同一 **Wave**。它要么是*有向顺序边*（源于显式依赖或共享的 **Spine File** 或 **Spine Bucket**，要求严格的 **Wave** 先后顺序），要么是*无向不兼容边*（源于 **Type-1 Collision** 或 **Type-2 Collision**，仅禁止在同一 **Wave** 内并发执行）。
_Avoid_: dependency link, blocker

### 3. 波次调度与槽位隔离

**Wave 0**:
在第一个并行 **Wave** 启动前于仓库主分支上执行的预检准备阶段，在此期间清除未提交的变更，为目标 **Epic** 组最终确定必需的 **Protected Contract** 工件，并提取共享的基础辅助函数。
_Avoid_: pre-flight step, setup phase

**WavePlan**:
由核心构建的完整、确定性且无环的仓库调度计划，根据 **ConflictEdge** 图将活跃 **SDD Kit** 中 100% 未完成的 **TaskNode** 单元分配至有序的 **Wave** 步骤中。
_Avoid_: roadmap, schedule file

**Wave**:
单个整体同步并行（Bulk Synchronous Parallel）执行步骤，包含一组相互无冲突的 **WaveTrack** 分配，它们并发运行直至抵达共同的 **Barrier Checkpoint**。
_Avoid_: batch, sprint, phase, stage

**WaveTrack**:
在单个 **Wave** 期间，将一个或多个串行 **TaskNode** 单元逻辑分配给特定 **Track Slot** 的执行任务单元。
_Avoid_: slot, worktree, thread, lane

**Track Slot**:
磁盘上的永久物理工作副本目录，与主仓库共享重型环境依赖，并在 **Wave** 切换时通过原子化就地重置来复用，而无需删除该目录。
_Avoid_: ephemeral worktree, track, container

**Track Branch**:
在活跃 **Wave** 期间绑定至某个 **Track Slot** 的隔离版本控制分支，并在 **Barrier Checkpoint** 处集成回主分支。
_Avoid_: feature branch, task branch

**Track Worker**:
直接在某个 **Track Slot** 工作目录内执行的隔离顶层智能体进程，在 **Track Context** 的引导和 **LockManifest** 的边界约束下完成所分配的 **WaveTrack**。
_Avoid_: subagent, background thread, worker agent

**Track Context**:
在执行前预置在 **Track Slot** 内、兼具人类可读性与智能体可读性的运行简报，向 **Track Worker** 说明其分配的 **WaveTrack**（及 **TaskNode** 单元）、独占 **Write Surface**、只增不改的 **Additive Registry** 规则、被兄弟任务锁定的文件以及任何先前的 **Barrier Feedback**。
_Avoid_: worker prompt, context dump

**LockManifest**:
位于 **Track Slot** 内部、由 **Scope Guard** 强制执行的机器可读安全边界，定义了允许写入的模式、共享的 **Additive Registry** 路径、被兄弟 **WaveTrack** 分配或 **Protected Contract** 规则禁用的文件，以及独立网络端口等隔离运行时资源。
_Avoid_: permission file, acl config, blast radius

**Scope Guard**:
位于 **Track Slot** 内部的三层强制隔离机制，拦截 **Track Worker** 的文件操作、终端命令和文件系统写入权限，以阻止 **LockManifest** 之外的任何变更，同时保持版本控制状态整洁。
_Avoid_: sandbox, linter, firewall

**Scope Escalation**:
当 **Track Worker** 遇到被 **LockManifest** 禁止的文件时触发的结构化运行时协议：在 **Wave** 期间，**Track Worker** 停止变更并记录扩展请求；在 **Barrier Checkpoint** 处，核心将请求的文件追加到该 **TaskNode** 的 **Write Surface** 中，并通过重排 **WavePlan** 的剩余部分将该任务推迟到后续 **Wave**。
_Avoid_: lock violation, barrier NACK, permission error

### 4. 屏障合并与恢复

**Barrier Checkpoint**:
位于 **Wave** 末尾的同步门禁，每个 **Track Branch** 在集成至主分支并推进到下一个 **Wave** 之前，都必须在此接受 **LockManifest** 合规审计、**Pre-Merge AST Diff Gate** 分析以及 **Checkpoint Quality Gate** 验证。
_Avoid_: sync point, release gate, merge step

**Pre-Merge AST Diff Gate**:
屏障前静态分析器，在合并回主分支*之前*检查各并行 **Track Branch** 顶端的差异，以捕获结构性的 **Type-2 Collision** 缺陷——包括跨分支循环导入、签名或默认值漂移、重复的新建辅助函数以及依赖锁文件碰撞。
_Avoid_: linter, pre-commit hook

**Checkpoint Quality Gate**:
在 **Barrier Checkpoint** 处执行的与技术栈无关的项目质量验证检查——例如自动化测试套件、静态类型检查或代码规范检查——以确认集成后的主分支保持健康。
_Avoid_: ci script, smoke test

**Monotonic Status Merger**:
针对 **Status Tracker** 工件的确定性三路协调合并器，在基准分支与待合并分支之间选择最高等级的 **TaskStatus**，从而保证状态集成无冲突。
_Avoid_: yaml resolver, git union merge

**AST Registry Merger**:
针对 **Additive Registry** 文件的确定性语法树三路合并器，可安全组合互不相交的导入、导出以及新的顶层定义；若既有函数体或冲突符号被修改，则会故障关闭（fail-closed）并转入 **Partial Barrier Merge**。
_Avoid_: text merger, regex merger

**Partial Barrier Merge**:
一种屏障集成模式，其中健康的 **Track Branch** 提交会增量落地到主分支，而失败的 **WaveTrack** 分配会被隔离并推迟，从而不丢弃健康的兄弟工作成果。
_Avoid_: best-effort merge, cherry-pick

**Culprit Isolation**:
在 **Barrier Checkpoint** 处执行的确定性定位隔离过程，通过将候选 **Track Branch** 合并按顺序重放到已接受的健康前缀之上，精确找出导致联合 **Checkpoint Quality Gate** 失败的具体 **WaveTrack**。
_Avoid_: culprit bisection, git bisect, random retry

**Barrier Feedback**:
当某个 **WaveTrack** 在 **Barrier Checkpoint**（于合并阶段、**Pre-Merge AST Diff Gate** 或 **Checkpoint Quality Gate**）失败时，由核心生成并输出的结构化诊断负载，捕获失败阶段、错误输出及其 **Safety Backup Branch** 引用，以便注入下一 **Wave** 的 **Track Context**。
_Avoid_: barrier NACK, error log, scope escalation, crash report

**Safety Backup Branch**:
在因 **Pre-Merge AST Diff Gate** 失败或 **Partial Barrier Merge** 期间拒绝失败的 **WaveTrack** 之前，或在执行 **LIFO Wave Rollback** 之前自动创建的不可变版本控制备份分支，确保 **Track Worker** 的任何代码都不会永久丢失。
_Avoid_: temp branch, stash, backup ref

**Wave Abort**:
取消尚未*合并*的活跃 **Wave**，将所有 **Track Slot** 工作副本重置回当前主分支顶端，而不改动主分支或此前已完成的 **Wave** 历史。
_Avoid_: wave rollback, git reset

**LIFO Wave Rollback**:
严格按照后进先出（Last-In-First-Out）顺序对最近一次已*合并*的 **Wave** 执行的事务性回滚，保留 **Safety Backup Branch**，将主分支回退至屏障前提交，并通过 **Kit Adapter** 恢复受影响 **TaskNode** 单元的 **TaskStatus**。
_Avoid_: git revert, wave abort

### 5. 执行策略与外部契约

**EffortTier**:
当未提供外部 **Routing Override** 时，分配给 **TaskNode** 作为兜底回退的粗粒度默认认知复杂度提示（低、中或高）。
_Avoid_: model tier, cost tier

**TaskStructuralSignals**:
为每个 **TaskNode** 计算的确定性静态复杂度指标向量（涵盖 **Write Surface** 规模、模块中心度、**Spine File** 涉入情况、代码量及 **ConflictEdge** 度数），并在 **WavePlan** 中导出供外部路由系统使用。
_Avoid_: token estimate, cost score

**Routing Override**:
向内传入的外部输入契约，提供逐 **TaskNode** 的模型选择、推理强度与执行模式覆写（由外部路由系统或操作员编写），在启动 **Track Worker** 时覆盖默认的 **EffortTier**。
_Avoid_: internal router config, model map

**TaskIntentVector**:
*(规划中)* 在编写任何代码之前从 **TaskNode** 规范中提取的结构化语义意图护照，捕获拟新建的工具函数、拟变更的行为不变量、声明的 **Namespace Token** 条目以及共享运行时资源。
_Avoid_: embedding, prompt summary

**Intent Collision Classifier**:
*(规划中)* 一种可选的成对分类器，在构建 **WavePlan** 期间比对文件互不相交的 **TaskNode** 对的 **TaskIntentVector** 护照，以针对潜在的 **Type-2 Collision** 风险注入预防性的 **ConflictEdge** 约束。
_Avoid_: llm planner, duplicate checker

**Bounded Cyclic Review**:
一种自主 **WaveTrack** 执行策略，使 **Track Worker** 与独立审查者在严格受限的周期预算内迭代协作，在获得合格裁决时冻结代码，并抑制“修复—破坏”的往复震荡。
_Avoid_: infinite agent loop, parent polling

**Run Manifest**:
严格在 **Track Slot** 重置前于 **Barrier Checkpoint** 记录的结构化执行事实账本，捕获提交哈希、变更文件、已预防的 **ConflictEdge** 约束以及 **Track Worker** 会话标识符，供审计和外部可观测性系统使用。
_Avoid_: telemetry log, trace dump

---

## 术语关系 (Relationships)

- 一个仓库中可能包含来自多个 **SDD Kit** 框架的工件；核心会激活一个 **SDD Kit**，并针对任何非活跃的 **SDD Kit** 目录发出共存诊断。
- 每个 **SDD Kit** 由且仅由一个 **Kit Adapter** 桥接，负责将其工件转换为按 **Epic** 分组的 **TaskNode** 单元、识别其 **Status Tracker** 文件并保护其 **Protected Contract** 文件。
- 每个 **TaskNode** 声明一个 **TaskStatus**、一个 **Write Surface**、一个 **Read Surface** 以及 **TaskStructuralSignals**；**Symbol Linking** 仅填充其 **Impact Radius**（绝不修改 **Write Surface**），并在 **Write Surface** 为空时发出建议路径，在准备 **Track Slot** 前按 **Wave** 进行门禁检查。
- 每个仓库文件都会获得一个 **FileRole**（**Spine File**、**Additive Registry** 或 **Standard Module**），而有序连续目录则归组为 **Spine Bucket**。
- 重叠的 **Write Surface** 集合会产生 **Type-1 Collision**，除非经由 **Additive Registry** 或 **Intra-File Function Isolation** 实现隔离；跨 **Impact Radius**、**Spine Bucket**、**Namespace Token** 或 **TaskIntentVector** 的语义交互则会产生 **Type-2 Collision**。
- 每一项依赖关系、**Type-1 Collision** 以及规划前 **Type-2 Collision**（包括由 **Intent Collision Classifier** 预测的碰撞）都会成为 **WavePlan** 中的一条 **ConflictEdge**。
- 一个 **WavePlan** 将 100% 未完成的 **TaskNode** 单元划分到位于 **Wave 0** 之后的有序 **Wave** 步骤中。
- 每个 **Wave** 包含相互无冲突的 **WaveTrack** 分配，且每个 **WaveTrack** 绑定到一个永久的 **Track Slot**、一个 **Track Branch**、一个 **Track Worker**、一个 **Track Context** 以及一个受 **Scope Guard** 强制约束的 **LockManifest**。
- 在 **Wave** 期间记录的 **Scope Escalation** 会在 **Barrier Checkpoint** 处得到解析，扩展该 **TaskNode** 的 **Write Surface** 并将其重新调度至后续 **Wave**；失败的 **Barrier Checkpoint** 会通过 **Partial Barrier Merge** 和 **Culprit Isolation** 隔离元凶，将其代码保留在 **Safety Backup Branch** 上，并将 **Barrier Feedback** 传入下一 **Wave** 的 **Track Context**。
- 每个 **Wave** 在 **Barrier Checkpoint** 结束，依次运行 **Pre-Merge AST Diff Gate**、**Monotonic Status Merger**、**AST Registry Merger** 和 **Checkpoint Quality Gate**，随后在重置 **Track Slot** 目录前记录一份 **Run Manifest**。
- 在 **Barrier Checkpoint** 合并之前，**Wave** 通过 **Wave Abort** 取消；在集成到主分支之后，最近的 **Wave** 通过 **LIFO Wave Rollback** 回退。
- **TaskStructuralSignals** 向外流向外部路由系统，**Routing Override** 向内流入以覆盖 **Track Worker** 启动时的 **EffortTier**，而 **Run Manifest** 向外流向外部可观测性系统。

---

## 示例对话 (Example dialogue)

### 1. 多套件接入、契约与符号链接

> **开发者:** “这个仓库里还留着一个 **SDD Kit** 的旧工件，而当前的活跃路线图位于另一个 **SDD Kit** 中。而且新的 **TaskNode** 描述里没有列出文件路径——只写了类名。”
> **领域专家:** “核心会检测到这两个套件，仅激活包含未完成 **TaskNode** 单元的那个 **SDD Kit**，并给出共存警告。它的 **Kit Adapter** 会加载这些任务，然后 **Symbol Linking** 仅将这些路径放入 **Impact Radius** 并为空的 **Write Surface** 提供建议路径，以便在准备 **Track Slot** 之前显式声明目标文件。”
>
> **开发者:** “等等——如果某个 **TaskNode** 已经有了显式的 **Write Surface**，而它的文本里又提到了来自某个 **Spine File** 的核心数据模型类，会怎么样？”
> **领域专家:** “由于 **Symbol Linking** 绝不修改 **Write Surface**，该间接引用的 **Spine File** 只会进入 **Impact Radius** 而不会进入 **Write Surface**，从而避免虚假的 **ConflictEdge**。还要记住：虽然 **Status Tracker** 会按 **SDD Kit** 进行协调合并，但 **Epic** 的 **Protected Contract** 在整个 **Wave** 期间都保持只读锁定。”

### 2. 无文件重叠的碰撞规划

> **开发者:** “为什么两个在 **Write Surface** 中包含同一个 **Additive Registry** 的 **TaskNode** 单元被放进了同一个 **Wave**，而两个在迁移文件夹里创建完全不同文件的任务却被拆开了？”
> **领域专家:** “**Additive Registry** 允许并行追加，因为 **AST Registry Merger** 会在屏障处确定性地协调合并它们。而迁移文件夹是一个 **Spine Bucket**——在那里并发创建两个文件会引发序号上的 **Type-2 Collision**，所以核心添加了一条有向的 **ConflictEdge**。”
>
> **开发者:** “那两个针对完全独立、甚至互不导入的 **Standard Module** 文件的任务呢？”
> **领域专家:** “它们会并行运行，除非它们声明了相同的 **Namespace Token**——比如同一个命令行标志或路由——这会添加一条无向的 **ConflictEdge**。相比之下，如果两个任务共享同一个 **Standard Module**，它们必须证明满足 **Intra-File Function Isolation**，否则就必须拆分到不同波次中。”

### 3. 槽位隔离与动态范围升级

> **开发者:** “我们已经完成了 **Wave 0**，并在各自的 **Track Slot** 目录中启动了三个 **Track Worker** 进程。执行到一半时，其中一个工作进程发现自己必须编辑一个被兄弟 **WaveTrack** 锁定的工具文件。”
> **领域专家:** “**Scope Guard** 会依据 **LockManifest** 立即拦截这次写入。**Track Worker** 不会强行制造冲突，而是触发 **Scope Escalation** 并停止修改该文件。”
>
> **开发者:** “这会毁掉该 **Wave** 的其余部分吗？”
> **领域专家:** “完全不会。在 **Barrier Checkpoint** 处，健康的兄弟轨道会照常合并。核心会把那个工具文件添加到已升级 **TaskNode** 的 **Write Surface** 中，并自动将其重新调度到 **WavePlan** 的下一个 **Wave**。”

### 4. 部分屏障合并、恢复与回滚

> **开发者:** “在 **Barrier Checkpoint** 处，**Pre-Merge AST Diff Gate** 通过了，**Monotonic Status Merger** 也协调好了 **Status Tracker**，但联合的 **Checkpoint Quality Gate** 失败了。难道我们要丢掉所有三个轨道的工作吗？”
> **领域专家:** “不会——这正是 **Partial Barrier Merge** 要防止的情况。**Culprit Isolation** 会把每个 **Track Branch** 按顺序重放到已接受的健康前缀之上，让健康的分支落地，并将失败的 **WaveTrack** 隔离开来。”
>
> **开发者:** “那失败的 **Track Worker** 已经写出的代码会怎么处理？”
> **领域专家:** “在重置 **Track Slot** 之前，核心会把它的提交保留在一个 **Safety Backup Branch** 上，重置该 **TaskNode** 的 **TaskStatus**，并将 **Barrier Feedback** 附加到下一 **Wave** 的 **Track Context** 中。如果我们是在合并前取消，那属于 **Wave Abort**；如果我们在波次合并*之后*才发现缺陷，则会执行 **LIFO Wave Rollback**。”

### 5. 预防性意图检查与窄腰外部契约

> **开发者:** “如果两个任务都计划从头编写一个全新的路径规范化辅助函数，该怎么办？因为函数尚未存在，静态 **Impact Radius** 看到的重叠为零。”
> **领域专家:** “在规划中的意图护照流程下，每个任务都会获得一个 **TaskIntentVector**，用于描述其拟新建的工具函数和不变量。可选的 **Intent Collision Classifier** 会在任何 **Track Worker** 启动前比对这些向量，并插入预防性的 **ConflictEdge**——或将该共享辅助函数提前推入 **Wave 0**。”
>
> **开发者:** “那么模型基准测试、推理强度选择和 token 成本分析放在哪里？”
> **领域专家:** “在这个核心之外。我们在 **WavePlan** 中导出 **TaskStructuralSignals**，通过 **Routing Override** 向内接收逐任务的模型决策（仅在省略时回退至 **EffortTier**），并在屏障处为外部可观测性工具输出一份 **Run Manifest**。”

---

## 已消解的歧义 (Flagged ambiguities)

- **“Track” / “Worktree” 混用（已消解）：** 此前曾被混用来指代三个不同概念。现已明确：**WaveTrack** 是单个 **Wave** 内的逻辑调度分配；**Track Slot** 是磁盘上永久的物理工作副本目录；**Track Branch** 是在该 **Wave** 期间活跃的临时版本控制分支。
- **“Story” / “Ticket” / “Issue” 与 `TaskNode`（已消解）：** 外部 **SDD Kit** 框架将工作项称为 story、ticket 或 issue，且部分序列化清单出于兼容性保留了旧键名。在本领域内部，**TaskNode** 是唯一规范化的术语。
- **“Blast radius” 与 `Impact Radius` 及 `LockManifest`（已消解）：** 此前曾被同时用于指代调用图传播范围和写入锁强制边界。现已明确：**Impact Radius** 是围绕 **Write Surface** 的语义调用/导入邻域；**LockManifest**（由 **Scope Guard** 强制执行）是 **Track Slot** 内部的写入访问边界。
- **`Spine File` 与 `Spine Bucket` 及 `Additive Registry`（已消解）：** **Spine File** 串行化对单个高中心度既有文件的编辑；**Spine Bucket** 串行化在同一个顺序编号目录内创建*互不相同*的新文件；**Additive Registry** 允许在同一 **Wave** 中并发追加，并由 **AST Registry Merger** 协调合并。
- **`Type-2 Collision` 与调用图语义边（已消解）：** 调用图 **Impact Radius** 重叠只是更广泛的 **Type-2 Collision** 分类体系（A–H 类）中的一种机制（主要是 A 类），该体系还涵盖 **Spine Bucket**、**Namespace Token**、**Pre-Merge AST Diff Gate** 检查以及 **Intent Collision Classifier** 预测。
- **`Scope Escalation` 与 `Barrier Feedback`（已消解）：** **Scope Escalation** 由*处于 **Wave** 期间的 **Track Worker*** 在被 **LockManifest** 拦截时发起，并在 **Barrier Checkpoint** 处解析；**Barrier Feedback** 则由*核心在 **Barrier Checkpoint*** 于合并、**Pre-Merge AST Diff Gate** 或 **Checkpoint Quality Gate** 检查失败时发出。
- **`Wave Abort` 与 `LIFO Wave Rollback`（已消解）：** **Wave Abort** 取消位于 **Track Slot** 目录内尚未*合并*的 **Wave**，不触及主分支；**LIFO Wave Rollback** 则通过 **Safety Backup Branch** 和 **TaskStatus** 重置，事务性地回滚主分支上最近一次已*合并*的 **Wave**。
- **`EffortTier` 与 `Routing Override` 及外部工厂系统（已消解）：** 具体的外部路由或可观测性产品属于本词汇表之外的独立限界上下文。本领域仅拥有其窄腰端口（**TaskStructuralSignals**、**Routing Override**、**Run Manifest**），并严格将 **EffortTier** 保留为粗粒度默认回退值。
