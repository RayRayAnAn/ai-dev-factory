# 文档生命周期总览

|阶段|产物|人工/自动边界|
|---|---|---|
|00 立项|项目章程、范围与非目标|dev-ray起草 → owner确认|
|01 需求|PRD/验收口径、角色链|H1需求闸门：owner comment+unblock|
|02 架构|ADR、API schema、DB migration plan|H1架构闸门（可与需求合并确认）|
|03 任务计划|T1–T7卡、依赖与验收标准|H2拆卡闸门：product-manager → owner确认|
|04 开发|feature分支、commit/diff/自编译log|dev-master只在真实连通后complete|
|05 测试|unit/E2E、覆盖率≥80% artifact|失败→独立fix卡回dev-master|
|06 审查|规范/安全/diff评审结论|失败→fix卡；通过才进T6|
|07 发布|PR checks/rulesets全绿、merge artifact|T7人工merge/deploy闸门|
|08 复盘|经验模板、失败根因与可复用规则|归档到docs/08，版本递增|

**当前状态**：staging control-plane已实现 registry/lifecycle metadata；Hermes board仍是真实空态（tasks=0），所以不生成虚构T1–T7产物。
