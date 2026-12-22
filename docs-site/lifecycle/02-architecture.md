# 02 · 架构

- ADR、API schema、DB migration plan（Alembic/PostgreSQL，MVP SQLite）
- Agent-heavy默认Python单体；拒绝Java浏览器UI/GWT/Vaadin
- ExecutionAdapter契约：Hermes默认，OpenHands opt-in关闭；不改上游源码
- Board投影只读Hermes DB；Projects/Factories不得接管T1–T7闸门
