<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue';

const props = defineProps<{ projectId: number }>();

interface TerminalConfig {
  status: string;
  enabled: boolean;
  allowlist: string[];
  auth_mode: string;
  reason_if_disabled?: string | null;
}

interface TerminalResult {
  type: 'result' | 'error';
  command?: string;
  status?: string;
  output?: string;
  detail?: string;
}

const config = ref<TerminalConfig | null>(null);
const configError = ref('');
const socketOpen = ref(false);
const transcript = ref('只读终端：pwd / ls / git_status / git_log / git_diff；无任意 shell。\n');
let socket: WebSocket | null = null;

onMounted(async () => {
  try {
    const response = await fetch('/api/workspace/terminal/config');
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    config.value = await response.json();
  } catch (err) {
    configError.value = `终端闸门读取失败：${(err as Error).message}`;
  }
});

function connect() {
  if (!config.value?.enabled || socket) return;
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  const url = `${protocol}//${window.location.host}/api/workspace/terminal?project_id=${props.projectId}`;
  socket = new WebSocket(url);
  socket.onopen = () => {
    socketOpen.value = true;
    transcript.value += '连接成功；闸门: 只读 allowlist\n';
  };
  socket.onmessage = (event) => {
    let msg: TerminalResult;
    try {
      msg = JSON.parse(event.data);
    } catch {
      transcript.value += `无法解析消息\n`;
      return;
    }
    if (msg.type === 'error') {
      transcript.value += `错误：${msg.detail || 'unknown'}\n`;
    } else {
      transcript.value += `$ ${msg.command} [${msg.status}]\n${msg.output || msg.detail || ''}\n\n`;
    }
  };
  socket.onclose = () => {
    socketOpen.value = false;
    transcript.value += '连接关闭\n';
  };
  socket.onerror = () => {
    transcript.value += 'WebSocket 连接错误\n';
  };
}

function run(command: string) {
  if (!socket || socket.readyState !== WebSocket.OPEN) return;
  socket.send(JSON.stringify({ command }));
}

onBeforeUnmount(() => {
  socket?.close();
});
</script>

<template>
  <section class="panel terminal-pane">
    <div class="card-head">
      <h2>Terminal drawer · 只读审计</h2>
      <span class="pill-badge" :class="config?.enabled ? 'badge-ok' : 'badge-warn'">
        {{ config?.enabled ? 'READ-ONLY ON' : '默认关闭' }}
      </span>
    </div>

    <p v-if="configError" class="inline-error">{{ configError }}</p>
    <template v-else-if="config">
      <div class="meta-grid compact">
        <div><dt>auth</dt><dd>{{ config.auth_mode }}（无 JWT/RBAC）</dd></div>
        <div><dt>allowlist</dt><dd>{{ config.allowlist.join(' · ') }}</dd></div>
      </div>
      <p v-if="!config.enabled" class="inline-error">{{ config.reason_if_disabled }}</p>
      <div v-else class="terminal-controls">
        <button v-if="!socketOpen" class="btn btn-primary" type="button" @click="connect">连接 workspace</button>
        <template v-else>
          <button class="btn btn-compact" type="button" @click="run('pwd')">pwd</button>
          <button class="btn btn-compact" type="button" @click="run('ls')">ls</button>
          <button class="btn btn-compact" type="button" @click="run('git_status')">git status</button>
          <button class="btn btn-compact" type="button" @click="run('git_log')">git log</button>
          <button class="btn btn-compact" type="button" @click="run('git_diff')">git diff</button>
        </template>
      </div>
    </template>

    <pre class="terminal-log">{{ transcript }}</pre>
  </section>
</template>
