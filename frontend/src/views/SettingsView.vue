<script setup lang="ts">
import { computed, onMounted } from 'vue';
import Icon from '../components/Icon.vue';
import { useAppStore } from '../stores/app.ts';
import { boardLabel } from '../uiLabels.ts';

const store = useAppStore();

onMounted(() => {
  if (!store.health) void store.loadHealth();
});

const hubGroups = computed(() => [
  {
    label: '开发入口',
    links: [
      { label: '文档与指南', path: '/docs', icon: 'docs' },
      { label: '功能需求', path: '/features', icon: 'features' },
      { label: '智能体与模板', path: '/agents', icon: 'chat' },
      { label: '角色模板', path: '/role-templates', icon: 'settings' },
    ],
  },
  {
    label: '运行入口',
    links: [
      { label: '执行会话与终端', path: '/execution', icon: 'execution' },
    ],
  },
  {
    label: '账号',
    links: [
      { label: '账号与登出', path: '/login', icon: 'account' },
    ],
  },
]);
</script>

<template>
  <section class="page-head">
    <div>
      <h1>全部入口</h1>
    </div>
  </section>

  <section class="hub-groups" aria-label="工作台入口">
    <article v-for="group in hubGroups" :key="group.label" class="card hub-group">
      <header class="card-head"><h3>{{ group.label }}</h3></header>
      <div class="hub-links">
        <RouterLink
          v-for="link in group.links"
          :key="link.path"
          :to="link.path"
          class="btn btn-ghost hub-link"
        >
          <Icon :name="link.icon" />
          <span>{{ link.label }}</span>
        </RouterLink>
      </div>
    </article>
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
      <div><dt>当前看板</dt><dd>{{ store.projection?.board ? boardLabel(store.projection.board) : '未连接' }}</dd></div>
      <div><dt>任务总数</dt><dd>{{ store.projection?.counts.total ?? 0 }}</dd></div>
      <div><dt>待你处理</dt><dd>{{ store.projection?.counts.needs_you ?? 0 }}</dd></div>
    </dl>
    <footer class="card-foot">
      <a href="/docs-site/guide/index.html" target="_blank" rel="noreferrer" class="btn btn-ghost">使用指南</a>
      <RouterLink to="/dashboard" class="btn btn-ghost">返回总览</RouterLink>
    </footer>
  </article>
</template>
