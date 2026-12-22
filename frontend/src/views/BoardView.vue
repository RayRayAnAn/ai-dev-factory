<script setup lang="ts">
import { computed, onMounted } from 'vue';
import type { ProjectionTask } from '../types.ts';
import { useAppStore } from '../stores/app.ts';

const store = useAppStore();

onMounted(() => {
  if (!store.projection) store.loadProjection();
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
  if (!store.projection) return '正在读取 Hermes Kanban DB…';
  const status = store.projection.status;
  if (status === 'ok') return `已连接 ${store.projection.board} · ${store.projection.counts.total}张真实任务`;
  if (status === 'connected_empty') return `已连接 ${store.projection.board}，但当前 board 无任务；空态是真实结果。`;
  if (status === 'adapter_unavailable') return store.projection.reason ?? 'Hermes Kanban DB 不可用';
  if (status === 'schema_mismatch') return store.projection.reason ?? 'Hermes schema 不匹配';
  return store.projection.reason ?? '投影读取异常';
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
  const parts = [`#${task.id}`];
  if (task.assignee) parts.push(task.assignee);
  if (task.branch_name) parts.push(task.branch_name);
  if (task.block_kind) parts.push(`block:${task.block_kind}`);
  return parts.join(' · ');
}
</script>

<template>
  <section class="page-head">
    <div>
      <p class="kicker">BOARD PROJECTION · READ ONLY</p>
      <h1>Hermes Kanban 投影</h1>
      <p>Needs you / Working / Idle / Resolved 映射自 Hermes tasks；本页无写接口，不接管 H1/H2/T7 人工闸门。</p>
    </div>
  </section>

  <article class="card">
    <header class="card-head">
      <h3>连接状态</h3>
      <span class="pill-badge status-dot" :class="connectionTone">{{ store.projection?.status ?? '读取中' }}</span>
    </header>
    <p class="muted">{{ connectionText }}</p>
    <dl v-if="store.projection" class="meta-grid compact">
      <div><dt>board</dt><dd>{{ store.projection.board }}</dd></div>
      <div><dt>总计</dt><dd>{{ store.projection.counts.total }}</dd></div>
      <div><dt>status_counts</dt><dd>{{ Object.entries(store.projection.status_counts).map(([k, v]) => `${k}:${v}`).join(' · ') || '无任务' }}</dd></div>
      <div><dt>生成时间</dt><dd>{{ new Date(store.projection.generated_at).toLocaleString('zh-CN') }}</dd></div>
    </dl>
  </article>

  <section v-if="!store.projection" class="empty-state">
    <strong>正在读取 Hermes Kanban DB</strong>
    <p>尚未拿到投影结果；不会提前宣称已连接，也不会伪造任务。</p>
  </section>

  <section v-else-if="!hasAnyTasks" class="empty-state">
    <strong>{{ store.projection.status === 'connected_empty' ? '已连接真实 Hermes DB，但当前没有任务' : '投影不可用，不能伪造任务' }}</strong>
    <p v-if="store.projection.status === 'connected_empty'">Hermes DB 可读且 schema 正常，tasks=0。这里明确保留空态，不编造卡片。</p>
    <p v-else>{{ store.projection.reason ?? '适配器不可用或 schema 不匹配；此处不留任何虚构任务。' }}</p>
    <RouterLink to="/execution" class="btn btn-ghost">查看执行适配器配置</RouterLink>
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
            <span class="pill-badge status-dot" :class="taskTone(task)">{{ task.status }}</span>
          </header>
          <p class="task-meta">{{ taskMeta(task) }}</p>
          <footer class="card-foot">
            <span>parent {{ task.parent_count }} · child {{ task.child_count }}</span>
          </footer>
        </article>
      </div>
      <p v-else class="muted">该分组暂无任务。</p>
    </article>
  </div>

  <footer class="card-foot">
    投影只读 Hermes tasks/task_comments；comment/unblock 仍需 owner 经 /kanban 或 RBAC API，不在本页直接写 DB。
  </footer>
</template>
