<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import Icon from './components/Icon.vue';
import { fetchJson } from './api.ts';
import type { Account, AccountSessionResponse } from './types.ts';
import { useAppStore } from './stores/app.ts';

const store = useAppStore();
const route = useRoute();
const router = useRouter();

const account = ref<Account | null>(null);
const isLoginRoute = computed(() => route.path === '/login');

const navItems = [
  { label: '总览', path: '/dashboard', icon: 'home' },
  { label: '项目IDE', path: '/projects', icon: 'projects' },
  { label: '看板', path: '/board', icon: 'board' },
  { label: '执行通道', path: '/execution', icon: 'execution' },
  { label: '全部入口', path: '/settings', icon: 'settings' },
];

const statusLabel = computed(() => {
  if (store.refreshingAll || store.loadingHealth) return '同步中';
  if (!store.health) return 'API未连接';
  return store.health.status === 'ok' ? '运行正常' : '服务降级';
});

const statusTone = computed(() => {
  if (store.refreshingAll || store.loadingHealth) return 'syncing';
  if (!store.health) return 'offline';
  return store.health.status === 'ok' ? 'healthy' : 'degraded';
});

async function loadAccount() {
  try {
    const session = await fetchJson<AccountSessionResponse>('/api/accounts/me');
    account.value = session.account;
  } catch {
    account.value = null;
  }
}

async function logoutUser() {
  try {
    await fetchJson<{ status: string }>('/api/accounts/logout', { method: 'POST' });
  } finally {
    account.value = null;
    await router.push('/login');
  }
}

onMounted(async () => {
  await loadAccount();
  if (!isLoginRoute.value) store.refreshAll();
});

watch(() => route.path, async (path) => {
  if (path !== '/login') await loadAccount();
});
</script>

<template>
  <div v-if="isLoginRoute" class="auth-frame">
    <header class="auth-topbar">
      <RouterLink to="/login" class="brand" aria-label="登录入口">
        <span class="brand-mark">AD</span>
        <span class="brand-text">
          <strong>AI Dev Factory</strong>
          <small class="brand-sub">ACCESS CONTROL PLANE</small>
        </span>
      </RouterLink>
      <span class="auth-kicker">SIGN IN · REGISTER</span>
    </header>
    <main class="auth-main">
      <RouterView />
    </main>
  </div>

  <div v-else class="app-frame">
    <header class="topbar">
      <RouterLink to="/dashboard" class="brand" aria-label="返回总览">
        <span class="brand-mark">AD</span>
        <span class="brand-text">
          <strong>AI Dev Factory</strong>
          <small class="brand-sub">LOCAL CONTROL PLANE</small>
        </span>
      </RouterLink>

      <div class="topbar-actions">
        <span class="status-pill" :class="`pill-${statusTone}`">
          <span class="pill-dot" aria-hidden="true"></span>
          {{ statusLabel }}
        </span>
        <div v-if="account" class="user-chip">
          <span class="user-dot" aria-hidden="true">●</span>
          <strong class="user-nickname">{{ account.nickname }}</strong>
          <small class="user-handle">@{{ account.username }}</small>
          <button class="chip-logout" type="button" aria-label="登出当前账号" @click="logoutUser">登出</button>
        </div>
        <button
          class="icon-btn refresh-btn"
          type="button"
          aria-label="刷新全部状态"
          :disabled="store.refreshingAll"
          @click="store.refreshAll()"
        >
          <Icon name="refresh" :size="19" class="refresh-icon" :class="{ spinning: store.refreshingAll }" />
        </button>
      </div>
    </header>

    <div class="shell">
      <aside class="side-nav" aria-label="主导航">
        <div class="nav-kicker">工作台</div>
        <RouterLink
          v-for="item in navItems"
          :key="item.path"
          :to="item.path"
          class="side-link"
        >
          <Icon :name="item.icon" />
          <span>{{ item.label }}</span>
        </RouterLink>
        <div class="side-footer">
          <a href="/docs-site/" target="_blank" rel="noreferrer">Docs site</a>
          <span class="sep">·</span>
          <a href="/docs-site/guide/index.html" target="_blank" rel="noreferrer">使用指南</a>
          <span class="sep">·</span>
          <a href="/docs" target="_blank" rel="noreferrer">OpenAPI</a>
          <span class="sep">·</span>
          <a href="/api/health" target="_blank" rel="noreferrer">API health</a>
        </div>
      </aside>

      <main id="main-content" class="content">
        <div v-if="store.errorMessage" class="alert-card" role="alert">
          <div>
            <strong>部分刷新失败</strong>
            <p>{{ store.errorMessage }}</p>
          </div>
          <button class="icon-btn alert-close" type="button" aria-label="关闭错误提示" @click="store.dismissError()">
            ×
          </button>
        </div>
        <RouterView />
      </main>
    </div>

    <nav class="tabbar" aria-label="移动端主导航">
      <RouterLink
        v-for="item in navItems"
        :key="`m-${item.path}`"
        :to="item.path"
        class="tab-item"
      >
        <Icon :name="item.icon" />
        <span>{{ item.label }}</span>
      </RouterLink>
    </nav>

    <div class="toast-stack" aria-live="polite">
      <TransitionGroup name="toast-slide">
        <div
          v-for="toast in store.toasts"
          :key="toast.id"
          class="toast"
          :class="`toast-${toast.tone}`"
        >
          <span>{{ toast.message }}</span>
          <button class="toast-close" aria-label="关闭提示" @click="store.dismissToast(toast.id)">
            ×
          </button>
        </div>
      </TransitionGroup>
    </div>
  </div>
</template>