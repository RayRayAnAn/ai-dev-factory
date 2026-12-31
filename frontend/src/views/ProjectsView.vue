<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { useRouter } from 'vue-router';
import ProjectCreateWizard from '../components/ProjectCreateWizard.vue';
import { ApiError, fetchJson } from '../api.ts';
import type { Account, AccountSessionResponse, Project } from '../types.ts';
import { useAppStore } from '../stores/app.ts';
import { boardLabel, workspaceStatus } from '../uiLabels.ts';

const store = useAppStore();
const router = useRouter();
const account = ref<Account | null>(null);
const wizardOpen = ref(false);
const localError = ref('');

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

function toggleWizard() {
  wizardOpen.value = !wizardOpen.value;
  localError.value = '';
}

async function onProjectCreated(project: Project) {
  wizardOpen.value = false;
  await store.loadProjects();
  router.push({ path: `/projects/${project.id}` });
}

function workspaceLabel(project: Project) {
  return project.repo_owner && project.repo_name
    ? `${project.repo_owner}/${project.repo_name}`
    : '远程仓库未配置';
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
    <button v-if="account" class="form-toggle-btn" type="button" :aria-expanded="wizardOpen" @click="toggleWizard">
      {{ wizardOpen ? '收起新建向导' : '＋ 新建项目' }}
    </button>
    <p v-else class="muted">未认证访问由独立入口页接管，工作台只面向已登录账号。</p>

    <ProjectCreateWizard
      v-if="wizardOpen && account"
      :account="account"
      @created="onProjectCreated"
      @close="wizardOpen = false"
    />

    <p v-if="localError" class="form-error">{{ localError }}</p>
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
        <RouterLink :to="{ path: `/projects/${project.id}` }" class="btn btn-ghost">进入项目开发页 →</RouterLink>
      </footer>
    </article>
  </div>
</template>
