<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue';
import { ApiError, fetchJson } from '../api.ts';
import type { Account, AccountSessionResponse, Project } from '../types.ts';
import { useAppStore } from '../stores/app.ts';

const store = useAppStore();
const account = ref<Account | null>(null);
const formOpen = ref(false);
const submitting = ref(false);
const localError = ref('');
const form = reactive({
  name: '',
  slug: '',
  workspace_root: '/Users/rayray/staging_ai_dev',
  repo_owner: '',
  repo_name: '',
  default_branch: 'main',
});

async function loadSession() {
  try {
    const me = await fetchJson<AccountSessionResponse>('/api/accounts/me');
    account.value = me.account;
  } catch (err) {
    if (!(err instanceof ApiError && err.statusCode === 401)) localError.value = String(err);
    account.value = null;
  }
}

onMounted(() => {
  loadSession();
  if (!store.projects.length && !store.loadingProjects) store.loadProjects();
});

function toggleForm() {
  formOpen.value = !formOpen.value;
  localError.value = '';
}

async function submit() {
  if (!form.name.trim() || !form.slug.trim()) {
    localError.value = '项目名与 slug 必填。';
    return;
  }
  if (!account.value && !form.workspace_root.trim()) {
    localError.value = '未登录的 legacy 项目需要 workspace root。';
    return;
  }
  submitting.value = true;
  localError.value = '';
  try {
    const created = await fetchJson<Project>('/api/projects', {
      method: 'POST',
      body: JSON.stringify({
        name: form.name.trim(),
        slug: form.slug.trim(),
        workspace_root: account.value ? null : form.workspace_root.trim(),
        repo_owner: form.repo_owner.trim() || null,
        repo_name: form.repo_name.trim() || null,
        default_branch: form.default_branch.trim() || 'main',
      }),
    });
    store.notify(`项目「${created.name}」已创建`, 'success');
    await store.loadProjects();
    formOpen.value = false;
    Object.assign(form, { name: '', slug: '', repo_owner: '', repo_name: '' });
  } catch (err) {
    const message = err instanceof ApiError ? err.message : String(err);
    localError.value = `项目创建失败：${message}`;
    store.notify(`项目创建失败：${message}`, 'error');
  } finally {
    submitting.value = false;
  }
}

function workspaceLabel(project: Project) {
  return project.repo_owner && project.repo_name
    ? `${project.repo_owner}/${project.repo_name}`
    : 'repo 未配置';
}
</script>

<template>
  <section class="page-head">
    <div>
      <p class="kicker">PROJECT REGISTRY</p>
      <h1>项目 registry</h1>
      <p>真实 workspace 路径、repo owner/name 与默认分支；CRUD持久化在 SQLite，空值明确标注。</p>
      <div class="account-row">
        <span>{{ account ? `账号：${account.nickname}` : '未登录 · 只能看 legacy LAN registry' }}</span>
        <RouterLink to="/login" class="btn btn-ghost">{{ account ? '账号/登出' : '登录 / 注册 →' }}</RouterLink>
      </div>
    </div>
  </section>

  <section class="panel form-panel">
    <button v-if="account" class="form-toggle-btn" type="button" :aria-expanded="formOpen" @click="toggleForm">
      {{ formOpen ? '收起新建表单' : '＋ 新建项目' }}
    </button>
    <RouterLink v-else to="/login" class="btn btn-primary">登录后建项目 →</RouterLink>
    <div v-if="formOpen" class="card form-card">
      <form @submit.prevent="submit">
        <div class="form-grid">
          <label class="field"><span>项目名 *</span><input v-model="form.name" placeholder="AI Dev Factory" /></label>
          <label class="field"><span>slug *</span><input v-model="form.slug" placeholder="ai-dev-factory" /></label>
          <label v-if="!account" class="field"><span>workspace root *</span><input v-model="form.workspace_root" placeholder="/Users/user-ray/projects/ai-dev-factory" /></label>
          <p v-else class="field-note">登录账号目录自动：projects/{{ '<account>' }}/{{ form.slug || '<slug>' }} + 38 lifecycle docs</p>
          <label class="field"><span>默认分支</span><select v-model="form.default_branch"><option value="main">main</option><option value="master">master</option></select></label>
          <label class="field"><span>repo owner</span><input v-model="form.repo_owner" placeholder="RayRayAnAn（可留空）" /></label>
          <label class="field"><span>repo name</span><input v-model="form.repo_name" placeholder="ai-dev-factory（可留空）" /></label>
        </div>
        <p v-if="localError" class="form-error">{{ localError }}</p>
        <button class="btn btn-primary" type="submit" :disabled="submitting">
          {{ submitting ? '创建中…' : '建项目' }}
        </button>
      </form>
    </div>
  </section>

  <template v-if="store.loadingProjects && !store.projects.length">
    <div class="entity-grid">
      <article v-for="n in 3" :key="n" class="card skeleton-card">
        <div class="skeleton-line"></div>
        <div class="skeleton-line"></div>
      </article>
    </div>
  </template>

  <section v-else-if="!store.projects.length" class="empty-state">
    <strong>还没有项目</strong>
    <p>先建一个项目 registry，才能挂文档、Feature和真实 workspace files。没有 Hermes board 时不会伪造任务。</p>
    <RouterLink v-if="!account" to="/login" class="btn btn-primary">登录/注册后建项目 →</RouterLink>
    <button v-else class="btn btn-primary" type="button" @click="formOpen = true">＋ 新建项目</button>
  </section>

  <div v-else class="entity-grid">
    <article v-for="project in store.projects" :key="project.id" class="card entity-card">
      <header class="card-head">
        <h3>{{ project.name }}</h3>
        <span class="pill-badge status-dot badge-ok">{{ project.default_branch }}</span>
      </header>
      <dl class="meta-grid compact">
        <div><dt>slug</dt><dd>{{ project.slug }}</dd></div>
        <div><dt>workspace</dt><dd class="mono">{{ project.workspace_root }}</dd></div>
        <div><dt>repo</dt><dd>{{ workspaceLabel(project) }}</dd></div>
        <div><dt>board</dt><dd>{{ project.board_slug ?? '未接线' }}</dd></div>
      </dl>
      <footer class="card-foot">
        <RouterLink :to="{ path: `/projects/${project.id}` }" class="btn btn-ghost">打开 workspace →</RouterLink>
      </footer>
    </article>
  </div>
</template>
