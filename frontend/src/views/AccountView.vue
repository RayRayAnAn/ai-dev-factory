<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import Icon from '../components/Icon.vue';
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
  <div class="auth-page">
    <div class="auth-columns">
      <article class="card auth-intro-card">
        <span class="auth-badge">{{ account ? '当前账号' : '本地账号' }}</span>
        <h1>{{ account ? '已登录工作台' : '登录与注册' }}</h1>
        <p class="muted">{{ account ? '当前账号已登录，可进入项目工作台或登出。' : '登录后进入工作台；只显示本账号可见项目。' }}</p>
        <ul class="auth-points">
          <li>
            <span class="auth-step-icon"><Icon name="home" :size="18" /></span>
            <div><strong>进入总览</strong><p class="auth-step-note">登录后看项目下一步与当前状态。</p></div>
          </li>
          <li>
            <span class="auth-step-icon"><Icon name="projects" :size="18" /></span>
            <div><strong>本账号项目</strong><p class="auth-step-note">只显示你可见的项目、团队与看板。</p></div>
          </li>
          <li>
            <span class="auth-step-icon"><Icon name="chat" :size="18" /></span>
            <div><strong>继续开发</strong><p class="auth-step-note">进 IDE 建团队、绑定看板后，项目 Chat 可用。</p></div>
          </li>
        </ul>
      </article>

      <section v-if="account" class="card auth-form-card auth-account-card">
        <header class="card-head">
          <h2>{{ account.nickname }}</h2>
          <span class="pill-badge status-dot badge-ok">已登录</span>
        </header>
        <dl class="meta-grid compact">
          <div><dt>账号名</dt><dd>{{ account.username }}</dd></div>
          <div><dt>手机号</dt><dd>{{ account.phone ?? '未填' }}</dd></div>
          <div><dt>邮箱</dt><dd>{{ account.email ?? '未填' }}</dd></div>
        </dl>
        <footer class="card-foot">
          <RouterLink to="/projects" class="btn btn-primary">进入我的项目</RouterLink>
          <button class="btn btn-ghost" type="button" @click="logout">登出</button>
        </footer>
      </section>

      <article v-else class="card auth-form-card">
        <header class="auth-form-head">
          <span class="auth-badge">{{ mode === 'register' ? '新账号' : '已有账号' }}</span>
          <h2>{{ mode === 'register' ? '创建并登录' : '使用账号进入' }}</h2>
        </header>

        <div class="mode-switch" role="tablist" aria-label="账号操作">
          <button type="button" :class="{ active: mode === 'login' }" @click="switchMode('login')">登录</button>
          <button type="button" :class="{ active: mode === 'register' }" @click="switchMode('register')">注册</button>
        </div>

        <form @submit.prevent="submit">
          <div class="form-grid account-form">
            <label class="field"><span>账号 *</span><input v-model="form.username" placeholder="输入登录账号名" autocomplete="username" /><small class="field-hint">用于登录的唯一账号名；注册时自行设置。</small></label>
            <label class="field"><span>密码 *</span><input v-model="form.password" type="password" placeholder="输入登录密码" autocomplete="current-password" /><small class="field-hint">注册时自行设置；登录需同一密码。</small></label>
            <template v-if="mode === 'register'">
              <label class="field"><span>昵称 *</span><input v-model="form.nickname" placeholder="例如：Ray 主账号" /><small class="field-hint">团队内显示的称呼。</small></label>
              <label class="field"><span>手机号（可选）</span><input v-model="form.phone" placeholder="例如：13800138000（可留空）" /><small class="field-hint">可选；仅用于账号资料。</small></label>
              <label class="field"><span>邮箱（可选）</span><input v-model="form.email" placeholder="name@example.com（可留空）" /><small class="field-hint">可选；仅用于账号资料。</small></label>
            </template>
          </div>
          <p v-if="errorText" class="form-error">{{ errorText }}</p>
          <div class="auth-submit-row">
            <button class="btn btn-primary auth-submit" type="submit" :disabled="submitting">
              {{ submitting ? '提交中…' : mode === 'register' ? '注册并登录' : '登录' }}
            </button>
          </div>
        </form>
      </article>
    </div>
  </div>
</template>

<style scoped>
.auth-page {
  width: 100%;
}

.auth-columns {
  display: grid;
  min-width: 0;
  gap: clamp(.9rem, 2.4vw, 1.45rem);
  grid-template-columns: minmax(0, 1fr);
}

@media (min-width: 768px) {
  .auth-columns {
    grid-template-columns: minmax(0, 1.08fr) minmax(360px, .92fr);
    align-items: stretch;
  }
}

.auth-intro-card,
.auth-form-card {
  min-width: 0;
  padding: clamp(.92rem, 2.4vw, 1.28rem);
}

.auth-intro-card {
  display: flex;
  flex-direction: column;
  gap: clamp(.72rem, 1.8vw, .95rem);
}

.auth-badge {
  align-self: flex-start;
  display: inline-flex;
  min-height: 26px;
  align-items: center;
  padding: .14rem .55rem;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--accent-wash);
  color: var(--muted);
  font-size: .68rem;
}

.auth-intro-card h1 {
  margin-top: .18rem;
  font-size: clamp(1.42rem, 3vw, 1.78rem);
  line-height: 1.18;
}

.auth-intro-card > .muted {
  max-width: 34rem;
  line-height: 1.55;
}

.auth-points {
  display: grid;
  margin-top: clamp(.25rem, .8vw, .42rem);
  padding: 0;
  gap: clamp(.48rem, 1.2vw, .7rem);
  list-style: none;
}

.auth-points li {
  display: flex;
  min-width: 0;
  align-items: flex-start;
  gap: .68rem;
}

.auth-step-icon {
  display: grid;
  flex: none;
  width: 34px;
  height: 32px;
  place-items: center;
  border: 1px solid var(--line);
  border-radius: .62rem;
  background: var(--surface-2);
  color: var(--accent);
}

.auth-points strong {
  display: block;
  font-size: .78rem;
  line-height: 1.25;
}

.auth-step-note {
  margin-top: .14rem;
  color: var(--muted);
  font-size: clamp(.7rem, 1.5vw, .76rem);
  line-height: 1.45;
}

.auth-form-card {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: clamp(.78rem, 1.9vw, .98rem);
}

.auth-form-head h2 {
  margin-top: .12rem;
  font-size: clamp(1.08rem, 2vw, 1.28rem);
}

.auth-form-head {
  display: flex;
  min-width: 0;
  align-items: center;
  justify-content: space-between;
  gap: .75rem;
}

.mode-switch {
  display: grid;
  width: 100%;
  gap: .48rem;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.mode-switch button {
  display: flex;
  min-height: 44px;
  align-items: center;
  justify-content: center;
  padding: .38rem .82rem;
  border: 1px solid var(--line);
  border-radius: .72rem;
  background: transparent;
  color: var(--muted);
  cursor: pointer;
  font-size: .78rem;
}

.mode-switch button:hover {
  border-color: var(--accent);
  color: var(--ink);
}

.mode-switch button.active {
  border-color: var(--accent-strong);
  background: var(--accent);
  color: #141416;
}

.account-form {
  grid-template-columns: minmax(0, 1fr);
  gap: clamp(.78rem, 2vw, .98rem);
}

.auth-submit-row {
  display: flex;
  margin-top: clamp(.72rem, 1.8vw, .92rem);
}

.auth-submit {
  width: 100%;
  justify-content: center;
}

@media (max-width: 767px) {
  .auth-form-head {
    align-items: flex-start;
    gap: .55rem;
  }
}
</style>
