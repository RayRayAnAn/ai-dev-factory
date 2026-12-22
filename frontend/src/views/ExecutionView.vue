<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import ChatPane from '../components/ChatPane.vue';
import Icon from '../components/Icon.vue';
import TerminalDrawer from '../components/TerminalDrawer.vue';
import { fetchJson } from '../api.ts';
import type { ExecutionEvent, ExecutionSession } from '../types.ts';
import { useAppStore } from '../stores/app.ts';

const store = useAppStore();
const sessions = ref<ExecutionSession[]>([]);
const selectedId = ref<number | null>(null);
const events = ref<ExecutionEvent[]>([]);
const loadingSessions = ref(false);
const loadingEvents = ref(false);
const subTab = ref<'sessions' | 'chat' | 'terminal'>('sessions');

onMounted(async () => {
  if (!store.executionConfig) await store.loadExecutionConfig();
  loadingSessions.value = true;
  try {
    sessions.value = await fetchJson<ExecutionSession[]>('/api/execution/sessions');
  } catch (err) {
    store.notify(`执行会话读取失败：${(err as Error).message}`, 'error');
  } finally {
    loadingSessions.value = false;
  }
});

const backendTone = computed(() => {
  if (!store.executionConfig) return 'badge-neutral';
  return store.executionConfig.default_backend === 'hermes' ? 'badge-ok' : 'badge-warn';
});

async function selectSession(session: ExecutionSession) {
  if (selectedId.value === session.id) {
    selectedId.value = null;
    events.value = [];
    return;
  }
  selectedId.value = session.id;
  loadingEvents.value = true;
  try {
    events.value = await fetchJson<ExecutionEvent[]>(`/api/execution/sessions/${session.id}/events`);
  } catch (err) {
    store.notify(`事件读取失败：${(err as Error).message}`, 'error');
  } finally {
    loadingEvents.value = false;
  }
}

function sessionTone(status: string) {
  if (['done'].includes(status)) return 'badge-ok';
  if (['running', 'created'].includes(status)) return 'badge-working';
  if (['failed', 'interrupted', 'unavailable'].includes(status)) return 'badge-danger';
  if (status === 'paused') return 'badge-warn';
  return 'badge-neutral';
}

function payloadText(event: ExecutionEvent) {
  try {
    return JSON.stringify(event.payload, null, 2);
  } catch {
    return 'payload unavailable';
  }
}
</script>

<template>
  <section class="page-head">
    <div>
      <p class="kicker">EXECUTION ADAPTER</p>
      <h1>执行适配器 / Chat SSE / 只读 Terminal</h1>
      <p>默认 Hermes 只链接真实 Kanban task_id；OpenHands REST适配为opt-in且默认关闭。没有真实任务/密钥时不会伪造会话；Chat直接代理本机模型，Terminal只读allowlist。</p>
    </div>
  </section>

  <div class="pane-tabs" role="tablist" aria-label="Execution panes">
    <button
      class="pane-tab"
      :class="{ active: subTab === 'sessions' }"
      type="button"
      role="tab"
      :aria-selected="subTab === 'sessions'"
      @click="subTab = 'sessions'"
    >会话台账</button>
    <button
      class="pane-tab"
      :class="{ active: subTab === 'chat' }"
      type="button"
      role="tab"
      :aria-selected="subTab === 'chat'"
      @click="subTab = 'chat'"
    >Chat SSE</button>
    <button
      class="pane-tab"
      :class="{ active: subTab === 'terminal' }"
      type="button"
      role="tab"
      :aria-selected="subTab === 'terminal'"
      @click="subTab = 'terminal'"
    >Terminal</button>
  </div>

  <template v-if="subTab === 'sessions'">
    <article class="card">
      <header class="card-head">
        <h3>Adapter contract</h3>
        <span class="pill-badge status-dot" :class="backendTone">
          default {{ store.executionConfig?.default_backend ?? 'hermes' }}
        </span>
      </header>
      <dl v-if="store.executionConfig" class="meta-grid compact">
        <div><dt>allowed backends</dt><dd>{{ store.executionConfig.allowed_backends.join(' · ') }}</dd></div>
        <div><dt>OpenHands enabled</dt><dd>{{ store.executionConfig.openhands.enabled_for_execution ? '开启' : '关闭（默认）' }}</dd></div>
        <div><dt>Agent Server</dt><dd class="mono">{{ store.executionConfig.openhands.url }} · pin {{ store.executionConfig.openhands.version_pin }}</dd></div>
        <div><dt>session key</dt><dd>{{ store.executionConfig.openhands.session_key_configured ? '已配置（不回显）' : '未配置 → create会409，不伪造会话' }}</dd></div>
      </dl>
      <p v-else class="muted">读取执行配置中…</p>

      <div class="hero-actions">
        <RouterLink to="/board" class="btn btn-ghost">← 先看真实 Kanban 投影</RouterLink>
        <span class="muted">Hermes create需真实 task_id；当前 board 无任务，因此无法合法建会话。</span>
      </div>
    </article>

    <section class="exec-grid">
      <article class="card">
        <header class="card-head">
          <h3>会话台账</h3>
          <small>{{ sessions.length }} 条真实 ExecutionSession</small>
        </header>

        <p v-if="loadingSessions" class="muted">读取会话…</p>
        <div v-else-if="!sessions.length" class="empty-state">
          <strong>没有执行会话</strong>
          <p>默认 Hermes backend 只包装真实 Kanban task_id；当前 board tasks=0，所以不创建伪会话。OpenHands 也因 opt-in关闭/无 session key 保持不可用。</p>
        </div>
        <div v-else class="session-list">
          <button
            v-for="session in sessions"
            :key="`s-${session.id}`"
            class="file-row"
            type="button"
            @click="selectSession(session)"
          >
            <span class="file-type">#{{ session.id }}</span>
            <span class="file-name">{{ session.backend_type }} · task {{ session.task_id ?? '—' }}</span>
            <span class="pill-badge status-dot" :class="sessionTone(session.status)">{{ session.status }}</span>
          </button>

          <article v-if="selectedId !== null" class="card">
            <header class="card-head">
              <h3>Events relay</h3>
              <small>session #{{ selectedId }}</small>
            </header>
            <p v-if="loadingEvents" class="muted">读取事件…</p>
            <div v-else-if="!events.length" class="empty-state">该会话暂无 execution_events 摘要。</div>
            <div v-else class="session-list">
              <article v-for="event in events" :key="`e-${event.id}`" class="event-line">
                <strong>{{ event.seq }} · {{ event.event_type }}</strong>
                <span v-if="event.artifact_ref" class="muted">{{ event.artifact_ref }}</span>
                <pre>{{ payloadText(event) }}</pre>
              </article>
            </div>
          </article>
        </div>

        <footer class="card-foot">
          只展示 DB execution_events 摘要；不复制 OpenHands完整事件库。
        </footer>
      </article>

      <article class="card">
        <header class="card-head">
          <h3>人工边界</h3>
          <span class="pill-badge status-dot badge-neutral">owner gate</span>
        </header>
        <ul class="signal-list">
          <li class="signal"><strong>H1/H2/T7</strong><span>仍是人工 comment+unblock，不由Canvas接管</span></li>
          <li class="signal"><strong>OpenHands Projects/Factories</strong><span>不接管 T1–T7 状态机，只做投影/执行后端</span></li>
          <li class="signal"><strong>Chat SSE</strong><span>真实代理本机 /v1/chat/completions；thinking_budget必带</span></li>
          <li class="signal"><strong>Terminal drawer</strong><span>只读allowlist；无JWT/RBAC时默认关闭，不提供任意shell</span></li>
        </ul>
      </article>
    </section>
  </template>

  <ChatPane v-else-if="subTab === 'chat'" />
  <TerminalDrawer v-else :project-id="store.projects[0]?.id ?? 1" />

  <footer class="card-foot">
    Execution UI为移动优先 relay；OpenHands Agent Server未被fork或改写后端源码。
  </footer>
</template>
