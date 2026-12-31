<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { useRouter } from 'vue-router';
import ProjectChatPane from '../components/ProjectChatPane.vue';
import { ApiError, fetchJson } from '../api.ts';
import type {
  Project,
  ProjectDocsTreeResponse,
  WorkspaceListing,
} from '../types.ts';
import { workspaceStatus } from '../uiLabels.ts';

interface EnvironmentInfo {
  status: 'ok' | 'unconfigured';
  description_md?: string;
  constraints_md?: string;
  database_kind?: string | null;
  frontend_type?: string;
  frontend_stack?: string;
  frontend_port?: number | null;
  backend_type?: string;
  backend_stack?: string;
  backend_runtime_context?: string | null;
  backend_port?: number | null;
  runtime_host?: string;
}

interface RuntimeInfo {
  status: 'ok' | 'unconfigured';
  frontend?: { address: string; status: 'online' | 'offline' | 'unconfigured'; stack?: string };
  backend?: { address: string; status: 'online' | 'offline' | 'unconfigured'; stack?: string };
}

interface FileReadResponse {
  status: string;
  content?: string;
  size?: number;
}

const props = defineProps<{ id: string }>();
const router = useRouter();
const projectId = computed(() => Number(props.id));
type LeftMode = 'code' | 'docs';
const leftMode = ref<LeftMode>('code');
const project = ref<Project | null>(null);
const listing = ref<WorkspaceListing | null>(null);
const currentPath = ref('');
const selectedFile = ref('');
const fileContent = ref('');
const docsTree = ref<ProjectDocsTreeResponse | null>(null);
const environment = ref<EnvironmentInfo | null>(null);
const runtime = ref<RuntimeInfo | null>(null);
const loadingFiles = ref(false);
const loadingDocs = ref(false);
const pageError = ref('');

onMounted(async () => {
  try {
    project.value = await fetchJson<Project>(`/api/projects/${projectId.value}`);
  } catch (err) {
    if (err instanceof ApiError && err.statusCode === 404) {
      await router.replace('/projects');
      return;
    }
    pageError.value = `项目读取失败：${(err as Error).message}`;
  }
  await Promise.all([loadFiles(''), loadDocsTree(), loadEnvironment(), loadRuntime()]);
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
    pageError.value = `代码目录读取失败：${(err as Error).message}`;
  } finally {
    loadingFiles.value = false;
  }
}

async function openFile(path: string) {
  selectedFile.value = path;
  try {
    const query = new URLSearchParams({ project_id: String(projectId.value), path });
    const body = await fetchJson<FileReadResponse>(`/api/workspace/file?${query.toString()}`);
    fileContent.value = body.status === 'ok'
      ? (body.content ?? '')
      : `未返回内容（${body.size ?? 0} bytes，${body.status}）`;
  } catch (err) {
    fileContent.value = `读取失败：${(err as Error).message}`;
  }
}

async function loadDocsTree() {
  loadingDocs.value = true;
  try {
    docsTree.value = await fetchJson<ProjectDocsTreeResponse>(`/api/projects/${projectId.value}/docs-tree`);
  } catch (err) {
    pageError.value = `文档目录读取失败：${(err as Error).message}`;
  } finally {
    loadingDocs.value = false;
  }
}

async function loadEnvironment() {
  try {
    environment.value = await fetchJson<EnvironmentInfo>(`/api/projects/${projectId.value}/environment`);
  } catch {
    environment.value = null;
  }
}

async function loadRuntime() {
  try {
    runtime.value = await fetchJson<RuntimeInfo>(`/api/projects/${projectId.value}/runtime`);
  } catch {
    runtime.value = null;
  }
}

function fileSize(bytes: number): string {
  if (!bytes) return '0 B';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1048576) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1048576).toFixed(1)} MB`;
}

function runtimeTone(status?: string): 'badge-ok' | 'badge-warn' {
  return status === 'online' ? 'badge-ok' : 'badge-warn';
}

function runtimeLabel(status?: string): string {
  if (status === 'online') return '在线';
  if (status === 'offline') return '离线';
  return '未配置';
}
</script>

<template>
  <section class="dev-page-head">
    <div>
      <h1>{{ project?.name || '项目开发页' }}</h1>
      <div class="dev-head-row">
        <span class="pill-badge badge-ok">项目开发工作台</span>
        <RouterLink :to="{ path: `/projects/${projectId}/ide` }" class="btn btn-ghost">团队/任务/Git 高级工作区 →</RouterLink>
      </div>
    </div>
  </section>

  <p v-if="pageError" class="form-error">{{ pageError }}</p>
  <article v-if="!project && !pageError" class="empty-state">
    <strong>项目不存在或不属于当前账号</strong>
  </article>

  <section v-else-if="project" class="dev-workbench">
    <aside class="card dev-explorer">
      <header class="explorer-head">
        <h2>项目文件</h2>
        <div class="explorer-switch">
          <button type="button" :class="{ active: leftMode === 'code' }" @click="leftMode = 'code'; loadFiles('')">代码目录</button>
          <button type="button" :class="{ active: leftMode === 'docs' }" @click="leftMode = 'docs'; loadDocsTree()">文档目录（不入 Git）</button>
        </div>
      </header>

      <template v-if="leftMode === 'code'">
        <div class="explorer-path">
          <button class="btn btn-ghost" type="button" :disabled="currentPath === ''"
                  @click="loadFiles(listing?.parent ?? '')">← 上级</button>
          <span>{{ currentPath || '代码根目录' }}</span>
        </div>

        <p v-if="loadingFiles" class="muted">读取项目代码目录…</p>
        <div v-else-if="listing?.status === 'ok'" class="file-list dev-file-list">
          <button v-for="entry in listing.items" :key="entry.path"
                  class="file-row" type="button"
                  @click="entry.type === 'dir' ? loadFiles(entry.path) : openFile(entry.path)">
            <span class="file-icon" aria-hidden>
              <svg v-if="entry.type === 'dir'" viewBox="0 0 24 20" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 5h6l2-2h10v14H3z"/></svg>
              <svg v-else viewBox="0 0 24 22" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M6 2h7l5 5v13H6z"/><path d="M13 2v6h6"/></svg>
            </span>
            <span class="file-name">{{ entry.name }}</span>
            <small v-if="entry.type === 'dir'" class="file-meta">文件夹</small>
            <span v-else class="pill-badge badge-neutral file-meta">{{ fileSize(entry.size) }}</span>
          </button>
        </div>
        <p v-else class="empty-state"><strong>代码目录为空或不可读</strong></p>

        <pre v-if="fileContent" class="dev-file-preview"><span>{{ selectedFile }}</span>{{ fileContent }}</pre>
      </template>

      <template v-else>
        <p class="field-hint">文档模板与上传文件存放在独立文档库；不随代码 Git 提交推送。</p>
        <div class="explorer-path">
          <span><strong>独立文档目录</strong> · {{ project?.docs_independent_of_git ? '不入 Git' : '项目内目录' }}</span>
          <button class="btn btn-ghost" type="button" :disabled="loadingDocs" @click="loadDocsTree">
            {{ loadingDocs ? '刷新中…' : '刷新目录' }}
          </button>
        </div>
        <template v-if="docsTree?.status === 'ok' && docsTree.groups">
          <div class="dev-doc-groups">
            <article v-for="group in docsTree.groups" :key="`doc-${group.stage_dir}`" class="dev-doc-group">
              <header>
                <span class="doc-folder-icon" aria-hidden><svg viewBox="0 0 24 20" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 5h6l2-2h10v14H3z"/></svg></span>
                <strong>{{ group.stage_dir }}</strong>
                <span class="pill-badge badge-neutral">{{ group.files.length }}份</span>
              </header>
              <ul class="dev-doc-files">
                <li v-for="file in group.files.slice(0, 5)" :key="`f-${group.stage_dir}-${file.path}`" class="doc-file-row">
                  <span class="doc-file-icon" aria-hidden><svg viewBox="0 0 24 22" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M6 2h7l5 5v13H6z"/><path d="M13 2v6h6"/></svg></span>
                  <span class="doc-file-path">{{ file.path }}</span><small>{{ fileSize(file.size) }}</small>
                </li>
              </ul>
            </article>
          </div>
        </template>
        <p v-else class="empty-state"><strong>项目文档目录尚未落盘</strong></p>
      </template>
    </aside>

    <section class="dev-chat-column">
      <ProjectChatPane :project-id="projectId" />
    </section>

    <aside class="card dev-info">
      <header>
        <h2>项目概览</h2>
        <span class="pill-badge badge-ok">{{ project.docs_independent_of_git ? '独立文档目录 · 不入Git' : workspaceStatus(project.workspace_root) }}</span>
      </header>

      <article class="info-block">
        <h3>项目简介</h3>
        <p>{{ environment?.description_md || '尚未填写项目简介；可在新建向导第1步补充。' }}</p>
      </article>

      <article class="info-block">
        <h3>技术架构简介</h3>
        <dl class="dev-meta">
          <div><dt>前端</dt><dd>{{ environment?.frontend_type || 'Vue3' }} · {{ environment?.frontend_stack || '尚未配置' }}</dd></div>
          <div><dt>后端</dt><dd>{{ environment?.backend_type || 'FastAPI' }} · {{ environment?.backend_stack || '尚未配置' }}</dd></div>
          <div><dt>数据库</dt><dd>{{ environment?.database_kind || '尚未配置' }}</dd></div>
          <div><dt>代码目录</dt><dd>{{ workspaceStatus(project.workspace_root) }}</dd></div>
          <div><dt>文档目录</dt><dd>{{ project.docs_root ? (project.docs_independent_of_git ? '独立文档库已初始化 · 不入 Git' : '项目内文档目录') : '尚未初始化' }}</dd></div>
          <div><dt>运行约束</dt><dd>{{ environment?.constraints_md || '未填写' }}</dd></div>
        </dl>
      </article>

      <article class="info-block runtime-block">
        <h3>本地运行地址与端口</h3>
        <template v-if="runtime?.status === 'ok'">
          <div class="dev-runtime-row">
            <span>前端</span>
            <strong>{{ runtime.frontend?.address || '未配置' }}</strong>
            <span class="pill-badge" :class="runtimeTone(runtime.frontend?.status)">{{ runtimeLabel(runtime.frontend?.status) }}</span>
          </div>
          <div class="dev-runtime-row">
            <span>后端</span>
            <strong>{{ runtime.backend?.address || '未配置' }}</strong>
            <span class="pill-badge" :class="runtimeTone(runtime.backend?.status)">{{ runtimeLabel(runtime.backend?.status) }}</span>
          </div>
        </template>
        <p v-else class="muted">{{ runtime?.status === 'unconfigured' ? '尚未保存前端/后端端口配置。' : '运行探测不可用；未伪造在线状态。' }}</p>
      </article>
    </aside>
  </section>
</template>

<style scoped>
.dev-page-head {
  display: flex;
  min-width: 0;
  align-items: flex-start;
}

.dev-head-row {
  display: flex;
  gap: .65rem;
  align-items: center;
  margin-top: clamp(.55rem, 1.4vw, .8rem);
}

.dev-workbench {
  display: grid;
  min-width: 0;
  gap: clamp(.75rem, 1.6vw, 1rem);
  align-items: stretch;
}

.dev-explorer,
.dev-info {
  display: flex;
  min-width: 0;
  flex-direction: column;
  padding: clamp(.75rem, 1.8vw, .95rem);
}

.explorer-head {
  display: flex;
  min-width: 0;
  align-items: center;
  justify-content: space-between;
  gap: clamp(.65rem, 1.5vw, .85rem);
}

.explorer-switch {
  display: flex;
  min-width: 0;
  gap: clamp(.55rem, 1.2vw, .7rem);
}

.explorer-switch > button {
  min-height: 38px;
  padding: .35rem clamp(.65rem, 1.6vw, .85rem);
  border-radius: .55rem;
  border: 1px solid var(--line);
  background: transparent;
  color: var(--muted);
  transition:
    border-color .18s ease,
    background-color .2s ease,
    color .15s ease,
    transform .14s ease;
}

.explorer-switch > button:hover {
  border-color: var(--accent);
  background: var(--accent-wash);
  color: var(--ink);
  transform: translateY(-1px);
}

.explorer-switch > button.active {
  border-color: var(--accent-wash);
  background: var(--accent-wash);
  color: var(--ink);
}

.explorer-path {
  display: flex;
  gap: clamp(.7rem, 1.6vw, .9rem);
  align-items: center;
  padding-bottom: clamp(.55rem, 1.2vw, .75rem);
  margin-top: clamp(.65rem, 1.5vw, .85rem);
  border-bottom: 1px solid var(--line);
}

.explorer-path > span {
  min-width: 0;
  overflow-wrap: anywhere;
}

.explorer-path .btn {
  min-height: 36px;
  padding-inline: clamp(.62rem, 1.4vw, .78rem);
  border-color: var(--line);
  background: var(--surface-2);
  color: var(--ink);
}

.explorer-path .btn:hover {
  border-color: var(--accent);
  background: var(--accent-wash);
  transform: translateY(-1px);
}

.dev-file-list,
.dev-doc-groups {
  flex: 1 0 auto;
  margin-top: clamp(.5rem, 1.2vw, .65rem);
}

.dev-file-preview {
  max-height: clamp(10rem, 26vw, 18rem);
  overflow: auto;
}

.dev-doc-groups {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: clamp(.45rem, 1.2vw, .65rem);
}

.dev-doc-group {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: .45rem;
  padding-bottom: clamp(.35rem, 1vw, .55rem);
  border-bottom: 1px solid var(--line);
}

.dev-doc-group > header {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: clamp(.55rem, 1.2vw, .7rem);
}

.doc-folder-icon,
.doc-file-icon {
  display: inline-grid;
  place-items: center;
  flex: none;
  width: 24px;
  height: 22px;
  border-radius: .45rem;
  background: var(--accent-wash);
  color: var(--accent-strong);
}

.doc-folder-icon svg { width: 15px; height: 13px; }
.doc-file-icon {
  width: 20px;
  height: 18px;
  background: transparent;
}
.doc-file-icon svg { width: 13px; height: 12px; color: var(--muted); }

.dev-doc-group > header strong {
  min-width: 0;
  overflow-wrap: anywhere;
}

.dev-doc-group > header .pill-badge {
  margin-left: auto;
}

.dev-doc-files {
  min-width: 0;
  margin: .35rem 0 0;
  padding-left: clamp(.8rem, 1.6vw, 1.05rem);
}

.doc-file-row {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: clamp(.55rem, 1.2vw, .7rem);
  padding-block: .18rem;
}

.doc-file-row:hover {
  color: var(--ink);
}

.doc-file-path {
  min-width: 0;
  flex: 1 1 auto;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-size: clamp(.68rem, 1.5vw, .78rem);
  line-height: 1.35;
}

.doc-file-row small {
  flex: none;
  color: var(--muted);
}

.dev-chat-column {
  display: flex;
  min-width: 0;
  align-items: stretch;
  padding: clamp(.45rem, 1.2vw, .65rem);
  border: 0;
  border-radius: clamp(.55rem, 1.2vw, .75rem);
  background: transparent;
}

.dev-info > header {
  display: flex;
  min-width: 0;
  align-items: center;
  justify-content: space-between;
}

.info-block {
  margin-top: clamp(.65rem, 1.5vw, .85rem);
}

.info-block > h3 {
  margin-bottom: .45rem;
}

.dev-meta {
  display: grid;
  gap: clamp(.65rem, 1.4vw, .8rem);
}

.dev-meta > div {
  display: flex;
  min-width: 0;
  align-items: baseline;
  gap: clamp(.55rem, 1.2vw, .7rem);
}

.dev-meta dt {
  flex: none;
  width: clamp(3.8rem, 9vw, 4.6rem);
  color: var(--muted);
}

.dev-meta dd {
  min-width: 0;
  overflow-wrap: anywhere;
}

.dev-runtime-row {
  display: flex;
  min-width: 0;
  align-items: center;
  justify-content: space-between;
  gap: clamp(.65rem, 1.4vw, .85rem);
}

@media (min-width: 768px) {
  .dev-workbench {
    grid-template-columns: minmax(14rem, 22%) minmax(0, 1fr) minmax(16rem, 24%);
    align-items: stretch;
    min-height: calc(100svh - clamp(12rem, 26vw, 16rem));
  }

  .dev-chat-column,
  .dev-explorer,
  .dev-info {
    min-height: 0;
  }
}

@media (max-width: 767px) {
  .dev-workbench {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
