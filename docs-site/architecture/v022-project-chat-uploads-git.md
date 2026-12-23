# 项目内 Chat + 文档/图片上传 + Git 推送拉取（v0.22 方案）

结论：不需要新增 Chat-to-Action / Agent runtime。你已有的 Feishu↔Hermes(allcontrol) 就是聊天开发闭环；项目 IDE 的 Chat 只需做**到同一个 Hermes Agent CLI 的消息桥**，cwd=项目 workspace。上传物存 workspace+DB，Chat prompt带附件路径；Git只是现有 remote 的认证/推送配置。

## 0. 已验证事实（2026-12-22）

| 项 | 证据 |
|---|---|
| Hermes CLI 桥可行 | 在 project workspace 执行 `hermes -z "只回答一句：项目Chat CLI桥可用"` exit0，真实输出“项目 Chat CLI 桥可用”；非伪造 |
| Git remote | `origin=https://github.com/RayRayAnAn/ai-dev-factory.git`；GitHub API `public=true` |
| 仓库门禁骨架 | `/api/github/repo-readiness`: workflow jobs backend-tests/docs-build/frontend-build/secret-scan，ruleset exists，checks match=true；`actions_green=false`（未取得hosted绿证） |
| SSH443 | 默认key与 `~/.ssh/aidevfactory_ed25519` 均 `Permission denied (publickey)` → key未加到GitHub |
| HTTPS git transport | 无梯子 `git ls-remote` 40s超时（github.com HTTPS通道不稳；api.github.com直连可） |
| 现状 UI Chat | `app/routers/chat.py` 仅 SSE转发本机V4.1，无附件/工具/项目cwd |

## 1. 简单架构（替代复杂 Chat-to-Action）

- **项目内 Chat = Hermes CLI bridge**：App后端收到消息后，在 `project.workspace_root` 执行
  `hermes -z "<prompt>"`（或 named session `--continue project-<slug>-chat`），返回Agent真实回答与产物路径。
- **不是**新建 per-project Hermes profile/gateway，也不是另造模型Agent；复用同一 allcontrol Agent/工具。
- **Feishu仍是主通道**：你和我飞书聊天可直接开发；IDE Chat是项目内的第二入口，两者指向同一 Mac workspace。
- **上传物**：落盘到 `workspace/uploads/<sha256前12>/<安全文件名>`；DB记元数据/抽取文本；Chat把绝对路径+摘要放进prompt，Agent用 `read_file`/`vision_analyze`读取。
- **Git**：remote已存在；只补认证（SSH443 或 HTTPS askpass）和推送/PR，不改业务架构。

## 2. 数据模型（Alembic v0.22）

- `project` 增列：`chat_session_name`（默认 `project-<slug>-chat`）。
- 新表 `projectupload`
  - id, project_id(index), kind(doc/image), name, mime, size_bytes, sha256(index unique?), rel_path, extracted_text(可选), created_at
- 新表 `projectchatmessage`
  - id, project_id(index), role(user/assistant/system), content_md, attachments_json(asset ids/paths), artifact_paths_json(真实产物handle), created_at
- 不复制Hermes会话正文；DB只存项目UI聊天记录与附件引用。

## 3. API（可落地）

- `POST /api/projects/{id}/uploads` multipart：
  - 白名单 doc: `.pdf .docx .md .txt`；image: `.png .jpg .jpeg .webp`
  - cap docs20MB / image10MB；拒绝 `.env/*.key/.ssh/secrets`、traversal/symlink
  - sha256校验；路径 `uploads/<sha12>/<slugified name>`；返回 asset_id/rel_path/sha256/kind
  - PDF/docx抽取文本：PDF用pypdf（venv依赖）；docx可由Hermes read_file直接抽；抽取失败如实`extract_unavailable`
- `GET /api/projects/{id}/uploads`：列表；不暴露绝对host路径，只rel_path
- `DELETE /api/projects/{id}/uploads/{asset_id}`：soft/remove file，审计
- `POST /api/projects/{id}/chat`
  - body: prompt, attachment_ids[], continue_session(bool)
  - host-gate local only；admin/approver可触发Agent工具写（LAN none单人当前）
  - prompt拼装：项目路径+“在workspace内按用户要求开发/写文档/改代码，返回真实文件路径/diff/SHA”+附件：
    `doc.pdf path=/abs/uploads/... extracted=uploads/...txt`
    `image.png path=...（需要时vision_analyze）`
  - cwd=`workspace_root`，subprocess list参数（无shell注入），timeout180s
  - `hermes --continue project-<slug>-chat -z prompt`（首次可新会话）；并发同项目串行队列
  - stdout ANSI剥离后存 ProjectChatMessage assistant；返回 `status=agent_replied`, content, artifact_paths(若Agent给handle)
  - SSE：CLI非原生流；MVP返回单次JSON+UI spinner；后续gateway event stream可选
- `GET /api/projects/{id}/chat/history`：messages

## 4. UI（项目内ChatPane）

- `ProjectIdeView` Chat tab 从全局 `<ChatPane>` 换为 **ProjectChatPane.vue**：
  - 历史气泡（user/assistant）
  - 附件按钮+拖拽区：显示name/size/sha前12、kind图标
  - Send: POST uploads first then chat; busy spinner；错误如实显示（host/upload/size/auth）
  - Agent回答展示 artifact paths/diff/SHA；可点“打开文件”跳Code tab
- 不嵌入base64图片到消息；只传路径，避免SSE巨大payload。
- mobile-first 375无横向溢出；截图证据。

## 5. Git配置（最小改动）

现有 remote origin HTTPS public repo。两条认证路径：
1. **SSH443（推荐，无VPN直连）**：你把 `~/.ssh/aidevfactory_ed25519.pub` 加到 GitHub账号 SSH keys；remote改
   `ssh://git@ssh.github.com:443/RayRayAnAn/ai-dev-factory.git`；验证 `git ls-remote origin refs/heads/main` 与本地HEAD一致。
2. **HTTPS askpass（有梯子）**：PAT在 user-ray shared github.env(mode600)当前rayray不可读；用sudo导出到临时askpass脚本mode600，remote保持 credential-free URL；
   `GIT_ASKPASS=<script> git -c http.version=HTTP/1.1 push origin <branch>`；token不进remote/config/log。
- main只走PR + ruleset 4 checks；本地当前未提交P1/P2/P3/P4 slices → commit+feature branch PR；Actions run id/sha/check-runs绿证，`actions_green=true`后才说CI闭环。
- UI Git tab仍status/log/diff；可加“fetch/commit/push PR”按钮，后端subprocess git + askpass env；失败如实 `git_auth_failed|transport_timeout`。

## 6. 阶段与DoD

| Phase | 内容 | DoD（真实证据） |
|---|---|---|
| U1 | uploads DB/API/Alembic；白名单/cap/sha/traversal403 | pytest upload测试；POST真实文件sha/rel |
| U2 | ProjectChat CLI bridge API + messages persist；项目cwd | 真实 `hermes -z`回答非伪造；history count |
| U3 | PDF/docx抽取+图片路径prompt；UI ProjectChatPane附件/历史 | 375截图overflow0；上传pdf→抽取text |
| G1 | Git认证/remote验证 + commit/push PR CI4绿 | ls-remote HEAD、Actions run id/sha 4/4、merge SHA |
| G2（可选） | Git UI fetch/push按钮 | 真实push/PR handle |

## 7. 示例流程

1. IDE Chat tab上传 `需求.pdf`+`原型.png` → chips sha/size。
2. 输入“按附件实现登录页+写01需求文档” → App bridge在project workspace调用Hermes Agent；Agent读抽取文本/vision image，改 repo+docs。
3. 回答返回真实文件路径/diff/SHA；Code tab可打开，Docs tab见落盘文档。
4. Git tab/Hermes commit+push feature branch→PR；hosted 4 checks绿后merge。

## 8. 风险/护栏

- CLI Agent有工具/终端，能真写workspace（这是目标）；必须 local-host+admin gate、附件白名单；不做任意公网匿名Chat。
- 同项目并发Chat串行，避免两个Agent同时改同一worktree；超时180s、失败不伪造回答。
- 上传路径safe-root/symlink拒绝；PDF抽取失败如实标注，Agent可回退直接读原文件。
- Git token不echo/不落remote；SSH key未授权前不强推、不伪造CI绿。
- Feishu与项目Chat指向同一Agent workspace，不做双bot/多gateway。

## 9. MVP边界（不做）

- 不新建 per-project Agent profiles/gateway；不做Chat-to-Action状态机。
- 不做任意shell/自动merge/deploy；公网Chat延后token/cookie认证。
- 不嵌入base64大图；不做多模态模型独立服务，Agent已有vision_analyze。
