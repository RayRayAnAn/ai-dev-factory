# v0.23 账号-项目-Agent团队平台：详细实现方案

结论：把现有 v0.21 控制面扩成 **账号隔离的多项目 IDE + Hermes Profiles/Kanban Agent团队**。Hermes 仍是真调度/执行层；App 只做账号、项目壳、Chat桥、文档/Git/上传和 Kanban状态投影。不另造 Agent runtime。

## 1. 总原则（结合更好做法）

| 决策 | 理由 |
|---|---|
| App账号是**产品账号**，不是macOS用户；全部Hermes profile在同一个 `~/.hermes/profiles/{namespace}` 下 | 一台Mac Studio、一套模型/工具；避免每账号OS权限工程 |
| 一个项目 = **一条Hermes board + 一组namespace profile** | 任务/agent隔离，动态委派链可直接用Kanban truth |
| 每项目**一个leader(commander)**，成员profile按role模板创建 | 你要求的4角色+leader；单leader防冲突 |
| **不为每个worker建Feishu bot/gateway** | 同APP_ID/SECRET双gateway会抢websocket；worker由Kanban dispatcher spawn |
| App**不复制Hermes会话正文**，只存Chat记录/附件引用 | Hermes session仍是Agent上下文truth |
| 角色模板**版本化**；修改只影响新agent，已有agent需显式“同步” | 避免改模板静默重启所有worker |
| workspace限定 `projects/{account}/{slug}` safe-root | 防删任意用户目录；项目删除可控 |
| 项目删除**硬删但先确认**：停调度→删cards/board/profiles/files→DB级联 | 满足“整项目删掉”，同时不误伤default/allcontrol |

## 2. 端到端架构

```
Vue3 H5 UI (login/register → project cards → Project IDE tabs)
        │ HttpOnly session cookie + owner-scope API
FastAPI 单体（业务DB/Alembic + Agent编排层）
   ├ AccountAuth / OwnerScope
   ├ RoleTemplateRegistry
   ├ ProjectProvisioner (workspace+git clone/init+docs bootstrap)
   ├ HermesProfileProvisioner (create profile, model config, SOUL, skills, MCP)
   ├ LeaderChatBridge (hermes CLI cwd=workspace; uploads/doc/code context)
   ├ KanbanDispatchSupervisor (dispatch ticks per project board; max concurrency)
   └ BoardStatePoller (tasks/runs/comments → AgentTaskAssignment/DelegationChain)
        │
Hermes Profiles + Kanban board（真调度/gate/human-comment）
Project workspace: code tree, docs/00–08+uploads/, .git remote
GitHub repo（push/pull记录；SSH443或askpass）
```

## 3. 账号与登录

- `POST /api/auth/register`: username、password、nickname必填；email/phone可选(null)；用户名唯一。
- 密码Argon2id（argon2-cffi）；不存明文。nickname显示用；email/phone仅联系字段，不做验证。
- `POST /api/auth/login`: 校验后发 **HttpOnly SameSite=Lax session cookie**；`usersession`存随机session_id哈希/account/expires(7d)。
- `GET /api/auth/me`; `POST /api/auth/logout`撤销session。
- 所有 `/api/projects*`, chat/docs/git/team/uploads必须 owner_account_id=当前账号；跨账号404，不泄露存在性。
- UI `/login`, `/register`；登录后首页=该账号项目卡片列表。
- 局域网先用cookie；公网/HTTPS后再加Secure/RBAC。LAN terminal WS同源也带cookie。
- 迁移：当前`APP_AUTH_MODE=none/token`保留测试兼容；正式账号模式 `APP_AUTH_MODE=account`，token不再作为主路径。

## 4. 项目创建与Git仓库

表单：name(必填)、描述、**github repo URL**(owner/name或https/ssh)、默认分支。
后端：
1. 生成内部slug `a{account_id}p{n}`；Hermes board slug=`adf-a{id}-p{n}`（lowercase）。
2. workspace= `/Users/rayray/projects/{account_slug}/{project_slug}`，mkdir safe-root；拒绝外部任意绝对路径。
3. repo_url校验 owner/name（GitHub API `/repos/{owner}/{repo}` direct）；不存在→`github_repo_unavailable`，不伪造。
4. 新空workspace：`git init` + remote origin(credential-free URL)；已有远端且用户选择clone→ `git clone {repo_url} workspace`。
5. docs bootstrap：38模板 → `docs/00立项…08经验总结`；DB Document registry初始为空，不伪造审批。
6. Hermes项目壳：`hermes kanban boards create {slug} --name "{显示名}"`；`hermes project create "{显示名}" {workspace} --board {slug}`；DB存`hermes_project_slug/board_slug`。
7. 项目卡片返回 owner账号、agents数、docs数、git record count、最后活动。

Git记录（见§10）：project字段`repo_url`, `repo_owner/repo_name`, default_branch; 创建后做一次fetch记录(真实)或 honest `git_unavailable`。

## 5. 角色模板（RoleTemplate）

- 系统默认种子(owner_account_id=NULL)：`commander` leader、`requirements`需求、`architecture`架构、`dev-master`开发、`test-master`测试；可选 `code-reviewer`, `ci-runner`。
- 账号可克隆/新增自定义模板：字段 code, name, role_description, `skills_json`, `mcp_servers_json`, `toolsets_json`, version(每次编辑+1)。
- skills_json形如`[{"name":"requirements-analysis","path":"skills/req/SKILL.md"}]`；mcp_json形如`[{"name":"local-doc-search","transport":"stdio/http","command_or_url":...,"env_keys":["DOC_INDEX_KEY"]}]`（只存env变量名，不存secret值）。
- 模板卡片展示：名称/role/skills/MCP/version/**agents_using_count**（该账号下agentprofile.template_id计数）；点击详情列出skills、MCP、用此模板的agents。
- 编辑：仅owner可改；校验skill/mcp schema、mcp timeout≤120s/spend guard；不允许`*` CORS/明文secret。
- 已有agent不静默变更；UI按钮“同步选中agents”→重新写profile skills/MCP+审计，只影响显式选中者。

## 6. Agent团队创建（Hermes profile真建）

流程：项目已建→选4角色模板+commander→创建profiles→登记roster。
命名：`a{account}p{project}{role}`（profile_name只接受小写字母数字，不含连字符；例`a01p05devmaster`）。显示名另存中文。
后端Provisioner步骤（命令已验证）：
```bash
HERMES=/opt/hermes-tools/hermes-agent/bin/hermes
# 1) empty profile，不clone allcontrol（避免Feishu .env/SOUL污染）
$HERMES profile create a01p05devmaster --no-alias \
  --description "开发角色：实现代码/worktree/自编译连通"
# 2) 仅复制model块配置（model.default/base_url/api_key/context_length）到该profile config.yaml，chmod600；.env留空
# 3) SOUL.md写角色身份（“你是该项目dev-master…”）；skills/写入模板SKILL.md+references
# 4) MCP: HERMES_HOME=<profile_dir> hermes mcp add <name> ...；或config.yaml mcp_servers段（env_keys引用）
# 5) 验证：hermes profile show <name> → Model/Skills/.env正确；无gateway
```
- `agentprofile`登记：owner_account_id/project_id/template_code/role_code/hermes_profile/skills_snapshot_json/mcp_snapshot_json/status=`configured`（未spawn前绝不为running）。
- 一个项目仅1个leader_flag=commander；API enforce single leader。
- 团队默认：commander + requirements/architecture/dev-master/test-master；可增reviewer/ci。
- **Worker不启gateway/Feishu bot**；只profile目录+skills/model。
- 验证证据：真实`hermes profile show`每个worker model/skills；之后用demo card做spawn smoke后才把status升running。

## 7. Leader Chat（项目内聊天）

- `projectchatmessage`存user/assistant内容、attachment_ids、artifact_paths；`project.chat_session_name=adf-a{p}-leader-chat`。
- `POST /api/projects/{id}/chat`: owner cookie+local host; payload prompt, attachment_ids, continue_session。
- 后端在 `workspace_root` 调用leader profile CLI：
```bash
env HERMES_HOME=/Users/rayray/.hermes/profiles/<leader> \
    HERMES_KANBAN_BOARD=<slug> HERMES_KANBAN_DB=<board.db> \
    $HERMES -z "<prompt>"   # 或 --continue <leader-chat-session>
```
cwd=project workspace，timeout180s；list参数无shell注入。
- prompt拼装：
  - `你是项目leader…当前workspace…AGENTS.md/docs目录/代码摘要`
  - docs tree+最近文档路径；附件绝对路径与抽取文本；
  - `需要开发时用Kanban创建卡片给当前roster成员；返回真实artifact路径/SHA，不伪造`
- 图片附件只给路径→leader调用`vision_analyze`；docx/pdf抽取文本（pypdf/pdftotext），失败如实。
- 回答ANSI剥离后存DB；返回`status=agent_replied`, content, artifact_paths(若Agent真实报告)。CLI非SSE→UI spinner；后续gateway流可选。
- 聊天中leader可 dispatch：Chat后App `BoardSync`读取该board新tasks（title/assignee/parent/idempotency）→写links+chain；没有新task就如实`no_new_tasks`。
- 同一项目Chat串行队列，防两个leader同时改workspace；全局模型槽8→并发≤2。

## 8. 上传附件/阶段文档

- `POST /api/projects/{id}/uploads`: multipart；白名单 doc(.pdf/.docx/.md/.txt), image(.png/.jpg/.webp)；docs≤20MB/图≤10MB；拒`.env/*.key/.ssh/secrets`/traversal/symlink。
- 路径 `workspace/uploads/{sha12}/{safe-name}`；DB`projectupload(kind,mime,size,sha256,rel_path,extracted_text?)`。
- Chat按attachment_ids取路径+抽取文本；图片给vision path。
- 阶段文档上传/下载：`POST /api/projects/{id}/docs/{stage}/files`；存 `docs/{stage}/{safe-name}`或uploads子目录；DB`docfile(stage,path,mime,sha,size)`。下载 `GET /api/projects/{id}/docs/files/{file_id}` safe-root+Content-Disposition；拒绝敏感文件。
- Agent写文档：Agent真实返回docs/{stage}/{path}→App若路径合法则upsert Document/DocFile metadata(status=draft,owner=agent)；无返回不臆造。
- UI Docs tab：每阶段tree，上传/下载按钮；Chat附件chips(name/size/sha12)。

## 9. Kanban派发/反馈/动态委派链

- board truth: Hermes tasks/task_links/task_runs/comments。App只投影。
- Leader dispatch cards:
```bash
HERMES_KANBAN_BOARD=<slug> HERMES_KANBAN_DB=<board.db> \
$HERMES kanban create "T1 需求" --assignee a01p05req \
  --project <slug> --parent <prev-id> --idempotency-key a{p}-{role} \
  --skill requirements-analysis --json
```
- App dispatch supervisor:
```bash
$HERMES kanban --board <slug> dispatch --dry-run   # 首验：列出spawn目标，不真跑
$HERMES kanban --board <slug> dispatch --max 2 --json
```
每项目60s tick；真实spawn成功才`agent_status=running`，否则honest `spawn_failed/skipped_nonspawnable`.
- 表：
  - `agenttaskassignment`: project_id, task_link/hermes_task_id, agentprofile_id, assigned_by_leader_profile, status(todo/ready/running/review/blocked/done/failed), title, started_at/completed_at, artifacts_json, feedback_md.
  - `delegationedge`: project_id, parent_assignment_id, child_assignment_id, role_order, created_at——动态委派链。
  - `agentevent`: project/assignment, seq, event_type(spawned/progress/completed/blocked/reassigned), payload_json safe fields.
  - `projectagentstate`: agentprofile_id, status(idle/working/blocked/done/failed), current_task_title, last_event_at。
- Poller每15s：读named board SQLite `?mode=ro`；task status→state/assignment；runs/log/comments摘要只存safe字段，不暴露raw body/secrets。
- Worker反馈：`kanban_complete(summary, artifacts)` comments即feedback truth；App把完成事件挂到assignment.feedback_md/artifacts。Leader digest可选：每批完成后用leader CLI总结并建议下一卡，不伪造。
- UI：
  - 项目卡片按钮“Agent状态”→modal/list：谁working、task标题、status、last event。
  - 项目IDE“任务/链”tab：当前委派链树、parent-child、状态色；blocked=需要人。
- 诚实：board空=`connected_empty`; spawn失败=blocked，不显示假“干活”。

## 10. Git推送/拉取记录

- `gitoperation`表：project_id, account_id, action(fetch/pull/commit/push/pr_create), branch, commit_sha, remote_head_before/after, pr_number/pr_url, status(success/failed/auth_failed/timeout), summary, created_at。
- App endpoint `/api/projects/{id}/git/operations`: safe subprocess `[git,-C,workspace,...]`；remote URL只返回owner/name，不泄露token。
- 认证：SSH443 remote（用户把`~/.ssh/aidevfactory_ed25519.pub`加GitHub后）或HTTPS askpass脚本mode600（PAT env，不落remote/log）。
- UI Git tab：status/log/diff + **推送拉取记录列表**（action/time/commit/pr/result）；fetch/pull按钮；push走agent或后端授权命令。
- 推送后记录真实remote head/PR handle；CI green由hosted Actions证据，`actions_green=false`直到4 checks全success。

## 11. 团队增删改与链路变化

- Add：校验role模板→Provisioner建profile→roster登记；下次leader dispatch按新roster。
- Modify：更新skills/mcp snapshot，显式同步profile文件；运行中task不重启（当前worker继续），新任务生效。
- Delete member：若有todo/ready未claim卡→leader reassign或block；running卡先等完成/超时；然后`hermes profile delete -y {name}`，链edge改reassign event。
- 换leader：旧commander archive→新profile；单leader enforce，链记录reparent。
- 每个变更写audit+agentevent；UI团队tab显示新增/删除按钮，任务链即时刷新（poll后）。

## 12. 项目删除级联（危险操作，先确认）

要求：typed project slug+owner cookie；UI二次确认“不可恢复，删代码/docs/profiles/board”。
顺序：
1. 停止该project dispatch supervisor + poller；active/running卡先`block/archive`或等超时。
2. `hermes kanban boards rm {slug} --delete`（硬删board目录；默认archive可选）。
3. `hermes project archive {slug}` → App DB删Hermes壳登记。
4. 逐个 `hermes profile delete -y {a{p}{role}}`；**仅namespace匹配本项目**，绝不碰default/allcontrol。
5. workspace safe-root `/Users/rayray/projects/{account}/{slug}`整树删除（代码/docs/uploads）；拒绝外部路径/符号链接。
6. DB级联删：agentprofiles/tasklinks/assignments/edges/states/docs/files/uploads/gitoperations/chatmessages/project；写`audit project_delete_cascade`证据。
- 失败中止：任一CLI失败→返回partial并保留DB行，不谎称全删；可重试。
- 默认先archive board（recoverable）再files? 你明确要硬删→typed确认后`--delete`.

## 13. UI信息架构

- `/login`,`/register`; `/`=account project cards。
- `/#/projects/:id` tabs: 总览·代码·文档·团队·任务(链)·Chat(leader)·Git(记录)·终端。
- `/role-templates`: 模板卡片列表（skills/MCP/used count）；点击详情；编辑表单。
- 项目卡片：name/repo/docs/agents/git last; button“Agent状态”modal；button delete(typed confirm).
- 375/768 overflow0; screenshots; Vue Router props:true pitfall.

## 14. API清单（关键）

```
POST /api/auth/register|login; GET me; POST logout
GET/POST /api/projects (owner-scoped); PATCH/DELETE project(cascade)
GET/POST /api/role-templates; PATCH template(version+1); GET template detail(+agents)
POST /api/projects/{id}/team (from templates); PATCH/DELETE agent; GET team roster
POST /api/projects/{id}/docs/bootstrap; POST docs/{stage}/files; GET/download file
POST uploads; GET list
POST /api/projects/{id}/chat; GET chat history
GET /api/projects/{id}/agents-status|delegation-chain
GET/POST git/operations (fetch/pull); POST push(authed)
POST /api/projects/{id}/dispatch-tick? admin internal/owner
```

## 15. DB（Alembic v0.23+）

- `account`, `usersession`
- `roletemplate`(+owner_account,version)
- Project增: owner_account_id, repo_url, hermes_project_slug
- AgentProfile增: owner_account_id, template_version_snapshot_json? hermes_profile unique
- `projectupload`,`docfile`,`projectchatmessage`
- `gitoperation`,`agenttaskassignment`,`delegationedge`,`agentevent`,`projectagentstate`
- 现有documents/features/tasklinks复用；FK显式应用层级联。

## 16. 阶段/DoD

| Phase | Deliverable | DoD真实证据 |
|---|---|---|
| A1账号(0.23) | register/login/session/owner scope UI | 2账号A/B：B访问A项目404；pytest+cookie curl |
| A2角色模板(0.23b) | seed5默认+账号自定义/编辑；used count | 模板编辑version2；agents_using_count真实 |
| B1项目壳(0.24) | create form+repo URL/workspace/docs bootstrap/project cards | git remote/init、docs38；owner卡片列表 |
| B2团队profiles(0.24b) | 4+leader profile real provision; single leader | `hermes profile show` model/skills；不clone allcontrol |
| C1 leader Chat(0.25a) | CLI bridge cwd workspace+history+uploads paths | 真实`hermes -z`回答；pdf抽取/image path |
| C2 dispatch/链(0.25b) | board bind/dispatch smoke/poller tables/UI status modal | card running/done artifact；dry-run→real spawn证据 |
| C3 docs上传下载+Git记录(0.25c) | 阶段files/upload/download; gitoperations UI | POST sha/file download；fetch记录真实 |
| D1团队改动(0.26) | add/modify/delete reassign; chain updates | profile delete+event/reassign |
| D2项目删除(0.26b) | typed confirm cascade board/profiles/files/DB | delete smoke：counts0、default/allcontrol仍在 |

## 17. 护栏/风险

- Hermes profile创建是系统级：仅App server OS账号有写权限；namespace校验，`.env`留空不复制Feishu token。
- Dispatcher真实spawn尚未在allcontrol home多role smoke验证→**先dry-run+demo card，不把`spawn_supported=true`提前写在UI**。
- Global model pool8 slots：每项目dispatch≤2，多项目活跃≤3；长prompt排队会慢。
- 删除是破坏性：typed confirm+audit+partial honest；board先archive备选。
- MCP server外部依赖可能失败：profile provision如实`mcp_unavailable`；skills local trusted。
- Chat附件/文档路径safe-root，拒绝secrets/traversal/symlink；不嵌入base64大图。
- Git token/SSH私钥不进DB/日志/remote URL；SSH443公钥未授权时honest pending。
- 不复制Hermes会话正文；不伪造task_id/状态/Actions绿。

## 18. 示例闭环

A账号登录→建项目“电商后台”+GitHub URL→docs00–08落盘→选5角色模板建leader/req/arch/dev/test profiles→项目卡片进入IDE→Chat上传需求PDF+原型PNG，leader读文件/图并拆4卡派给成员→dispatcher spawn dev/test running→worker完成comments/artifact→Agent状态面板显示谁干了什么+委派链→阶段docs上传/下载、Git推送记录列表→团队增reviewer后下次链路变化→项目删除typed确认整树/board/profiles清空。

## 19. 已验证现状复用

- v0.20/v0.21已有：项目/workspace/docs/features六角色计划/H1H2/audit/RBAC/Vault/Alembic；`agentprofile.project_id/leader_flag/template_code/skills_json/hermes_profile`、`kanbantasklink`；真实Hermes board `ai-dev-factory`+project p_77840c12；`hermes -z`项目Chat桥实测可用；templates count7/spawn_supported=false诚实。
- 本轮直接新增的是账号/模板真建profile/dispatch链/poller/删除级联；旧控制面不复刻。

## 20. 本轮真实落地切片

- Accounts：PBKDF2+HttpOnly cookie；username/password/nickname必填，phone/email可选；跨账号项目404。
- Projects：owner_account_id + 登录建项目自动 `/Users/rayray/projects/<account>/<slug>`，复制38 lifecycle docs；未登录只读 legacy owner-null。
- 隔离门：nested `/api/projects/{id}/...`与workspace project_id owner gate；docs/features list/create按本账号过滤。
- RoleTemplate：DB seed7角色，编辑skills/tools/MCP显式version++，agents_using_count按账号；agent新建读取最新模板。
- D1：typed slug确认硬删，cascade DB文档/Feature/team；Hermes profile/board未provision时如实`not_provisioned`。
- 证据：Alembic `481428a6d3ef`；pytest **114 passed / 87.92% coverage**；UI v023 flow + v04 `30 views overflow0 errors[]`；live SQLite升级并重启8089。

## 21. v0.24-B2真实落地：Hermes profile provision + Kanban spawn smoke

- App新增 `POST /api/projects/{id}/provision-profiles`；owner-scoped，legacy owner-null返回409 `account_required_for_provision`。
- Namespace `<a{account_id}p{project_id}{slug}{role_code}{agent_id}>`（lowercase alnum≤64，slug截18字符）；只对本项目AgentProfile roster创建profile；隔离DB/live同IDs不撞名。
- 真实命令 `/opt/hermes-tools/hermes-agent/bin/hermes profile create <ns> --no-alias`；只复制allcontrol **model块**，不clone Feishu `.env/SOUL`；profile目录700、config/SOUL600。
- 角色SOUL重写为项目角色；预置 local skills：`project-role` + RoleTemplate named skills（commander=`flow-supervision`,`quality-gate`；dev-master=`implementation`,`self-build`等），每skill为真实可enabled的SKILL.md。
- MCP诚实：RoleTemplate mcp为空→`mcp_unconfigured`；声明名未真实配置→`declared_unavailable`，不伪造工具可用。
- Manifest落项目workspace `agents/<ns>/manifest.json`+`skills.json`，记录namespace/skills/tools/mcp_state/feishu_env_copied=false；AgentProfile回写`hermes_profile=namespace`、status=`configured`，不标running。
- **App真实endpoint smoke**：隔离DB `/private/tmp/ui_v023c.db` + account1/project1 commander；最终namespace `a1p1appprovisionsmokecommander1`（slug隔离同IDs），真实CLI创建；`hermes profile show → Model deepseek-v41-oq2e / Skills 3`；enabled `flow-supervision,project-role,quality-gate`；config仅model块246 bytes、`.env`空无Feishu keys；manifest written、team回写configured。
- 验证：`117 passed / 1 skipped / 87.80% coverage`；docs build exit0、页面HTTP200。
- **UI flow**：375/768 login→项目→团队→click provision真实POST200；`total6 overflow0 errorViews[] failing[]`，截图 `/private/tmp/project-agent-shots-v024/*.png`。
- **Kanban worker smoke**：真实profile `v23smokecmdr` chat回答角色身份；board `v23smokedemo` task `t_dcd34816` ready→spawn PID74719 run1 **37s** → done summary `SMOKE_OK: v23smokecmdr real spawn`；worker session CLI真实存在。
- **诚实边界**：provision response仍 `spawn_supported_for_project_tasks=false`；项目卡真dispatch需H1/H2/review人工批准，当前真实T1–T7=0；MCP catalog仅linear/n8n且非本项目必需，尚未装。

## 22. v0.24-C1真实落地：项目Leader Chat CLI桥 + uploads（verified）

- App新增 `POST/GET /api/projects/{id}/uploads`、download与safe-root；白名单 `.pdf/.docx/.md/.txt/.png/.jpg/.webp`，文档≤20MB/图片≤10MB；文件名拒 `.env/*.key/.ssh`；落盘 `workspace/uploads/<sha12>/<safe名>`，DB记 kind/mime/size/sha256/rel_path/extracted_text/text_status。
- 抽取真实：PDF pypdf、DOCX zip word/document.xml、MD/TXT UTF-8；失败如实 `extract_unavailable` + reason，不伪造文本；图片只记路径→leader用`vision_analyze`。
- App新增 `POST/GET /api/projects/{id}/chat`：owner gate；真实项目leader Hermes namespace（非allcontrol）调用 `hermes -p <ns> -z prompt --no-restore-cwd --usage-file`；subprocess cwd=项目workspace，上一消息 session 用 `--resume`；超时/失败502，leader缺失409。
- **真实doc smoke**：account1/project1 `app-provision-smoke`上传 `chat-proof.txt` 65B sha `76807689390a…` text_status ok；Chat leader `a1p1appprovisionsmokecommander1` 回答唯一token **CHAT-UPLOAD-PROOF-XYZ**，session `20261223_031617_de80c8`，usage input14328/output327/reasoning134/api2。
- **真实image smoke**：上传 `team-provision.png` 212559B text_status image_path；Chat回答画面标题 **App Provision Smoke**，session `20261223_031716_5c29f1`，usage6413/175/api2；证明绝对路径+vision_analyze真实可读workspace附件。
- **UI E2E**：375/768 login→项目1→Chat tab→setInputFiles `ui-chat-proof.txt` → badge `附件 3 · 选中 1`→发送；leader气泡含 **UI-CHAT-PROOF-QWE**；overflow375=0/768=0、chatErrors=null、failing[]；截图 `/private/tmp/project-agent-shots-v024c/375-leader-chat-upload.png,768…`；报告 `/tmp/ui-v024c-chat-report.json`。
- **DB诚实**：仅存用户消息+upload_ids+leader_profile+session_id，`assistant_text_persisted=false`；测试断言token不在DB message_text，历史API无answer字段。
- 验证：pytest **125 passed /1 skipped/86.50% coverage**（cov-fail-under80 exit0）；前端 build-web exit0；Alembic head `44fe673a7e18`（upload/chat两表SQLite测试head+downgrade pass）；docs build+页面HTTP200。
- **诚实边界**：CLI subprocess cwd=项目workspace，但leader Agent terminal工具默认工作目录仍 `/Users/rayray`；bridge prompt强制先cd+绝对路径，图片vision实际读成功；进程级Agent workspace pin尚未完成（C2/C3继续）。Chat为单次JSON非SSE；附件上限5条/prompt截32K；不自动派任务/伪造running。

## 23. v0.25-C2/C3/D1/D2完整项目补齐（代码+测试verified）

- **Alembic HEAD**：`c3d1f2a4b5e6_git_operations_project_access.py`，在 `44fe673a7e18` 之后新增 `gitoperation`/`projectaccess` 表，并 batch add `kanbantasklink.assignee_profile`；SQLite/PostgreSQL migration测试EXPECTED同步，HEAD指向c3d1f2a4b5e6。
- **C2真实dispatch绑定**：`app/routers/kanban_dispatch.py` 新增 `_role_profiles(session, project_id)`，只取 `agentprofile.hermes_profile != None` 的角色namespace；六角色任一未provision时返回 `status=dispatch_failed / stage=profile_binding / dispatch.state=not_dispatched / missing_roles`，不建卡、不伪造task_id。全部绑定后每张Kanban create的 `--assignee` 用真实Hermes namespace而非role_code，DB link写 `assignee_profile`；`dispatch-links` API返回该字段。
- **C3 Git记录**：`app/routers/workspace.py` 已接 `POST /git-operation`（init/fetch/pull，ACL `can_access_project`）与 `GET /git-operations`；真实执行写 `GitOperation(project_id, actor_account_id, action, branch, remote_url, result_status, head_sha, output_summary, error_class)`，失败/no_git/timeout如实记录。前端Project IDE Git tab增加 init/fetch/pull + branch输入 + DB历史列表。
- **D1团队硬删**：`DELETE /api/projects/{id}/agents/{agent_id}?confirm=<完整code>`；owner ACL、typed code确认、leader移交拦截。`app/hermes_lifecycle.remove_agent_hermes_state()` 先列board卡并按真实namespace reassign给leader（running加--reclaim），再 `hermes profile delete <ns> --yes`；失败如实返回。
- **D2项目硬删**：`DELETE /api/projects/{id}?hard=true&confirm=<slug>` 保留archive默认；hard路径先调用 `remove_project_hermes_state()`：卡reassign→本项目namespace profiles delete→`kanban boards rm <slug> --delete`，再删workspace safe-root与DB级联；结果写 `hermes_cascade.state/namespace_count/profile_deleted_counts/task_reassignments/board_removal`，不伪报外部成功。
- **UI生命周期**：Project IDE tasks tab接人工审批人nickname、review→H0计划（approved_by_human=true）→H1/H2批准→dispatch-real，gate badges与真实link(assignee namespace)展示；team tab接硬删Agent typed code；overview接Archive/硬删项目typed slug；Git tab接C3操作与记录。新增 `frontend/src/lifecycle-ui.css`（36px/8px field、wrap、placeholder italic）。
- **落地验证**：PR#8 head `f2ca6740928079b06a2ad744e831cb0d9f2a6d12`，CI run `51697490171` backend-tests/docs-build/frontend-build/secret-scan 4/4 success；API squash merge main `b0076898cf32f73b3b658e449565864f04f5f762` HTTP200，local/origin/SSH ls-remote三方一致。live8089重启后SQLite head `c3d1f2a4b5e6`、gitoperation/projectaccess表+assignee_profile列真实存在，`/api/health` status ok/db sqlite healthy；openapi含 `/api/workspace/git-operation(s)` 与项目Agent DELETE。
- **真实C2/P4 e2e（隔离DB 8094 `/tmp/v025-e2e-20261224.db`）**：账号1/project1 `v025-complete`；7角色真实profile created，namespaces `a1p1v025completecommander1`/...devray2/productmanager3/devmaster4/testmaster5/codereviewer6/cirunner7，全部manifest written、MCP如实`mcp_unconfigured`。review→plan6张→H1/H2人工批准→dispatch-real成功：六真卡 `t_32cee433,t_5c6d7333,t_112e0330,t_6f0a81fc,t_88ff7855,t_a2a35a17`，dispatch-links count6且每条 `assignee_profile` 为真实namespace。补独立smoke卡 `t_68e918cd`（ci-runner namespace）由gateway真实spawn PID34874，run2 completed 3m、session`20261224_174619_9ddbd7`，summary `SMOKE_OK_V025_REAL_WORKER`；durable artifact 674B `/Users/rayray/.hermes/kanban/boards/v025-complete/attachments/t_68e918cd/SMOKE_OK_V025_REAL_WORKER.txt`（attachment id1）真实存在。
- **C3/ACL e2e**：workspace Git init写record1（ok/main，head null因空仓诚实）、fetch SSH443 GitHub真实成功record2 `head_sha=b0076898cf32f73b3b658e449565864f04f5f762`；owner账号GET project/agents/git-history 200，第二账号同路径全部404 `project_not_visible_for_account`。
- **UI真实投影**：375/768 `#/projects/1` tasks tab可见 `feature-1-v1`、6张真实Hermes link/task IDs与board=v025-complete；Git tab显示remote URL、init/fetch两条record+head前缀。**尚未**RoleTemplate MCP真实server安装、worker OS seatbelt/Docker强制隔离；当前真实worker为Hermes Kanban scratch workspace（isolated task workdir）且App ACL跨账号404，不宣称OS级sandbox已强制。

## 24. v0.26 UI projection fixes（代码+截图verified）

- **初始link投影**：`ProjectIdeView.vue` onMounted新增 `loadDispatchLinksForProject()`，进入项目即加载每个feature的 `/dispatch-links`；此前仅在页面内执行dispatch后才显示，已派发项目初次进入看不到task IDs。修复后375/768均可见6条真实link。
- **Git record完整性**：`GitOperationsInfo.items` 类型补 `remote_url`，记录行显示 `remote=ssh://git@ssh.github.com:443/RayRayAnAn/ai-dev-factory.git`，与head前缀并排；vue-tsc由TS2339修复后build exit0。
- **768 overflow修复**：`lifecycle-ui.css` 在 ≤1023px dashboard-columns单列，`.dashboard-columns > .card/.entity-card{min-width:0;overflow-x:hidden}`、pre `max-width100%+pre-wrap`。Playwright page-level判定375 body/html=375、768=768，`pageOverflowX=false`；此前Git tab 768 scrollWidth853超宽+85px。截图目录 `/private/tmp/v025-e2e-shots/{375,768}-{project-overview,tasks-tab,git-tab}.png`。

## 25. v0.27 独立认证入口 + 右上角当前账户（代码+实测verified）

- **路由门**：`frontend/src/router.ts` 每个非 `/login` 系统路由先请求 `GET /api/accounts/me`；未认证时返回 `/#/login?redirect={原目标}`，不再允许匿名进入项目 registry/workbench。`/login` 是唯一认证入口。
- **系统壳分离**：`App.vue` 对 `/login` 渲染独立 `.auth-frame/.auth-topbar/.auth-main`，**无工作台sidebar/topbar/tabbar**；认证成功进入系统后渲染正常 shell，右上角 `.user-chip` 显示当前 `nickname + @username + 登出`，登出按钮真实调用 `/api/accounts/logout` 并回到入口。
- **账号页**：`AccountView.vue` 默认模式改为 login，标题区分“登录系统/注册账号”；成功按 query `redirect` 或 `/dashboard` 进入系统，登出回 `/login`；ProjectsView 内嵌的“登录/注册”按钮全部移除，项目目录不再承担认证入口。
- **版本对齐**：`APP_VERSION=0.27-auth-entry-dev`，README header/health version同步；前端新增 `auth-entry.css` 并 import after lifecycle-ui。
- **构建/测试**：frontend build exit0；pytest **127 passed / 1 skipped / 8.09s**。
- **真实浏览器 e2e（隔离8094 `/tmp/v025-e2e-20261224.db`，WebKit）**：匿名访问根页真实跳 `http://127.0.0.1:8094/#/login?redirect=/dashboard`；375/768 `.authFrame=true / .authTopbar=true / systemSideNavVisible=false`，login page overflowX=false。随后真实表单注册375、同账号登录768→ `/#/dashboard`，右上角 `.user-chip .user-nickname = 入口演示账号`；system overflow375=0、768=0；项目页 `projectsAuthButtonVisible=false`。
- **证据截图**：`/private/tmp/v027-auth-shots/auth-login-375.png`、`auth-login-768.png`、`auth-system-375.png`、`auth-system-768.png`、`auth-projects-{375,768}.png`；DOM报告 `/private/tmp/v027-auth-shots/report.json`。
- **诚实边界**：live8089静态dist与8094同资产；真实live账号未再注册验证。RoleTemplate MCP仍为空`mcp_unconfigured`，不影响后续新增MCP的模板编辑路径。

## 26. v0.27 UI 描述性文案精简（代码+实测verified）

- **范围**：Dashboard/ProjectIde/Projects/Account/Agents/RoleTemplates/Board/Features/Execution/Docs 十个视图共30处静态说明段落删除或压缩；`class="muted"|<p>` 静态句计数 **33→15**，剩余均为动态 status/count/error/gate/provision 证据。
- **登录入口**：删除重复 `PRODUCT ACCOUNTS` eyebrow；说明句由长段压缩为 **“登录后进入工作台；项目仅本账号可见。”**
- **Projects/RoleTemplates**：移除页内登录/注册按钮与重复账号 span，仅保留当前账号chip；RoleTemplates 说明压缩为 **“Skills/Tools/MCP 可编辑；新 Agent 读取最新版本。”**
- **Project IDE**：删除原型边界/P3/P2角色/派发顺序/Git ACL静态长句，保留 `team.reason/provisioningMessage/dispatch-links/gitoperation` 动态证据。
- **Board orphan修复**：删除静态说明后 `<p v-else>` 失去相邻条件，build真实报 `v-else/v-else-if has no adjacent v-if`；改为无条件动态 reason 后 build exit0，并清理新增行 trailing whitespace（`git diff --check=0`）。
- **构建/测试**：frontend build exit0，70 modules **JS215.88kB/CSS34.88kB**（较v027 auth 220.25kB减少4.37kB）；pytest **127 passed /1 skipped/7.23s**。
- **真实WebKit e2e（隔离8094，trim后dist `index-Dg5DVYn6.js`）**：375/768 login→注册/登录→dashboard/projects；login/system/projects `overflowX=false`，body/html=375/768，`.authFrame=true / sideNav=false`；右上角chip nickname `入口演示账号`；项目页 `projectsAuthButtonVisible=false`。
- **证据截图**：`/private/tmp/v027-auth-shots/auth-login-{375,768}.png`、`auth-system-{375,768}.png`、`auth-projects-{375,768}.png`；DOM报告 `report.json`。

## 27. v0.28 产品信息架构 P0/P1（代码+本地验证）

- **P0 UX**：Dashboard 重写为“当前项目 + 下一步动作”；新增 `SettingsView.vue`（设置 hub，55行）；主导航改为5组：总览/项目IDE/看板/Chat/设置；`router.ts` 新增 `/settings`；App 增加 `<a href="/docs-site/guide/index.html">使用指南</a>`；Project IDE 的8个 tabs按 WORKSPACE / DELIVERY 分组。
- **P1 truth**：新建项目创建时 pin `board_slug=(payload.board_slug or slug)`；H1/H2 批准时同步 `FeatureTaskDraft.gate_state`（h1_pending_h2_pending→h1_approved_h2_pending→h1_approved_h2_approved）；`ProjectCreate.board_slug` 字段补齐；测试补 board_slug/gate_state 断言。
- **本地验证**：pytest **128 passed /1 warning /8.15s**；frontend build exit0，73 modules **JS214.54kB/CSS35.39kB/627ms**；`git diff --check=0`。
- **版本对齐**：`APP_VERSION=0.28-product-ia-dev`，main title/version、README header与health行同步。
- **已交付并上线**：PR#13 guard commit `281b293ea065b52898fa259229e533a00ac2cee2` 对应 CI run `52279182326`，四 job（backend-tests/frontend-build/docs-build/secret-scan）全 success；squash merge 后 main=`936dc4a5ae52f4313988877fc372d92e7aa347af`，本地 HEAD=origin/main、clean0；live 8089 / e2e 8094 `/api/health` 均 version=`0.28-product-ia-dev`、db_healthy=true，启动日志确认 startup complete。375/768 WebKit验收已跑13视图 overflowX=false/alerts=0，report `/docs-site/evidence/v028-usability-report.json`。

## 28. P1 truth sync：gate_state backfill + project-scoped Kanban projection

- **Backend**：`POST /api/features/sync-gates` 只从真实 H1/H2 decisions 推导 `FeatureTaskDraft.gate_state`，不创建新批准；test fixture 6 stale drafts → `h1_approved_h2_approved`，dispatch仍not_dispatched；pytest **129 passed/1 warning/8.35s**。
- **交付**：PR#15 HEAD `981bc5c2ec4150...`，CI run `52419997719` 四job全success；squash merge main=`8040b0b...`，live/e2e重启后 `/api/health` version=`0.28-product-ia-dev`、db_healthy=true。
- **批量回写实测**：live `/api/features/sync-gates` changed_drafts=**18**，e2e=**12**；gate分布 live `approved/approved 12 + approved/pending 6 + pending 12`，e2e `6 + 6 + 30`。仅真实决定覆盖的 drafts更新；其余pending为诚实真值，不伪称全部30/18已批准。
- **Project投影**：`GET /api/cards/projection?project=v025-complete` live/e2e均 status=ok、board=`v025-complete`、total **8**、status_counts `{done:8}`；前端 `loadProjection(quiet, project)` 按当前项目`board_slug`请求，Dashboard/Board切换时刷新。
- **UI证据**：隔离 e2e 夹具项目 `p1-board-truth-demo`（owner account7）绑定真实 board v025-complete；WebKit Board 768显示“已连接v025-complete · 8张真实任务”及八个真实 task_id/profile；截图 `/docs-site/evidence/v028-p1-board-done8.png`。业务创建API对viewer账户403，未伪称生产一步建项目。
- **审计**：375/768 13视图 overflowX=false/alerts=0；report `/docs-site/evidence/v028-usability-report.json`。

