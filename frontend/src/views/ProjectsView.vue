<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue';
import { ApiError, fetchJson } from '../api.ts';
import type { Account, AccountSessionResponse, Project } from '../types.ts';
import { useAppStore } from '../stores/app.ts';
import { boardLabel, workspaceStatus } from '../uiLabels.ts';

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
    localError.value = '请先登录后再创建项目。';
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
      <h1>我的项目</h1>

      <div class="account-row">
        <span class="pill-badge badge-neutral">{{ account ? `账号 · ${account.nickname}` : '未登录' }}</span>
      </div>
    </div>
  </section>

  <section class="panel form-panel">
    <button v-if="account" class="form-toggle-btn" type="button" :aria-expanded="formOpen" @click="toggleForm">
      {{ formOpen ? '收起新建表单' : '＋ 新建项目' }}
    </button>
    <p v-else class="muted">未认证访问由独立入口页接管，工作台只面向已登录账号。</p>
    <div v-if="formOpen" class="card form-card">
      <form @submit.prevent="submit">
        <div class="form-grid">
          <label class="field"><span>项目名 *</span><input v-model="form.name" placeholder="例如：走查演示项目" /><small class="field-hint">团队看到和引用的项目名称。</small></label>
          <label class="field"><span>项目标识 *</span><input v-model="form.slug" placeholder="例如：walkthrough-demo-20261229" /><small class="field-hint">建议小写字母、数字和连字符；用作项目目录与看板标识。</small></label>
          <label v-if="!account" class="field"><span>项目目录（本机）*</span><input v-model="form.workspace_root" placeholder="已有项目的本机目录" /><small class="field-hint">未登录模式才填；已登录由账号自动分配。</small></label>
          <label class="field"><span>默认分支</span><select v-model="form.default_branch"><option value="main">main（默认）</option><option value="master">master</option></select><small class="field-hint">项目 Git 操作使用的默认分支名。</small></label>
          <label class="field"><span>仓库所属</span><input v-model="form.repo_owner" placeholder="GitHub 账号或组织（可留空）" /><small class="field-hint">填写后用于绑定远程仓库；可留空。</small></label>
          <label class="field"><span>仓库名</span><input v-model="form.repo_name" placeholder="例如：ai-dev-factory（可留空）" /><small class="field-hint">与仓库所属一起绑定 Git 远程；可留空。</small></label>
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
  </section>

  <div v-else class="entity-grid">
    <article v-for="project in store.projects" :key="project.id" class="card entity-card">
      <header class="card-head">
        <h3>{{ project.name }}</h3>
        <span class="pill-badge status-dot badge-ok">{{ project.default_branch }}</span>
      </header>
      <dl class="meta-grid compact">
        <div><dt>项目标识</dt><dd>{{ project.slug }}</dd></div>
        <div><dt>项目目录</dt><dd>{{ workspaceStatus(project.workspace_root) }}</dd></div>
        <div><dt>远程仓库</dt><dd>{{ workspaceLabel(project) }}</dd></div>
        <div><dt>看板</dt><dd>{{ boardLabel(project.board_slug) }}</dd></div>
      </dl>
      <footer class="card-foot">
        <RouterLink :to="{ path: `/projects/${project.id}` }" class="btn btn-ghost">打开项目 IDE →</RouterLink>
      </footer>
    </article>
  </div>
</template>