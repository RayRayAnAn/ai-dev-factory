<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { useRouter } from 'vue-router';
import ProjectChatPane from '../components/ProjectChatPane.vue';
import TerminalDrawer from '../components/TerminalDrawer.vue';
import { fetchJson } from '../api.ts';
import type {
  AgentTemplatesResponse,
  Document,
  Feature,
  GitResult,
  Project,
  ProjectDocsTreeResponse,
  ProjectProvisionResponse,
  ProjectTeamResponse,
  WorkspaceListing,
} from '../types.ts';
import { useAppStore } from '../stores/app.ts';

const props = defineProps<{ id: string }>();
const projectId = computed(() => Number(props.id));
type IdeTab = 'overview' | 'code' | 'docs' | 'team' | 'tasks' | 'chat' | 'git' | 'terminal';
const tab = ref<IdeTab>('overview');

const store = useAppStore();
const router = useRouter();
const project = ref<Project | null>(null);
const listing = ref<WorkspaceListing | null>(null);
const currentPath = ref('');
const selectedFile = ref('');
const fileContent = ref('');
const editorContent = ref('');
const saveMessage = ref('');
const gitAction = ref<'status' | 'log' | 'diff'>('status');
const gitResult = ref<GitResult | null>(null);
type GitOpAction = 'init' | 'fetch' | 'pull';
const gitOperation = ref<GitOpAction>('fetch');
const gitBranch = ref('main');
const gitOperationLoading = ref(false);
type GitOperationResult = {
  status: string;
  action?: string;
  record_id?: number;
  head_sha?: string | null;
  remote_url?: string | null;
  error_class?: string | null;
  reason?: string;
};
const gitOperationResult = ref<GitOperationResult | null>(null);
type GitOperationsInfo = {
  status: string;
  count: number;
  items: { id: number; action: string; branch: string; result_status: string; head_sha?: string | null;
           remote_url?: string | null;
           error_class?: string | null; created_at: string }[];
};
const gitOperations = ref<GitOperationsInfo | null>(null);
const templates = ref<AgentTemplatesResponse | null>(null);
const team = ref<ProjectTeamResponse | null>(null);
const docsTree = ref<ProjectDocsTreeResponse | null>(null);
const bootstrapMessage = ref('');
const docsLoading = ref(false);
const teamLoading = ref(false);
const provisionLoading = ref(false);
const provisioningMessage = ref('');
const dispatchLoadingId = ref<number | null>(null);
const gateReviewer = ref('owner-ray');
type PlanInfo = {
  status: string;
  plan_key?: string;
  task_count?: number;
  human_gates?: { code: string; label: string; state: string }[];
};
const featurePlans = ref<Record<string, PlanInfo>>({});
const planActionKey = ref('');
type DispatchLinksInfo = {
  status: string;
  count: number;
  items: { task_id?: string; hermes_task_id: string; role_code: string; assignee_profile?: string }[];
};
const featureLinks = ref<Record<string, DispatchLinksInfo>>({});
const message = ref('');
const loadingFiles = ref(false);
const loadingGit = ref(false);

onMounted(async () => {
  if (!store.projects.length) await store.loadProjects(true);
  if (!store.docs.length) await store.loadDocs(true);
  if (!store.features.length) await store.loadFeatures(true);
  try {
    project.value = await fetchJson<Project>(`/api/projects/${projectId.value}`);
    gitBranch.value = project.value.default_branch ?? 'main';
  } catch (err) {
    message.value = `项目读取失败：${(err as Error).message}`;
  }
  try {
    templates.value = await fetchJson<AgentTemplatesResponse>('/api/agents/templates');
  } catch {
    templates.value = null;
  }
  await Promise.all([loadFiles(''), loadGit(), loadTeam(), loadDocsTree(), loadFeaturePlans(), loadDispatchLinksForProject(), loadGitOperations()]);
});

async function loadFiles(path = currentPath.value) {
  loadingFiles.value = true;
  selectedFile.value = '';
  fileContent.value = '';
  try {
    const query = new URLSearchParams({ project_id: String(projectId.value), path });
    listing.value = await fetchJson<WorkspaceListing>(`/api/workspace/files?${query.toString()}`);
    currentPath.value = listing.value.path ?? '';
  } catch (err) {
    message.value = `文件列表读取失败：${(err as Error).message}`;
  } finally {
    loadingFiles.value = false;
  }
}

async function openFile(path: string) {
  selectedFile.value = path;
  saveMessage.value = '';
  try {
    const query = new URLSearchParams({ project_id: String(projectId.value), path });
    const body = await fetchJson<{ status: string; content?: string; size?: number }>(`/api/workspace/file?${query.toString()}`);
    fileContent.value = body.status === 'ok' ? (body.content ?? '') : `未返回内容（${body.size ?? 0} bytes，${body.status}）`;
    editorContent.value = body.status === 'ok' ? (body.content ?? '') : '';
  } catch (err) {
    fileContent.value = `读取失败：${(err as Error).message}`;
  }
}

async function loadGit() {
  loadingGit.value = true;
  try {
    const query = new URLSearchParams({ project_id: String(projectId.value), action: gitAction.value });
    gitResult.value = await fetchJson<GitResult>(`/api/workspace/git?${query.toString()}`);
  } catch (err) {
    message.value = `Git读取失败：${(err as Error).message}`;
  } finally {
    loadingGit.value = false;
  }
}

async function loadGitOperations() {
  try {
    const query = new URLSearchParams({ project_id: String(projectId.value), limit: '20' });
    gitOperations.value = await fetchJson<GitOperationsInfo>(`/api/workspace/git-operations?${query.toString()}`);
  } catch {
    gitOperations.value = null;
  }
}

async function runGitOperation() {
  if (gitOperationLoading.value) return;
  gitOperationLoading.value = true;
  try {
    const query = new URLSearchParams({ project_id: String(projectId.value) });
    const body = await fetchJson<GitOperationResult>(`/api/workspace/git-operation?${query.toString()}`, {
      method: 'POST',
      body: JSON.stringify({ action: gitOperation.value, branch: gitBranch.value.trim() || 'main' }),
    });
    gitOperationResult.value = body;
    message.value = body.status === 'ok'
      ? `${body.action} 真实执行成功 · record=${body.record_id ?? '—'} · head=${(body.head_sha ?? '').slice(0, 12) || '—'}`
      : `${body.action} 未成功：${body.status} · ${body.error_class ?? body.reason ?? ''}`;
    await Promise.all([loadGitOperations(), loadFiles(currentPath.value)]);
  } catch (err) {
    message.value = `Git操作失败：${(err as Error).message}`;
  } finally {
    gitOperationLoading.value = false;
  }
}

async function saveFile() {
  if (!selectedFile.value) return;
  saveMessage.value = '保存中…';
  try {
    const query = new URLSearchParams({ project_id: String(projectId.value) });
    const body = await fetchJson<{ status: string; path?: string; size?: number; sha256?: string }>(
      `/api/workspace/file-save?${query.toString()}`,
      { method: 'POST', body: JSON.stringify({ path: selectedFile.value, content: editorContent.value }) },
    );
    saveMessage.value = body.status === 'saved'
      ? `已保存 ${body.path} · ${body.size}B · sha ${(body.sha256 ?? '').slice(0, 12)}`
      : `未保存：${body.status}`;
    await loadFiles(currentPath.value);
  } catch (err) {
    saveMessage.value = `保存失败：${(err as Error).message}`;
  }
}

async function loadTeam() {
  teamLoading.value = true;
  try {
    team.value = await fetchJson<ProjectTeamResponse>(`/api/projects/${projectId.value}/team`);
  } catch (err) {
    message.value = `项目团队读取失败：${(err as Error).message}`;
  } finally {
    teamLoading.value = false;
  }
}

async function createTeam() {
  if (!project.value) return;
  teamLoading.value = true;
  const roles = ['commander', 'dev-ray', 'product-manager', 'dev-master', 'test-master', 'code-reviewer', 'ci-runner'];
  try {
    for (const role of roles) {
      await fetchJson(`/api/projects/${projectId.value}/agents`, {
        method: 'POST',
        body: JSON.stringify({
          code: `${project.value.slug}-${role}`,
          template_code: role,
          role_code: role,
          leader_flag: role === 'commander',
        }),
      });
    }
    await loadTeam();
  } catch (err) {
    message.value = `创建项目团队失败：${(err as Error).message}`;
  } finally {
    teamLoading.value = false;
  }
}

async function provisionProfiles() {
  if (!team.value?.member_count) return;
  provisionLoading.value = true;
  provisioningMessage.value = '真实创建 Hermes profiles 中…';
  try {
    const body = await fetchJson<ProjectProvisionResponse>(`/api/projects/${projectId.value}/provision-profiles`, {
      method: 'POST',
    });
    const unconfigured = body.records.filter((record) => record.mcp_state === 'mcp_unconfigured').length;
    provisioningMessage.value =
      `已provision ${body.counts.created}/${body.counts.agents} profiles · existing=${body.counts.existing}` +
      ` · MCP unconfigured=${unconfigured} · 项目任务spawn=${body.spawn_supported_for_project_tasks}`;
    await loadTeam();
  } catch (err) {
    provisioningMessage.value = `Provision失败：${(err as Error).message}（未伪造profile）`;
  } finally {
    provisionLoading.value = false;
  }
}

async function archiveProject() {
  if (!project.value) return;
  try {
    const body = await fetchJson<{ deleted?: number; status?: string }>(`/api/projects/${projectId.value}`, { method: 'DELETE' });
    message.value = `项目已 archive（可恢复）：${body.status ?? body.deleted ?? 'archived'}`;
    await store.loadProjects(true);
    router.push('/projects');
  } catch (err) {
    message.value = `archive失败：${(err as Error).message}`;
  }
}

async function hardDeleteProject() {
  if (!project.value) return;
  const slug = project.value.slug;
  const typed = window.prompt(`硬删项目：输入完整 slug「${slug}」确认。将按顺序 reassign/stop 卡→删 Hermes profiles→board rm --delete→workspace safe-root→DB cascade。`);
  if (!typed || typed.trim().toLowerCase() !== slug) {
    message.value = '项目硬删取消：确认 slug 不一致';
    return;
  }
  try {
    const query = new URLSearchParams({ hard: 'true', confirm: slug });
    const body = await fetchJson<{
      status?: string; deleted?: number; removed_workspace_files?: boolean;
      db_deleted_counts?: Record<string, number>;
      hermes_cascade?: { state?: string; namespace_count?: number; board_removal?: { state?: string }; task_reassignments?: unknown[] };
    }>(`/api/projects/${projectId.value}?${query.toString()}`, { method: 'DELETE' });
    const cascade = body.hermes_cascade;
    message.value = `项目硬删完成：${body.status ?? 'hard_deleted'} · workspace=${body.removed_workspace_files ? '已删' : '未删'} · profiles=${cascade?.namespace_count ?? 0}·${cascade?.state ?? '—'} · board=${cascade?.board_removal?.state ?? '—'} · DB=${JSON.stringify(body.db_deleted_counts ?? {})}`;
    await store.loadProjects(true);
    router.push('/projects');
  } catch (err) {
    message.value = `项目硬删失败：${(err as Error).message}`;
  }
}

async function hardDeleteAgent(member: { id?: number; code: string; leader_flag?: boolean }) {
  if (!member.id || member.leader_flag) return;
  const typed = window.prompt(`硬删团队 Agent：输入完整 code「${member.code}」确认；会先 reassign 本项目卡并删 Hermes profile。`);
  if (!typed || typed.trim() !== member.code) {
    message.value = '团队硬删取消：确认 code 不一致';
    return;
  }
  teamLoading.value = true;
  try {
    const query = new URLSearchParams({ confirm: member.code });
    const body = await fetchJson<{ status: string; hermes_profile?: string; db_deleted_counts?: Record<string, number> }>(
      `/api/projects/${projectId.value}/agents/${member.id}?${query.toString()}`,
      { method: 'DELETE' },
    );
    message.value = `团队 Agent 硬删完成：${body.status} · profile=${body.hermes_profile ?? '未provision'} · DB=${JSON.stringify(body.db_deleted_counts ?? {})}`;
    await loadTeam();
  } catch (err) {
    message.value = `团队 Agent 硬删失败：${(err as Error).message}`;
  } finally {
    teamLoading.value = false;
  }
}

async function loadDocsTree() {
  docsLoading.value = true;
  try {
    docsTree.value = await fetchJson<ProjectDocsTreeResponse>(`/api/projects/${projectId.value}/docs-tree`);
  } catch (err) {
    message.value = `文档目录读取失败：${(err as Error).message}`;
  } finally {
    docsLoading.value = false;
  }
}

async function bootstrapDocs() {
  docsLoading.value = true;
  bootstrapMessage.value = '落盘模板中…';
  try {
    const body = await fetchJson<{ status: string; copied_files?: number; skipped_existing?: number }>(
      `/api/projects/${projectId.value}/bootstrap-docs`,
      { method: 'POST' },
    );
    bootstrapMessage.value = body.status === 'bootstrapped'
      ? `已落盘 ${body.copied_files} 份模板（${body.skipped_existing ?? 0}已存在跳过）`
      : body.status === 'already_present'
        ? `模板已在 docs/（跳过 ${body.skipped_existing ?? 0}份）`
        : `未落盘：${body.status}`;
    await loadDocsTree();
  } catch (err) {
    bootstrapMessage.value = `落盘失败：${(err as Error).message}`;
  } finally {
    docsLoading.value = false;
  }
}

async function loadFeaturePlans() {
  const features = store.features.filter((item) => item.project_id === projectId.value);
  await Promise.all(features.map(async (feature) => {
    try {
      const body = await fetchJson<PlanInfo>(`/api/features/${feature.id}/plan`);
      featurePlans.value[String(feature.id)] = body;
    } catch {
      // no_plan/404 is shown as empty plan in the card
    }
  }));
}

async function loadDispatchLinksForProject() {
  const features = store.features.filter((item) => item.project_id === projectId.value);
  await Promise.all(features.map((feature) => loadDispatchLinks(feature)));
}

async function loadDispatchLinks(feature: Feature) {
  try {
    const body = await fetchJson<DispatchLinksInfo>(`/api/features/${feature.id}/dispatch-links`);
    featureLinks.value[String(feature.id)] = body;
  } catch {
    // keep prior state; never invent task IDs
  }
}

async function refreshFeatureSurfaces(feature: Feature) {
  await store.loadFeatures(true);
  await Promise.all([loadFeaturePlans(), loadDispatchLinks(feature)]);
}

async function generatePlan(feature: Feature) {
  const reviewer = gateReviewer.value.trim();
  if (!reviewer) { message.value = '人工审批人不能为空'; return; }
  const key = `${feature.id}:plan`;
  planActionKey.value = key;
  try {
    const body = await fetchJson<{ status: string; plan_key?: string; task_count?: number }>(
      `/api/features/${feature.id}/plan`,
      { method: 'POST', body: JSON.stringify({ approved_by_human: true, reviewer_name: reviewer }) },
    );
    message.value = body.status === 'plan_created'
      ? `计划已生成 ${body.plan_key} · ${body.task_count ?? 0}张六角色任务；仍需人工批 H1+H2`
      : `计划未生成：${body.status}`;
    await refreshFeatureSurfaces(feature);
  } catch (err) {
    message.value = `生成计划失败：${(err as Error).message}`;
  } finally {
    planActionKey.value = '';
  }
}

async function approvePlanGate(feature: Feature, gate: 'H1' | 'H2') {
  const reviewer = gateReviewer.value.trim();
  if (!reviewer) { message.value = '人工审批人不能为空'; return; }
  const key = `${feature.id}:${gate}`;
  planActionKey.value = key;
  try {
    const body = await fetchJson<{ status: string }>(
      `/api/features/${feature.id}/plan/${gate}`,
      { method: 'POST', body: JSON.stringify({ reviewer_name: reviewer }) },
    );
    message.value = `${gate} 已记录人工批准 · ${body.status}`;
    await refreshFeatureSurfaces(feature);
  } catch (err) {
    message.value = `${gate} 批准失败：${(err as Error).message}`;
  } finally {
    planActionKey.value = '';
  }
}

async function reviewFeature(feature: Feature) {
  const reviewer = gateReviewer.value.trim();
  if (!reviewer) { message.value = '人工审批人不能为空'; return; }
  const key = `${feature.id}:review`;
  planActionKey.value = key;
  try {
    const body = await fetchJson<{ status: string; reviewed_by?: string }>(
      `/api/features/${feature.id}/review`,
      { method: 'POST', body: JSON.stringify({ reviewer_name: reviewer }) },
    );
    message.value = `Feature 已人工评审 · reviewed_by=${body.reviewed_by ?? reviewer}`;
    await refreshFeatureSurfaces(feature);
  } catch (err) {
    message.value = `评审失败：${(err as Error).message}`;
  } finally {
    planActionKey.value = '';
  }
}

function gateTone(state?: string) {
  return state === 'approved_by_human' ? 'badge-ok' : 'badge-warn';
}

function planGateState(feature: Feature, gateCode: string) {
  const gates = featurePlans.value[String(feature.id)]?.human_gates ?? [];
  return gates.find((item) => item.code === gateCode)?.state ?? 'pending';
}

async function dispatchReal(feature: Feature) {
  if (!feature.id || dispatchLoadingId.value !== null) return;
  dispatchLoadingId.value = feature.id;
  try {
    const body = await fetchJson<{
      status: string;
      task_ids?: string[];
      dispatch?: { state?: string; reason?: string };
      stage?: string;
      reason?: string;
      missing_roles?: string[];
      profile_binding?: { state?: string; assignees?: Record<string, string> };
    }>(
      `/api/features/${feature.id}/dispatch-real`,
      { method: 'POST' },
    );
    if (body.status === 'dispatched_real') {
      const assigneeCount = Object.values(body.profile_binding?.assignees ?? {}).length;
      message.value = `真派发成功：${(body.task_ids ?? []).length}张 Hermes卡 · ${(body.task_ids ?? []).join(', ')} · assignee profiles=${assigneeCount}`;
    } else {
      const missing = (body.missing_roles ?? []).join(', ');
      message.value = `派发未完成：${body.status} · stage=${body.stage ?? '—'} · ${body.reason ?? body.dispatch?.reason ?? ''}${missing ? ` · missing=${missing}` : ''}（不伪造task_id/running）`;
    }
    await Promise.all([store.loadFeatures(true), loadDispatchLinks(feature)]);
  } catch (err) {
    message.value = `真派发被拒：${(err as Error).message}（需H1+H2已批、reviewed_by非空）`;
  } finally {
    dispatchLoadingId.value = null;
  }
}

const projectDocs = computed<Document[]>(() => store.docs.filter((doc) => doc.project_id === projectId.value));
const projectFeatures = computed<Feature[]>(() => store.features.filter((feature) => feature.project_id === projectId.value));
const stageLabels: Record<string, string> = {
  '00': '立项', '01': '需求', '02': '架构', '03': '任务计划',
  '04': '开发', '05': '测试', '06': '审查', '07': '发布', '08': '复盘',
};
const docGroups = computed(() => {
  const groups: Record<string, Document[]> = {};
  for (const doc of projectDocs.value) {
    const key = doc.stage;
    groups[key] = [...(groups[key] ?? []), doc];
  }
  return Object.entries(groups).sort(([a], [b]) => a.localeCompare(b));
});

function docTone(doc: Document) {
  return doc.status === 'published' ? 'badge-ok' : doc.status === 'review' ? 'badge-warn' : 'badge-neutral';
}
function featureTone(feature: Feature) {
  return feature.status === '开发中' ? 'badge-working' : feature.status === '待派发' ? 'badge-warn' : 'badge-neutral';
}
function fileSize(bytes: number) {
  if (bytes < 1024) return `${bytes}B`;
  if (bytes < 1048576) return `${Math.round(bytes / 1024)}K`;
  return `${(bytes / 1048576).toFixed(1)}M`;
}
</script>

<template>
  <section class="page-head">
    <div>
      <RouterLink to="/projects" class="btn btn-ghost">← 项目列表</RouterLink>
      <p class="kicker">PROJECT IDE · PROTOTYPE</p>
      <h1>{{ project?.name ?? '项目工作台' }}</h1>
      <p class="mono">{{ project?.workspace_root ?? '读取中' }} · board {{ project?.board_slug ?? '未接线（P2）' }}</p>
    </div>
  </section>

  <p v-if="message" class="alert-card">{{ message }}</p>

  <div class="pane-tabs" role="tablist" aria-label="项目 IDE tabs">
    <button class="pane-tab" :class="{ active: tab === 'overview' }" type="button" role="tab" @click="tab = 'overview'">总览</button>
    <button class="pane-tab" :class="{ active: tab === 'code' }" type="button" role="tab" @click="tab = 'code'">代码</button>
    <button class="pane-tab" :class="{ active: tab === 'docs' }" type="button" role="tab" @click="tab = 'docs'">文档</button>
    <button class="pane-tab" :class="{ active: tab === 'team' }" type="button" role="tab" @click="tab = 'team'">团队</button>
    <button class="pane-tab" :class="{ active: tab === 'tasks' }" type="button" role="tab" @click="tab = 'tasks'">任务</button>
    <button class="pane-tab" :class="{ active: tab === 'chat' }" type="button" role="tab" @click="tab = 'chat'">Chat</button>
    <button class="pane-tab" :class="{ active: tab === 'git' }" type="button" role="tab" @click="tab = 'git'">Git</button>
    <button class="pane-tab" :class="{ active: tab === 'terminal' }" type="button" role="tab" @click="tab = 'terminal'">终端</button>
  </div>

  <template v-if="tab === 'overview'">
    <article class="card">
      <header class="card-head"><h3>项目身份</h3><span class="pill-badge status-dot badge-ok">{{ project?.default_branch ?? 'main' }}</span></header>
      <dl v-if="project" class="meta-grid compact">
        <div><dt>slug</dt><dd>{{ project.slug }}</dd></div>
        <div><dt>workspace</dt><dd class="mono">{{ project.workspace_root }}</dd></div>
        <div><dt>repo</dt><dd>{{ project.repo_owner ?? '未配置' }} / {{ project.repo_name ?? '未配置' }}</dd></div>
        <div><dt>board</dt><dd>{{ project.board_slug ?? 'dispatch-real 成功后才写真实 board slug' }}</dd></div>
      </dl>
      <section class="stats-grid">
        <article class="card stat-card"><strong>{{ projectDocs.length }}</strong><span>项目文档（按00–08阶段）</span></article>
        <article class="card stat-card"><strong>{{ projectFeatures.length }}</strong><span>Feature backlog</span></article>
        <article class="card stat-card"><strong>{{ team?.member_count ?? 0 }}</strong><span>项目Agent团队（leader已登记）</span></article>
      </section>
      <p class="muted">原型边界：Code当前只读，编辑器/保存P1接入；团队leader与真派发P2/P4；Chat项目上下文P5。</p>
      <div class="filter-row wrap">
        <button class="btn btn-ghost" type="button" @click="archiveProject">Archive 项目（默认可恢复）</button>
        <button class="btn btn-ghost danger" type="button" @click="hardDeleteProject">硬删项目（typed slug → Hermes cascade）</button>
      </div>
    </article>
  </template>

  <template v-if="tab === 'code'">
    <div class="dashboard-columns">
      <article class="card">
        <header class="card-head"><h3>Files pane</h3><small>{{ listing?.root ?? 'workspace' }}</small></header>
        <div class="filter-row">
          <button class="btn btn-ghost" type="button" :disabled="currentPath === ''" @click="loadFiles(listing?.parent ?? '')">← 上级</button>
          <span class="muted mono">{{ currentPath || '/' }}</span>
        </div>
        <p v-if="loadingFiles" class="muted">读取文件树…</p>
        <div v-else-if="listing?.status === 'ok'" class="file-list">
          <button
            v-for="entry in listing.items"
            :key="entry.path"
            class="file-row"
            type="button"
            @click="entry.type === 'dir' ? loadFiles(entry.path) : openFile(entry.path)"
          >
            <span class="file-type">{{ entry.type === 'dir' ? 'DIR' : 'FILE' }}</span>
            <span class="file-name">{{ entry.name }}</span>
            <span class="file-meta">{{ fileSize(entry.size) }}</span>
          </button>
        </div>
        <p v-else class="empty-state">workspace 为空或不可读；不伪造文件。</p>
        <pre v-if="fileContent" class="code-pane"><span class="code-path">{{ selectedFile }}</span>{{ fileContent }}</pre>
      </article>
      <article class="card">
        <header class="card-head"><h3>IDE 编辑器（P1）</h3><small>{{ selectedFile || '先选文件' }}</small></header>
        <p v-if="!selectedFile" class="muted">点击左侧文件加载内容后可编辑并保存；路径闸门与敏感403在写入时生效。</p>
        <template v-else>
          <textarea
            v-model="editorContent"
            class="code-editor"
            spellcheck="false"
            aria-label="文件内容编辑器"
          ></textarea>
          <div class="filter-row">
            <button class="btn btn-primary" type="button" @click="saveFile">保存文件</button>
            <span class="muted">{{ saveMessage || 'safe-root 写入 · sha256证据' }}</span>
          </div>
        </template>
        <dl class="meta-grid compact">
          <div><dt>敏感文件闸门</dt><dd>.env/*.pem/*.key/.ssh →403（已实现）</dd></div>
          <div><dt>路径闸门</dt><dd>traversal/symlink 拒绝（已实现）</dd></div>
          <div><dt>API面</dt><dd>save/rename/copy/delete 已接；diff在P5</dd></div>
        </dl>
      </article>
    </div>
  </template>

  <template v-if="tab === 'docs'">
    <article class="card">
      <header class="card-head"><h3>项目文档目录 · 00–08</h3><small>{{ docsTree?.file_count ?? projectDocs.length }}份</small></header>
      <p class="muted">P3已接：把 templates/lifecycle 38份模板落盘到项目 `docs/00–08`；DB registry仍走全局审批发布。</p>
      <div class="filter-row">
        <button class="btn btn-primary" type="button" :disabled="docsLoading" @click="bootstrapDocs">
          {{ docsLoading ? '处理中…' : '初始化/补齐项目文档目录（38模板）' }}
        </button>
        <span class="muted">{{ bootstrapMessage || (docsTree?.status === 'ok' ? docsTree.docs_root : '尚未落盘') }}</span>
      </div>
      <template v-if="docsTree?.status === 'ok' && docsTree.groups">
        <div class="list-stack">
          <article v-for="group in docsTree.groups" :key="`t-${group.stage_dir}`" class="list-row">
            <strong>{{ group.stage_dir }}</strong>
            <span class="muted">{{ group.files.length }}份文件</span>
          </article>
        </div>
      </template>
      <p v-else class="empty-state">workspace 尚无 docs/；点上方按钮落盘模板，不伪造目录。</p>
      <div v-if="docGroups.length" class="list-stack">
        <article v-for="[stage, docs] in docGroups" :key="`g-${stage}`" class="list-row">
          <strong>DB registry {{ stage }} · {{ stageLabels[stage] ?? '阶段' }}</strong>
          <span class="muted">{{ docs.length }}份</span>
        </article>
      </div>
      <p v-else class="muted">DB registry 暂无文档；全局 Docs页可建/送审/审批发布。</p>
      <RouterLink to="/docs" class="btn btn-ghost">打开全局文档操作 →</RouterLink>
    </article>

    <section class="entity-grid">
      <article v-for="doc in projectDocs" :key="`d-${doc.id}`" class="card entity-card">
        <header class="card-head"><h3>{{ doc.title }}</h3><span class="pill-badge status-dot" :class="docTone(doc)">{{ doc.status }}</span></header>
        <dl class="meta-grid compact">
          <div><dt>阶段</dt><dd>{{ doc.stage }} · {{ stageLabels[doc.stage] ?? '—' }}</dd></div>
          <div><dt>version</dt><dd>v{{ doc.version }}</dd></div>
          <div><dt>owner</dt><dd>{{ doc.owner ?? '未指定' }}</dd></div>
        </dl>
      </article>
    </section>
  </template>

  <template v-if="tab === 'team'">
    <article class="card">
      <header class="card-head"><h3>项目 Agent 团队</h3><span class="pill-badge status-dot" :class="team?.member_count ? 'badge-ok' : 'badge-warn'">{{ team?.member_count ?? 0 }}人 · P2 registry/profiles</span></header>
      <p class="muted">角色：commander(leader)/dev-ray/product-manager/dev-master/test-master/code-reviewer/ci-runner；leader只登记协调，不自动 unblock H1/H2/T7。</p>
      <template v-if="team?.member_count">
        <ul class="list-stack">
          <li v-for="member in team.members" :key="`m-${member.id}`" class="list-row">
            <strong>{{ member.code }}{{ member.leader_flag ? ' · LEADER' : '' }}</strong>
            <span class="muted">{{ member.role_code ?? '—' }} · {{ member.status }} · profile={{ member.hermes_profile ?? '未provision' }}</span>
            <button class="btn btn-ghost" type="button"
                    :disabled="teamLoading || Boolean(member.leader_flag)"
                    @click="hardDeleteAgent(member)">
              {{ member.leader_flag ? '先移交 leader' : '硬删 Agent（typed code）' }}
            </button>
          </li>
        </ul>
        <p class="muted">{{ team.reason }} · spawn_supported={{ team.spawn_supported }}</p>
        <button class="btn btn-primary" type="button" :disabled="provisionLoading || teamLoading" @click="provisionProfiles">
          {{ provisionLoading ? 'Provision中…' : '真实创建 Hermes Profiles（skills/MCP/manifest）' }}
        </button>
        <p class="muted">{{ provisioningMessage || '尚未provision；创建profile只证明configured，不伪造项目任务spawn' }}</p>
      </template>
      <template v-else>
        <ul v-if="templates?.templates.length" class="list-stack">
          <li v-for="tpl in templates.templates" :key="`a-${tpl.code}`" class="list-row">
            <strong>{{ tpl.name }}</strong>
            <span class="muted">{{ tpl.code }} · {{ tpl.role_description }}</span>
          </li>
        </ul>
        <button class="btn btn-primary" type="button" :disabled="teamLoading" @click="createTeam">
          {{ teamLoading ? '创建中…' : '创建项目团队（7角色+leader）' }}
        </button>
      </template>
      <RouterLink to="/agents" class="btn btn-ghost">查看智能体注册表 →</RouterLink>
    </article>
  </template>

  <template v-if="tab === 'tasks'">
    <article class="card">
      <header class="card-head"><h3>Feature backlog + 七角色生命周期</h3><small>{{ projectFeatures.length }}条 · 本项目团队 Agent</small></header>
      <p class="muted">顺序：review → 人工确认生成六角色计划(H0) → H1需求批准 → H2任务拆解批准 → dispatch-real 按真实 Hermes namespace 建 T1–T7 卡。无 namespace 会如实 profile_binding fail，不伪造 task_id/running。</p>
      <div class="filter-row">
        <label for="gate-reviewer" class="muted">人工审批人 nickname</label>
        <input id="gate-reviewer" v-model="gateReviewer" class="field-input" placeholder="owner-ray / 账号nickname" aria-label="人工审批人 nickname" />
        <button class="btn btn-ghost" type="button" :disabled="!gateReviewer.trim() || Boolean(planActionKey)" @click="loadFeaturePlans">
          {{ planActionKey ? '处理中…' : '刷新计划状态' }}
        </button>
      </div>
    </article>

    <section class="entity-grid">
      <article v-for="feature in projectFeatures" :key="`f-${feature.id}`" class="card entity-card">
        <header class="card-head"><h3>{{ feature.title }}</h3><span class="pill-badge status-dot" :class="featureTone(feature)">{{ feature.status }}</span></header>
        <dl class="meta-grid compact">
          <div><dt>module</dt><dd>{{ feature.module ?? '未标注' }}</dd></div>
          <div><dt>priority</dt><dd>{{ feature.priority }}</dd></div>
          <div><dt>reviewed_by</dt><dd>{{ feature.reviewed_by ?? '未评审' }}</dd></div>
          <div><dt>plan</dt><dd class="mono">{{ featurePlans[String(feature.id)]?.plan_key ?? '尚无计划' }}</dd></div>
        </dl>

        <p class="muted">计划任务 {{ featurePlans[String(feature.id)]?.task_count ?? 0 }}张 · dispatch={{ featurePlans[String(feature.id)]?.status === 'plan_latest' ? '未自动跑（需批准+真实profile）' : '尚无计划' }}</p>
        <div class="filter-row wrap">
          <span v-for="gate in (featurePlans[String(feature.id)]?.human_gates ?? [])" :key="`${feature.id}-${gate.code}`"
                class="pill-badge status-dot" :class="gateTone(planGateState(feature, gate.code))">
            {{ gate.code }} · {{ planGateState(feature, gate.code) }}
          </span>
        </div>

        <div class="filter-row wrap">
          <button class="btn btn-ghost" type="button"
                  :disabled="planActionKey === `${feature.id}:review` || Boolean(feature.reviewed_by)"
                  @click="reviewFeature(feature)">
            {{ planActionKey === `${feature.id}:review` ? '评审中…' : (feature.reviewed_by ? '已人工评审' : '人工评审 feature') }}
          </button>
          <button class="btn btn-ghost" type="button"
                  :disabled="planActionKey === `${feature.id}:plan` || featurePlans[String(feature.id)]?.status === 'plan_latest'"
                  @click="generatePlan(feature)">
            {{ planActionKey === `${feature.id}:plan` ? '生成中…' : (featurePlans[String(feature.id)]?.status === 'plan_latest' ? '计划已生成（H0人工确认）' : '人工确认并生成计划') }}
          </button>
        </div>

        <div class="filter-row wrap">
          <button v-for="gate in ['H1', 'H2']" :key="`${feature.id}-approve-${gate}`"
                  class="btn btn-primary" type="button"
                  :disabled="planActionKey === `${feature.id}:${gate}` || planGateState(feature, gate) === 'approved_by_human'"
                  @click="approvePlanGate(feature, gate)">
            {{ planActionKey === `${feature.id}:${gate}` ? '批准中…' : (planGateState(feature, gate) === 'approved_by_human' ? `${gate} 已批` : `人工批准 ${gate}`) }}
          </button>
          <button class="btn btn-primary" type="button"
                  :disabled="dispatchLoadingId === feature.id"
                  @click="dispatchReal(feature)">
            {{ dispatchLoadingId === feature.id ? '派发中…' : '真派发到Hermes（需H1+H2已批）' }}
          </button>
        </div>

        <template v-if="featureLinks[String(feature.id)]?.count">
          <p class="muted">真实 Hermes link {{ featureLinks[String(feature.id)]?.count }}张 · board={{ project?.board_slug ?? '未写' }}</p>
          <ul class="list-stack">
            <li v-for="link in (featureLinks[String(feature.id)]?.items ?? [])" :key="`${feature.id}-link-${link.hermes_task_id}`" class="list-row">
              <strong>{{ link.role_code }} → {{ link.assignee_profile ?? 'assignee未记录' }}</strong>
              <span class="muted mono">{{ link.hermes_task_id }} · {{ link.task_id ?? '' }}</span>
            </li>
          </ul>
        </template>
      </article>
    </section>
  </template>

  <ProjectChatPane v-if="tab === 'chat'" :project-id="projectId" />
  <TerminalDrawer v-if="tab === 'terminal'" :project-id="projectId" />

  <template v-if="tab === 'git'">
    <div class="dashboard-columns">
      <article class="card">
        <header class="card-head"><h3>Git status / log / diff</h3><small>{{ project?.default_branch ?? 'main' }}</small></header>
        <div class="filter-row">
          <select v-model="gitAction" aria-label="Git动作">
            <option value="status">status</option>
            <option value="log">log -5</option>
            <option value="diff">diff</option>
          </select>
          <button class="btn btn-ghost" type="button" :disabled="loadingGit" @click="loadGit">{{ loadingGit ? '读取中…' : '刷新 Git' }}</button>
        </div>
        <template v-if="gitResult">
          <p v-if="gitResult.status === 'git_unavailable'" class="empty-state"><strong>workspace 不是 Git 仓库</strong>{{ gitResult.message }}</p>
          <pre v-else class="diff-pane"><span class="code-path">{{ gitResult.action }} · {{ gitResult.status }}</span>{{ gitResult.output || '（无输出）' }}</pre>
        </template>
        <p v-else class="muted">尚未读取 Git 状态。</p>
      </article>

      <article class="card">
        <header class="card-head"><h3>C3 Git 真实记录操作</h3><small>{{ gitOperations?.count ?? 0 }}条 DB record</small></header>
        <p class="muted">init/fetch/pull 只在本项目 safe-root 执行；每步写 gitoperation(action/branch/remote/head_sha/result)。权限走项目 ACL，跨账号404。</p>
        <div class="filter-row wrap">
          <select v-model="gitOperation" aria-label="Git操作类型">
            <option value="init">init</option>
            <option value="fetch">fetch</option>
            <option value="pull">pull --ff-only</option>
          </select>
          <input v-model="gitBranch" class="field-input mono" placeholder="main" aria-label="Git branch" />
          <button class="btn btn-primary" type="button" :disabled="gitOperationLoading" @click="runGitOperation">
            {{ gitOperationLoading ? '执行中…' : `真实 ${gitOperation}` }}
          </button>
        </div>
        <template v-if="gitOperationResult">
          <p class="muted">{{ gitOperationResult.action }} · status={{ gitOperationResult.status }} · record={{ gitOperationResult.record_id ?? '—' }} · head={{ (gitOperationResult.head_sha ?? '').slice(0, 12) || '—' }}</p>
          <p v-if="gitOperationResult.error_class" class="alert-card">error={{ gitOperationResult.error_class }}</p>
        </template>

        <template v-if="gitOperations?.count">
          <ul class="list-stack">
            <li v-for="op in gitOperations.items" :key="`g-${op.id}`" class="list-row">
              <strong>#{{ op.id }} {{ op.action }} · {{ op.result_status }}</strong>
              <span class="muted mono">{{ op.branch }} · head={{ (op.head_sha ?? '').slice(0, 12) || '—' }} · {{ op.created_at }}</span>
              <span class="muted mono">remote={{ op.remote_url ?? '无remote' }}</span>
            </li>
          </ul>
        </template>
        <p v-else class="empty-state">尚无 GitOperation 记录；不伪造操作成功。</p>
      </article>
    </div>
  </template>

  <footer class="card-foot">v0.25-C2/C3/D1/D2：dispatch-real按真实Hermes namespace建卡+link.assignee_profile；Git init/fetch/pull写gitoperation记录；团队硬删先reassign卡再删profile；项目typed slug→profiles/board/workspace/DB级联。无namespace/CLI失败均如实显示，不伪造task_id/running。</footer>
</template>
