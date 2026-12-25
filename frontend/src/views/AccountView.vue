<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ApiError, fetchJson } from '../api.ts';
import type { Account, AccountSessionResponse } from '../types.ts';

const router = useRouter();
const route = useRoute();
const mode = ref<'login' | 'register'>('login');
const account = ref<Account | null>(null);
const loadingSession = ref(false);
const submitting = ref(false);
const errorText = ref('');
const form = reactive({
  username: '',
  password: '',
  nickname: '',
  phone: '',
  email: '',
});

async function loadSession() {
  loadingSession.value = true;
  try {
    const me = await fetchJson<AccountSessionResponse>('/api/accounts/me');
    account.value = me.account;
  } catch (err) {
    if (!(err instanceof ApiError && err.statusCode === 401)) errorText.value = String(err);
    account.value = null;
  } finally {
    loadingSession.value = false;
  }
}

function switchMode(next: 'login' | 'register') {
  mode.value = next;
  errorText.value = '';
}

async function submit() {
  if (!form.username.trim() || !form.password.trim()) {
    errorText.value = '账号与密码必填';
    return;
  }
  if (mode.value === 'register' && !form.nickname.trim()) {
    errorText.value = '昵称必填；手机号/邮箱可选';
    return;
  }
  submitting.value = true;
  errorText.value = '';
  try {
    const path = mode.value === 'register' ? '/api/accounts/register' : '/api/accounts/login';
    const body = mode.value === 'register'
      ? {
          username: form.username.trim(),
          password: form.password,
          nickname: form.nickname.trim(),
          phone: form.phone.trim() || null,
          email: form.email.trim() || null,
        }
      : { username: form.username.trim(), password: form.password };
    const response = await fetchJson<AccountSessionResponse>(path, {
      method: 'POST',
      body: JSON.stringify(body),
    });
    account.value = response.account;
    form.password = '';
    const redirectTarget =
      typeof route.query.redirect === 'string' && route.query.redirect.startsWith('/')
        ? route.query.redirect
        : '/dashboard';
    await router.push(redirectTarget);
  } catch (err) {
    const message = err instanceof ApiError ? err.message : String(err);
    errorText.value = `账号操作失败：${message}`;
  } finally {
    submitting.value = false;
  }
}

async function logout() {
  await fetchJson<{ status: string }>('/api/accounts/logout', { method: 'POST' });
  account.value = null;
  await router.push('/login');
}

onMounted(loadSession);
</script>

<template>
  <div class="page-shell">
    <section class="page-head account-head">
      <div>
        <p class="eyebrow">PRODUCT ACCOUNTS</p>
        <p class="eyebrow">AI DEV FACTORY · ACCESS ENTRY</p>
        <h1>{{ mode === 'register' ? '注册账号' : '登录系统' }}</h1>
        <p class="muted">
          认证入口独立于工作台；登录成功后进入系统，右上角显示当前账户。账号+密码+昵称必填，手机号/邮箱可选；跨账号访问404。
        </p>
      </div>
    </section>

    <section v-if="account" class="panel account-panel">
      <article class="card account-card">
        <p class="badge">已登录</p>
        <h2>{{ account.nickname }}</h2>
        <dl class="meta-grid compact">
          <div><dt>username</dt><dd>{{ account.username }}</dd></div>
          <div><dt>phone</dt><dd>{{ account.phone ?? '未填' }}</dd></div>
          <div><dt>email</dt><dd>{{ account.email ?? '未填' }}</dd></div>
          <div><dt>account id</dt><dd>{{ account.id }}</dd></div>
        </dl>
        <footer class="card-foot">
          <RouterLink to="/projects" class="btn btn-primary">进入项目列表 →</RouterLink>
          <button class="btn btn-ghost" type="button" @click="logout">登出</button>
        </footer>
      </article>
    </section>

    <template v-else>
      <div class="mode-switch">
        <button type="button" :class="{ active: mode === 'register' }" @click="switchMode('register')">注册</button>
        <button type="button" :class="{ active: mode === 'login' }" @click="switchMode('login')">登录</button>
      </div>

      <section class="panel form-panel">
        <form @submit.prevent="submit">
          <div class="form-grid account-form">
            <label class="field"><span>账号/username *</span><input v-model="form.username" placeholder="ray-owner" autocomplete="username" /></label>
            <label class="field"><span>密码 *</span><input v-model="form.password" type="password" autocomplete="current-password" /></label>
            <template v-if="mode === 'register'">
              <label class="field"><span>昵称 *</span><input v-model="form.nickname" placeholder="Ray 主账号" /></label>
              <label class="field"><span>手机号（可选）</span><input v-model="form.phone" placeholder="可留空" /></label>
              <label class="field"><span>邮箱（可选）</span><input v-model="form.email" placeholder="可留空" /></label>
            </template>
          </div>
          <p v-if="errorText" class="form-error">{{ errorText }}</p>
          <button class="btn btn-primary" type="submit" :disabled="submitting">
            {{ submitting ? '提交中…' : mode === 'register' ? '注册并登录' : '登录' }}
          </button>
        </form>
      </section>

      <p class="muted account-note">
        登录后项目 workspace 自动落在 {{ '<projects/{account}/{slug}>' }}，且只允许本账号团队修改；未认证访问一律由入口页接管。
      </p>
    </template>
  </div>
</template>

<style scoped>
.account-head {
  max-width: 760px;
}
.mode-switch {
  display: inline-flex;
  gap: 6px;
  margin-bottom: 14px;
}
.mode-switch button {
  border: 1px solid var(--border, #2b3240);
  background: transparent;
  color: inherit;
  padding: 8px 16px;
  border-radius: 999px;
}
.mode-switch button.active {
  background: var(--accent, #2563eb);
  color: white;
}
.account-form {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}
.account-card {
  max-width: 760px;
}
@media (max-width: 767px) {
  .account-form {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
