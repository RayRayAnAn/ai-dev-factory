<script setup lang="ts">
import { computed, onMounted } from 'vue';
import Icon from '../components/Icon.vue';
import { useAppStore } from '../stores/app.ts';

const store = useAppStore();

onMounted(() => {
  if (!store.health) void store.loadHealth();
});

const hubs = computed(() => [
  { label: '文档中心', path: '/docs', icon: 'docs' },
  { label: 'Features', path: '/features', icon: 'features' },
  { label: '智能体与模板', path: '/agents', icon: 'features' },
  { label: '角色模板', path: '/role-templates', icon: 'features' },
  { label: '执行与 Chat', path: '/execution', icon: 'execution' },
  { label: '账号与登出', path: '/login', icon: 'projects' },
]);
</script>

<template>
  <section class="page-head">
    <div>
      <p class="kicker">CONTROL HUB</p>
      <h1>设置与全部入口</h1>
    </div>
  </section>

  <section class="stats-grid" aria-label="控制面入口">
    <RouterLink v-for="hub in hubs" :key="hub.path" :to="hub.path" class="card stat-card hub-entry">
      <Icon :name="hub.icon" />
      <strong>{{ hub.label }}</strong>
    </RouterLink>
  </section>

  <article class="card">
    <header class="card-head">
      <h3>运行状态</h3>
      <span class="pill-badge status-dot" :class="store.health?.status === 'ok' ? 'healthy' : 'degraded'">
        {{ store.health?.status ?? '读取中' }}
      </span>
    </header>
    <dl class="meta-grid compact">
      <div><dt>项目数</dt><dd>{{ store.counts.projects }}</dd></div>
      <div><dt>看板 board</dt><dd>{{ store.projection?.board ?? '未连接' }}</dd></div>
      <div><dt>看板任务</dt><dd>{{ store.projection?.counts.total ?? 0 }}</dd></div>
      <div><dt>需要你</dt><dd>{{ store.projection?.counts.needs_you ?? 0 }}</dd></div>
    </dl>
    <footer class="card-foot">
      <a href="/docs-site/guide/index.html" target="_blank" rel="noreferrer" class="btn btn-ghost">使用指南</a>
      <RouterLink to="/dashboard" class="btn btn-ghost">回到当前项目</RouterLink>
    </footer>
  </article>
</template>
