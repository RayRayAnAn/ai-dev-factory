<script setup lang="ts">
import { computed, onMounted } from 'vue';
import type { ProjectionTask } from '../types.ts';
import { useAppStore } from '../stores/app.ts';
import { boardLabel, projectionStatusLabel, projectionTaskStatusLabel } from '../uiLabels.ts';

const store = useAppStore();

onMounted(async () => {
  if (!store.projects.length) await store.loadProjects(true);
  const board = store.projects.find((project) => project.board_slug)?.board_slug ?? '';
  await store.loadProjection(false, board || undefined);
});

const activeBoardProject = computed(() => store.projects.find((project) => project.board_slug));

const nextStep = computed(() => {
  const project = activeBoardProject.value;
  if (project) return { to: `/projects/${project.id}`, label: '去项目 Chat 拆任务' };
  return { to: '/projects', label: '先创建或选择项目' };
});

const groupOrder = computed(() => [
  { key: 'needs_you' as const, label: store.projection?.group_labels?.needs_you ?? '需要你', tone: 'badge-danger' },
  { key: 'working' as const, label: store.projection?.group_labels?.working ?? '进行中', tone: 'badge-working' },
  { key: 'idle' as const, label: store.projection?.group_labels?.idle ?? '待派发/未领取', tone: 'badge-neutral' },
  { key: 'resolved' as const, label: store.projection?.group_labels?.resolved ?? '已完成', tone: 'badge-ok' },
]);

const hasAnyTasks = computed(() => {
  const groups = store.projection?.groups;
  return Boolean(groups && Object.values(groups).some((items) => items.length > 0));
});

const connectionText = computed(() => {
  if (!store.projection) return '正在读取看板数据…';
  const status = store.projection.status;
  if (status === 'ok') return `看板已连接 · ${store.projection.counts.total}张真实任务`;
  if (status === 'connected_empty') return '看板已连接，当前没有真实任务';
  if (status === 'adapter_unavailable') return store.projection.reason ?? '看板数据暂不可用';
  if (status === 'schema_mismatch') return store.projection.reason ?? '看板数据结构不匹配';
  return store.projection.reason ?? '看板读取异常';
});

const connectionTone = computed(() => {
  if (!store.projection) return 'badge-neutral';
  return store.projection.status === 'ok' ? 'badge-ok' : store.projection.status === 'connected_empty' ? 'badge-neutral' : 'badge-warn';
});

function taskTone(task: ProjectionTask) {
  if (task.status === 'blocked') return 'badge-blocked';
  if (['running', 'review'].includes(task.status)) return 'badge-working';
  if (['done', 'archived'].includes(task.status)) return 'badge-ok';
  return 'badge-idle';
}

function taskMeta(task: ProjectionTask) {
  if (task.block_kind) return '有阻塞记录'
  if (task.assignee) return `执行者已指派${task.branch_name ? ' · 分支已记录' : ''}`
  if (task.branch_name) return '分支已记录'
  return '状态已记录'
}
</script>

<template>
  <section class="page-head">
    <div>
      <h1>团队任务看板</h1>
    </div>
  </section>

  <section v-if="!store.projection" class="empty-state">
    <strong>正在读取看板数据</strong>
    <p class="muted">投影读取中。</p>
  </section>

  <div v-else-if="store.projection.status === 'connected_empty' && !hasAnyTasks" class="board-grid board-skeleton">
    <article v-for="group in groupOrder" :key="`s-${group.key}`" class="card board-section">
      <header class="group-head">
        <h2>{{ group.label }}</h2>
        <span class="pill-badge status-dot" :class="group.tone">0</span>
      </header>
      <p class="board-empty-note">暂无任务</p>
    </article>
  </div>

  <section v-else-if="!hasAnyTasks" class="empty-state">
    <strong>看板暂不可用</strong>
    <p class="muted">{{ store.projection.reason ?? '看板数据暂不可用。' }}</p>
  </section>

  <div v-else class="board-grid">
    <article v-for="group in groupOrder" :key="`g-${group.key}`" class="card board-section">
      <header class="group-head">
        <h2>{{ group.label }}</h2>
        <span class="pill-badge status-dot" :class="group.tone">{{ store.projection?.counts[group.key] ?? 0 }}</span>
      </header>
      <div v-if="(store.projection?.groups[group.key] ?? []).length" class="session-list">
        <article v-for="task in store.projection?.groups[group.key]" :key="task.id" class="card task-card">
          <header class="card-head">
            <strong class="task-title">{{ task.title }}</strong>
            <span class="pill-badge status-dot" :class="taskTone(task)">{{ projectionTaskStatusLabel(task.status) }}</span>
          </header>
          <p class="task-meta">{{ taskMeta(task) }}</p>
          <footer class="card-foot">
            <span>上级任务 {{ task.parent_count }} · 下级任务 {{ task.child_count }}</span>
          </footer>
        </article>
      </div>

    </article>
  </div>

  <div v-if="store.projection?.status === 'connected_empty' && !hasAnyTasks" class="board-next-actions">
    <RouterLink :to="nextStep.to" class="btn btn-primary">{{ nextStep.label }}</RouterLink>
  </div>

  <details v-if="store.projection" class="advanced-panel">
    <summary>看板连接诊断</summary>
    <article class="card">
      <header class="card-head">
        <h3>看板数据状态</h3>
        <span class="pill-badge status-dot" :class="connectionTone">{{ projectionStatusLabel(store.projection.status) }}</span>
      </header>
      <p class="muted">{{ connectionText }}</p>
      <dl class="meta-grid compact">
        <div><dt>看板标识</dt><dd>{{ boardLabel(store.projection.board) }}</dd></div>
        <div><dt>任务总数</dt><dd>{{ store.projection.counts.total }}</dd></div>
        <div><dt>更新时间</dt><dd>{{ new Date(store.projection.generated_at).toLocaleString('zh-CN') }}</dd></div>
      </dl>
    </article>
  </details>
</template>
