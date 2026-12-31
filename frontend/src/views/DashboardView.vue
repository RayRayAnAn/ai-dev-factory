<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import Icon from '../components/Icon.vue';
import { fetchJson } from '../api.ts';
import { useAppStore } from '../stores/app.ts';
import { boardLabel, projectionStatusLabel } from '../uiLabels.ts';

interface TeamResponse {
  member_count: number;
  spawn_supported?: boolean;
}

const store = useAppStore();
const selectedProjectId = ref<number | null>(null);
const team = ref<TeamResponse | null>(null);
const teamLoading = ref(false);
const teamError = ref('');

onMounted(async () => {
  if (!store.projects.length) await store.loadProjects(true);
  selectedProjectId.value = store.projects[0]?.id ?? null;
  await loadTeam();
  await store.loadProjection(true, activeProject.value?.board_slug ?? undefined);
});

async function loadTeam(): Promise<void> {
  const project = activeProject.value;
  team.value = null;
  teamError.value = '';
  if (!project) return;
  teamLoading.value = true;
  try {
    team.value = await fetchJson<TeamResponse>(`/api/projects/${project.id}/team`);
  } catch (err) {
    teamError.value = (err as Error).message;
  } finally {
    teamLoading.value = false;
  }
}

async function onProjectChange(): Promise<void> {
  await loadTeam();
  await store.loadProjection(true, activeProject.value?.board_slug ?? undefined);
}

const activeProject = computed(() =>
  store.projects.find((item) => item.id === selectedProjectId.value) ?? null,
);

const nextAction = computed(() => {
  const project = activeProject.value;
  if (!project) return { label: '新建项目', to: '/projects', tone: 'badge-neutral' };
  if (teamLoading.value) return { label: '读取项目团队…', to: `/projects/${project.id}`, tone: 'badge-working' };
  if (teamError.value) return { label: '团队读取失败', to: `/projects/${project.id}`, tone: 'badge-danger' };
  if ((team.value?.member_count ?? 0) === 0) {
    return { label: '创建项目团队', to: `/projects/${project.id}?tab=team`, tone: 'badge-danger' };
  }
  if (!project.board_slug) {
    return { label: '绑定看板 Board', to: `/projects/${project.id}`, tone: 'badge-working' };
  }
  return { label: '继续开发 Feature', to: `/projects/${project.id}`, tone: 'badge-ok' };
});

const teamLabel = computed(() => {
  if (teamLoading.value) return '读取中';
  if (teamError.value) return '读取失败';
  return `${team.value?.member_count ?? 0} 成员`;
});

const projectStats = computed(() => {
  const features = store.features.filter((item) => item.project_id === activeProject.value?.id);
  return [
    { label: '项目', value: store.counts.projects },
    { label: '文档', value: store.docs.filter((item) => item.project_id === activeProject.value?.id).length },
    { label: 'Features', value: features.length },
    { label: '开发中', value: features.filter((item) => item.status === '开发中').length },
    { label: '看板任务', value: store.projection?.counts.total ?? 0 },
    { label: '需要你', value: store.projection?.counts.needs_you ?? 0 },
  ];
});
</script>

<template>
  <section class="page-head">
    <div>
      <h1>项目总览与下一步</h1>
    </div>
  </section>

  <template v-if="store.projects.length">
    <article class="card active-project-card" aria-live="polite">
      <header class="card-head">
        <h3>当前项目</h3>
        <span class="pill-badge status-dot" :class="nextAction.tone">{{ nextAction.label }}</span>
      </header>

      <div class="project-picker-row">
        <label for="dashboard-project">选择项目</label>
        <select id="dashboard-project" v-model.number="selectedProjectId" @change="onProjectChange">
          <option v-for="project in store.projects" :key="project.id" :value="project.id">
            {{ project.name }} · {{ project.slug }}
          </option>
        </select>
      </div>

      <dl class="meta-grid compact">
        <div><dt>项目</dt><dd>{{ activeProject?.name }}</dd></div>
        <div><dt>项目标识</dt><dd>{{ activeProject?.slug }}</dd></div>
        <div><dt>团队</dt><dd>{{ teamLabel }} · {{ team?.member_count ?? 0 }}名成员</dd></div>
        <div><dt>看板</dt><dd>{{ boardLabel(activeProject?.board_slug) }}</dd></div>
        <div><dt>看板状态</dt><dd>{{ projectionStatusLabel(store.projection?.status) }}</dd></div>
      </dl>

      <footer class="card-foot">
        <RouterLink :to="nextAction.to" class="btn btn-primary">{{ nextAction.label }}</RouterLink>
        <RouterLink :to="`/projects/${activeProject?.id}`" class="btn btn-ghost">
          <Icon name="projects" :size="17" />
          打开项目 IDE
        </RouterLink>
      </footer>
    </article>

    <section class="stats-grid" aria-label="当前项目统计">
      <article v-for="card in projectStats" :key="card.label" class="card stat-card">
        <strong>{{ card.value }}</strong>
        <span>{{ card.label }}</span>
      </article>
    </section>

    <article class="card guide-card">
      <header class="card-head">
        <h3>上手入口</h3>
        <span>{{ store.health?.status ?? '读取中' }}</span>
      </header>
      <footer class="card-foot">
        <RouterLink to="/settings" class="btn btn-ghost">全部入口</RouterLink>
        <a href="/docs-site/guide/index.html" target="_blank" rel="noreferrer" class="btn btn-ghost">使用指南</a>
      </footer>
    </article>
  </template>

  <article v-else class="card empty-state project-empty">
    <strong>还没有项目</strong>
    <p class="muted">工作台还没有可见项目。先新建一个项目；再进 IDE 创建团队、绑定看板后，Chat才可用。</p>
    <RouterLink to="/projects" class="btn btn-primary">新建第一个项目</RouterLink>
  </article>
</template>
