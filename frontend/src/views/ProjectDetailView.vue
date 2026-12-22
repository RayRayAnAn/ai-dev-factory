<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { fetchJson } from '../api.ts';
import type { GitResult, Project, WorkspaceListing } from '../types.ts';

const props = defineProps<{ id: string }>();
const projectId = computed(() => Number(props.id));
const project = ref<Project | null>(null);
const listing = ref<WorkspaceListing | null>(null);
const gitResult = ref<GitResult | null>(null);
const currentPath = ref('');
const fileContent = ref<string>('');
const selectedFile = ref('');
const message = ref('');
const gitAction = ref<'status' | 'log' | 'diff'>('status');
const loadingFiles = ref(false);
const loadingGit = ref(false);

async function loadProject() {
  try {
    project.value = await fetchJson<Project>(`/api/projects/${projectId.value}`);
  } catch (err) {
    message.value = `项目读取失败：${(err as Error).message}`;
  }
}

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
  try {
    const query = new URLSearchParams({ project_id: String(projectId.value), path });
    const body = await fetchJson<{ status: string; content?: string; size?: number }>(`/api/workspace/file?${query.toString()}`);
    if (body.status === 'ok') {
      fileContent.value = body.content ?? '';
    } else if (body.status === 'binary_unavailable') {
      fileContent.value = `二进制文件，未返回内容（${body.size ?? 0} bytes）。`;
    } else {
      fileContent.value = `文件过大，未返回内容（${body.size ?? 0} bytes）。`;
    }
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

onMounted(async () => {
  await loadProject();
  await Promise.all([loadFiles(''), loadGit()]);
});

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
      <p class="kicker">PROJECT WORKSPACE</p>
      <h1>{{ project?.name ?? '项目详情' }}</h1>
      <p class="mono">{{ project?.workspace_root ?? '读取中' }}</p>
    </div>
  </section>

  <p v-if="message" class="alert-card">{{ message }}</p>

  <div class="dashboard-columns">
    <article class="card">
      <header class="card-head">
        <h3>Files pane</h3>
        <small>{{ listing?.root ?? 'workspace' }}</small>
      </header>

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
      <header class="card-head">
        <h3>Git status / diff</h3>
        <small>{{ project?.default_branch ?? 'main' }}</small>
      </header>

      <div class="filter-row">
        <select v-model="gitAction" aria-label="Git动作">
          <option value="status">status</option>
          <option value="log">log -5</option>
          <option value="diff">diff</option>
        </select>
        <button class="btn btn-ghost" type="button" :disabled="loadingGit" @click="loadGit">
          {{ loadingGit ? '读取中…' : '刷新 Git' }}
        </button>
      </div>

      <template v-if="gitResult">
        <p v-if="gitResult.status === 'git_unavailable'" class="empty-state">
          <strong>workspace 不是 Git 仓库</strong>
          {{ gitResult.message }}
        </p>
        <pre v-else class="diff-pane"><span class="code-path">{{ gitResult.action }} · {{ gitResult.status }}</span>{{ gitResult.output || '（无输出）' }}</pre>
      </template>
      <p v-else class="muted">尚未读取 Git 状态。</p>

      <dl class="meta-grid compact">
        <div><dt>repo owner/name</dt><dd>{{ project?.repo_owner ?? '未配置' }} / {{ project?.repo_name ?? '未配置' }}</dd></div>
        <div><dt>board slug</dt><dd>{{ project?.board_slug ?? '未接线' }}</dd></div>
      </dl>
    </article>
  </div>
</template>
