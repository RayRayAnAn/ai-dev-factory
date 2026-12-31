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
          <button type="button" :class="{ active: leftMode === 'docs' }" @click="leftMode = 'docs'; loadDocsTree()">文档上传目录</button>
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
            <span class="file-type">{{ entry.type === 'dir' ? 'DIR' : 'FILE' }}</span>
            <span class="file-name">{{ entry.name }}</span>
            <span class="file-meta">{{ fileSize(entry.size) }}</span>
          </button>
        </div>
        <p v-else class="empty-state"><strong>代码目录为空或不可读</strong></p>

        <pre v-if="fileContent" class="dev-file-preview"><span>{{ selectedFile }}</span>{{ fileContent }}</pre>
      </template>

      <template v-else>
        <p class="field-hint">项目文档按 00–08 阶段存放；上传附件在中间 Chat，不伪造目录。</p>
        <div class="explorer-path">
          <span>项目文档上传目录</span>
          <button class="btn btn-ghost" type="button" :disabled="loadingDocs" @click="loadDocsTree">
            {{ loadingDocs ? '刷新中…' : '刷新目录' }}
          </button>
        </div>
        <template v-if="docsTree?.status === 'ok' && docsTree.groups">
          <div class="dev-doc-groups">
            <article v-for="group in docsTree.groups" :key="`doc-${group.stage_dir}`" class="dev-doc-group">
              <strong>{{ group.stage_dir }} 阶段目录</strong>
              <span class="muted">{{ group.files.length }}份文件</span>
              <ul class="dev-doc-files">
                <li v-for="file in group.files.slice(0, 5)" :key="`f-${group.stage_dir}-${file.path}`">
                  <span>{{ file.path }}</span><small>{{ fileSize(file.size) }}</small>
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
        <span class="pill-badge badge-neutral">{{ workspaceStatus(project.workspace_root) }}</span>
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
  gap: .55rem;
}

.explorer-switch {
  display: flex;
  min-width: 0;
  gap: .5rem;
}

.explorer-switch > button {
  min-height: 36px;
  padding: .32rem .65rem;
  border-radius: .45rem;
  border: 1px solid var(--line);
  background: transparent;
  color: var(--muted);
}

.explorer-switch > button.active {
  border-color: var(--accent-wash);
  background: var(--accent-wash);
  color: var(--ink);
}

.explorer-path {
  display: flex;
  gap: .5rem;
  align-items: center;
  padding-bottom: clamp(.45rem, 1.2vw, .65rem);
  margin-top: clamp(.55rem, 1.4vw, .75rem);
  border-bottom: 1px solid var(--line);
}

.explorer-path > span {
  min-width: 0;
  overflow-wrap: anywhere;
}

.dev-file-list,
.dev-doc-groups {
  flex: 1 0 auto;
  margin-top: .5rem;
}

.dev-file-preview {
  max-height: clamp(10rem, 26vw, 18rem);
  overflow: auto;
}

.dev-doc-groups {
  display: flex;
  min-width: 0;
  flex-direction: column;
}

.dev-doc-group {
  display: grid;
  gap: .35rem .55rem;
  padding: clamp(.45rem, 1.2vw, .65rem);
  border-bottom: 1px solid var(--line);
}

.dev-doc-files {
  grid-column: span 2;
  margin: .35rem 0 0;
  padding-left: .9rem;
}

.dev-doc-files li {
  display: flex;
  justify-content: space-between;
  gap: .55rem;
}

.dev-chat-column {
  display: flex;
  min-width: 0;
  align-items: stretch;
  padding: clamp(.45rem, 1.2vw, .65rem);
  border: 1px solid var(--line);
  border-radius: clamp(.55rem, 1.2vw, .75rem);
  background: var(--surface-2);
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
  gap: .55rem;
}

.dev-runtime-row {
  display: flex;
  min-width: 0;
  align-items: center;
  justify-content: space-between;
  gap: .45rem;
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
