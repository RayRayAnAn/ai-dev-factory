# AI Dev Factory 文档站

> **v0.4.0-dev**：生产 Vue3/H5 控制面 + 文档 lifecycle registry + workspace files/git API。
> staging prototype；真实 GitHub repo/远端尚未确认，不在文档里伪造 MR/pipeline。

## 当前已落地

- Projects / Docs / Features registry：SQLite持久化，重启不丢。
- 文档 lifecycle：00立项 → 08复盘；draft/review/published与version真实更新。
- Hermes Kanban Board 投影：只读 `needs_you/working/idle/resolved`；当前 board tasks=0，空态诚实。
- ExecutionAdapter：默认 Hermes；OpenHands opt-in关闭，未配置session key时不创建伪会话。
- Workspace：文件树/文本读取/Git status/log/diff；`.env`、密钥路径一律403，不暴露宿主secret。
- 移动优先：375/390底部6 tab；768+桌面sidebar；无横向溢出。

## 边界

H1/H2/T7人工闸门仍由 Hermes Kanban comment/unblock 控制；OpenHands Projects/Factories不接管状态机。CI/CD最终选择 GitHub hosted Actions + PR checks/rulesets，不在本机跑Runner。
