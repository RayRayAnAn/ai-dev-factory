<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import ChatPane from '../components/ChatPane.vue';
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
  if (!store.projects.length) await store.loadProjects(true);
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

const channelLabel = computed(() => {
  const config = store.executionConfig;
  if (!config) return '读取中';
  const backend = config.default_backend === 'hermes' ? 'Hermes' : config.default_backend;
  if (config.openhands.enabled_for_execution && !config.openhands.session_key_configured) return `${backend} 通道待配置`;
  if (!config.openhands.enabled_for_execution) return `${backend} 通道可用 · OpenHands 未启用`;
  return `${backend} 通道已就绪`;
});

const channelNote = computed(() => {
  const config = store.executionConfig;
  if (!config) return '正在读取执行通道配置。';
  if (config.openhands.enabled_for_execution && !config.openhands.session_key_configured) return 'OpenHands 通道配置未完成，暂不能创建 OpenHands 会话；真实任务产生后才能记录执行。';
  if (!config.openhands.enabled_for_execution) return '默认走 Hermes 通道，OpenHands 执行关闭；创建会话前需要真实任务。';
  return '通道已配置；创建会话前仍需真实任务，不会凭空生成。';
});

const executionNext = computed(() => {
  const project = store.projects.find((p) => p.board_slug);
  if (project) return { to: '/board', label: '去团队看板查看任务' };
  return { to: '/projects', label: '先创建或选择项目' };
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

function sessionStatusLabel(status: string) {
  const labels: Record<string, string> = {
    done: '已完成',
    running: '运行中',
    created: '已创建',
    failed: '失败',
    interrupted: '已中断',
    unavailable: '不可用',
    paused: '已暂停',
  };
  return labels[status] ?? '状态已记录';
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
      <h1>聊天与执行通道</h1>
    </div>
  </section>

  <div class="pane-tabs" role="tablist" aria-label="通道视图">
    <button
      class="pane-tab"
      :class="{ active: subTab === 'sessions' }"
      type="button"
      role="tab"
      :aria-selected="subTab === 'sessions'"
      @click="subTab = 'sessions'"
    >会话记录</button>
    <button
      class="pane-tab"
      :class="{ active: subTab === 'chat' }"
      type="button"
      role="tab"
      :aria-selected="subTab === 'chat'"
      @click="subTab = 'chat'"
    >项目聊天</button>
    <button
      class="pane-tab"
      :class="{ active: subTab === 'terminal' }"
      type="button"
      role="tab"
      :aria-selected="subTab === 'terminal'"
      @click="subTab = 'terminal'"
    >只读终端</button>
  </div>

  <template v-if="subTab === 'sessions'">
    <article class="card channel-status">
      <header class="card-head">
        <h3>通道状态</h3>
        <span class="pill-badge status-dot" :class="backendTone">{{ channelLabel }}</span>
      </header>
      <dl v-if="store.executionConfig" class="meta-grid compact">
        <div><dt>默认执行后端</dt><dd>{{ store.executionConfig.default_backend === 'hermes' ? 'Hermes' : store.executionConfig.default_backend }}</dd></div>
        <div><dt>OpenHands 执行</dt><dd>{{ store.executionConfig.openhands.enabled_for_execution ? '已开启' : '未启用（默认关闭）' }}</dd></div>
      </dl>
      <p v-else class="muted">读取执行通道配置中…</p>
      <p class="muted">{{ channelNote }}</p>
      <footer class="hero-actions">
        <RouterLink :to="executionNext.to" class="btn btn-primary">{{ executionNext.label }}</RouterLink>
      </footer>
    </article>

    <details class="advanced-panel">
      <summary>高级诊断（开发者）</summary>
      <article class="card">
        <header class="card-head">
          <h3>执行通道契约</h3>
          <span class="pill-badge status-dot" :class="backendTone">默认 {{ store.executionConfig?.default_backend ?? 'Hermes' }}</span>
        </header>
        <dl v-if="store.executionConfig" class="meta-grid compact">
          <div><dt>可用执行后端</dt><dd>{{ store.executionConfig.allowed_backends.join(' · ') }}</dd></div>
          <div><dt>OpenHands 执行</dt><dd>{{ store.executionConfig.openhands.enabled_for_execution ? '开启' : '关闭（默认）' }}</dd></div>
          <div><dt>OpenHands Agent Server</dt><dd class="mono">{{ store.executionConfig.openhands.url }} · pin {{ store.executionConfig.openhands.version_pin }}</dd></div>
          <div><dt>会话密钥配置</dt><dd>{{ store.executionConfig.openhands.session_key_configured ? '已配置（不回显）' : '未配置；无法创建 OpenHands 会话，不会伪造会话' }}</dd></div>
        </dl>
        <p v-else class="muted">读取执行配置中…</p>
      </article>

      <article class="card">
        <header class="card-head">
          <h3>人工审批边界</h3>
          <span class="pill-badge status-dot badge-neutral">需人工确认</span>
        </header>
        <ul class="signal-list">
          <li class="signal"><strong>人工审批门（H1/H2/T7）</strong><span>由人工评论与解除阻塞，不由外部项目接管</span></li>
          <li class="signal"><strong>OpenHands 项目与工厂</strong><span>不接管 T1–T7 状态机，只做投影和执行后端</span></li>
          <li class="signal"><strong>项目聊天通道</strong><span>本机代理 /v1/chat/completions；请求必须带思考预算</span></li>
          <li class="signal"><strong>只读终端</strong><span>仅允许白名单命令；无身份/权限上下文时默认关闭，不提供任意 shell</span></li>
        </ul>
      </article>
    </details>

    <article class="card session-ledger">
      <header class="card-head">
        <h3>会话记录</h3>
        <small>{{ sessions.length }} 条真实执行会话</small>
      </header>

      <p v-if="loadingSessions" class="muted">读取会话…</p>
      <div v-else-if="!sessions.length" class="session-empty">
        <div class="session-columns"><span>会话编号</span><span>执行后端</span><span>关联任务</span><span>状态</span></div>
        <strong class="session-empty-title">还没有执行会话</strong>
        <p class="muted">真实任务产生后，会在这里记录执行摘要。</p>
      </div>
      <div v-else class="session-list">
        <button
          v-for="session in sessions"
          :key="`s-${session.id}`"
          class="file-row"
          type="button"
          @click="selectSession(session)"
        >
          <span class="file-type">会话 #{{ session.id }}</span>
          <span class="file-name">{{ session.backend_type === 'hermes' ? 'Hermes 执行' : 'OpenHands 执行' }} · {{ session.task_id ? `任务 ${session.task_id}` : '未绑定任务' }}</span>
          <span class="pill-badge status-dot" :class="sessionTone(session.status)">{{ sessionStatusLabel(session.status) }}</span>
        </button>

        <article v-if="selectedId !== null" class="card">
          <header class="card-head">
            <h3>事件详情</h3>
            <small>会话 #{{ selectedId }}</small>
          </header>
          <p v-if="loadingEvents" class="muted">读取事件…</p>
          <div v-else-if="!events.length" class="empty-state">该会话暂无执行摘要。</div>
          <div v-else class="session-list">
            <article v-for="event in events" :key="`e-${event.id}`" class="event-line">
              <strong>{{ event.seq }} · {{ event.event_type }}</strong>
              <span v-if="event.artifact_ref" class="muted">{{ event.artifact_ref }}</span>
              <pre>{{ payloadText(event) }}</pre>
            </article>
          </div>
        </article>
      </div>
    </article>
  </template>

  <ChatPane v-else-if="subTab === 'chat'" />
  <TerminalDrawer v-else :project-id="store.projects[0]?.id ?? 1" />
</template>
