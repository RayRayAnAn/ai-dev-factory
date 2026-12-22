# 04 · 开发

- dev-master：`feat/<task-id>` worktree/分支，实现+自编译+连通测试
- 只在真实命令输出通过后`kanban_complete(summary, artifacts)`
- artifact：commit/diff/test log；缺一不得完成
- Docker沙箱未启用时，诚实标注host worktree执行而非声称隔离验收
