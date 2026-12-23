# 逐页点击：在控制面开发 AI Dev Factory

适用于本机已有项目 **AI Dev Factory（project_id=1，workspace 就是 ai-dev-factory-v0.1 仓库）**。
入口：`http://192.168.31.242:8089/`（本机 `127.0.0.1:8089`）。

> 每步都标注「干嘛」。记住总边界：本控制面做**登记/计划草稿/闸门记录/投影**；
> **真正写代码、建 T1–T7 卡在 Hermes Projects+Kanban**，本 UI 不派 Agent。

## Step 0 — 总览 `/#/dashboard`
点左侧「总览」。看：
- API/SQLite 正常、Hermes Kanban `connected_empty`（当前0任务）
- 统计：项目 registry / 文档台账 / Feature backlog / Hermes真实投影
**干嘛**：先确认账本和诚实边界，知道现在有没有真实任务。

## Step 1 — 项目页 `/#/projects`
点「AI Dev Factory」卡片底部 **打开 workspace →**。
进入详情后：
- Files pane：点目录进、点文件看内容（.env/密钥自动403）
- Git 区：下拉选 `status/log/diff` →点 **刷新 Git**
**干嘛**：确认 workspace_root 是真实仓库、当前分支/最近提交/改动；开发前先看清代码。

## Step 2 — 文档页 `/#/docs`
默认筛到 AI Dev Factory。点 **＋ 新建文档**，填：
- 阶段：`00立项 / 01需求 / 02架构 …`
- 标题 *、owner（如 dev-ray）、Markdown 内容
点 **建文档** →卡片出现，徽章「草稿」。
再：
1. 点 **送审 → review** →徽章「待审查」
2. 在该卡下方输入框填 **审批人 ***（实名，如 owner-ray）
3. 点 **人工审批通过并发布** →徽章「已发布」、version+1（快照入台账）
**干嘛**：把需求/架构写成生命周期文档；发布必须有人工审批，拒绝匿名放行。

## Step 3 — Feature页 `/#/features`
默认筛到 AI Dev Factory。点 **＋ 新建 Feature**，填标题/module/优先级 →点 **入 backlog**。
卡片状态「待审查」。依次：
1. 点 **生成六角色任务计划（不派发）** →显示 dev-ray/product-manager/dev-master/test-master/code-reviewer/ci-runner 6条；H1/H2待确认
**干嘛**：把 Feature 拆成标准角色链草案，不写 Kanban。
2. 在计划区「人工确认者 *」填 `owner-ray` →点 **记录 H1 人工确认**（需求/架构闸门）
3. 再填 `review-master` →点 **记录 H2 人工确认**（拆卡闸门）
→显示「H1/H2 已记录人工确认」，仍 `not_dispatched`
**干嘛**：H1/H2 是 owner 人工闸门，只记录决策，不自动批准/派发。
4. 卡片下方「评审人 *」填 `product-manager` →点 **评审通过 → 待派发**
**干嘛**：记录规范评审，状态转「待派发」。
5. 点 **登记派发请求（不真派）** → toast「实际状态 not_dispatched」
**干嘛**：登记“想派发”这件事；Hermes adapter 未接线，绝不伪造 task_id。

## Step 4 — 执行页 `/#/execution`
- **Chat SSE** tab：看 model=V4.1-oQ2e/base_url；输入问题→回答（带 thinking_budget，否则 content 可能空）
- **Terminal** tab：点 **连接 workspace** →只能 `pwd/ls/git_status/git_log/git_diff`，写入审计
**干嘛**：用本机模型帮你起草/审查；只读终端看项目真实状态，无任意 shell。

## Step 5 — 智能体页 `/#/agents`
看六角色模板（需求分析/产品经理/开发大师/测试/审查/CI）+ 已登记 profile + Gateway。
`spawn_supported=false`、profile `unlinked`。
**干嘛**：认清谁负责哪段；这里只是注册表，不会起 worker。

## Step 6 — 看板页 `/#/board`
显示「已连接真实 Hermes DB，但当前没有任务（tasks=0）」。
**干嘛**：这是唯一真事实源投影。要真正开发，去 Hermes Kanban 建 T1–T7：
dev-ray需求/架构→人工H1→product-manager拆任务→人工H2→dev-master实现自编译→test-master单元/E2E→code-reviewer审查（失败回fix卡）→CI四检查全绿→T7 owner merge。
建好后本页才会出现真实卡片；控制面不会代你建卡。

## 边界清单（别误解）
- 「派发/启动」按钮存在 ≠ 真派工；一律 `not_dispatched/spawn_supported=false`
- Board 空不是 bug：Hermes tasks=0
- Chat 回答为空多半 thinking_budget 太小/没给
- 文档「发布」必须人工审批（本页已提供审批按钮）
