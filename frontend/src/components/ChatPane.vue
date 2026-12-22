<script setup lang="ts">
import { onMounted, ref } from 'vue';

interface ChatConfig {
  status: string;
  model: string;
  base_url: string;
  key_configured: boolean;
  thinking_budget_default: number;
}

interface Bubble {
  role: 'user' | 'assistant';
  content: string;
  reasoning: string;
}

const config = ref<ChatConfig | null>(null);
const configError = ref('');
const bubbles = ref<Bubble[]>([]);
const input = ref('');
const busy = ref(false);
const streamError = ref('');

onMounted(async () => {
  try {
    const response = await fetch('/api/chat/config');
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    config.value = await response.json();
  } catch (err) {
    configError.value = `模型配置读取失败：${(err as Error).message}`;
  }
});

async function send() {
  const text = input.value.trim();
  if (!text || busy.value) return;
  streamError.value = '';
  const history: { role: string; content: string }[] = bubbles.value
    .filter((b) => b.content)
    .map((b) => ({ role: b.role, content: b.content }));
  bubbles.value.push({ role: 'user', content: text, reasoning: '' });
  const reply = { role: 'assistant' as const, content: '', reasoning: '' };
  bubbles.value.push(reply);
  input.value = '';
  busy.value = true;

  try {
    const response = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        messages: [...history, { role: 'user', content: text }],
        thinking_budget: Math.min(1024, config.value?.thinking_budget_default || 512),
        max_tokens: 2048,
      }),
    });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body.detail || `HTTP ${response.status}`);
    }
    if (!response.body) throw new Error('响应没有 SSE body');
    const reader = response.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let buffer = '';
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const frames = buffer.split('\n\n');
      buffer = frames.pop() ?? '';
      for (const frame of frames) {
        const dataLine = frame.split('\n').find((line) => line.startsWith('data:'));
        if (!dataLine) continue;
        const raw = dataLine.slice(5).trim();
        let event: { type: string; content?: string; reasoning?: string; detail?: string };
        try {
          event = JSON.parse(raw);
        } catch {
          continue;
        }
        if (event.type === 'delta') {
          reply.content += event.content || '';
          reply.reasoning += event.reasoning || '';
        } else if (event.type === 'error') {
          streamError.value = event.detail || '模型流失败';
        } else if (event.type === 'done') {
          break;
        }
      }
    }
  } catch (err) {
    streamError.value = `对话失败：${(err as Error).message}`;
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <section class="panel chat-pane">
    <div class="card-head">
      <h2>Chat SSE · 本机模型</h2>
      <span class="pill-badge" :class="config?.key_configured ? 'badge-ok' : 'badge-warn'">
        {{ config?.key_configured ? '已注入运行密钥' : '未注入密钥（不会伪造回答）' }}
      </span>
    </div>

    <p v-if="configError" class="inline-error">{{ configError }}</p>
    <div v-else-if="config" class="meta-grid compact">
      <div><dt>model</dt><dd>{{ config.model }}</dd></div>
      <div><dt>base_url</dt><dd class="mono">{{ config.base_url }}</dd></div>
      <div><dt>thinking budget</dt><dd>{{ config.thinking_budget_default }}</dd></div>
    </div>

    <p v-if="streamError" class="inline-error">{{ streamError }}</p>
    <div ref="logRef" class="chat-log">
      <article v-for="(bubble, index) in bubbles" :key="index" class="chat-bubble" :class="bubble.role">
        <span class="who">{{ bubble.role === 'user' ? '我' : config?.model || '模型' }}</span>
        <p v-if="bubble.content">{{ bubble.content }}</p>
        <details v-if="bubble.reasoning" class="reasoning">
          <summary>思考过程（{{ bubble.reasoning.length }}字）</summary>
          <pre>{{ bubble.reasoning }}</pre>
        </details>
      </article>
      <p v-if="!bubbles.length" class="chat-placeholder">真实 SSE 代理；V4.1 必须带 thinking_budget，否则 content 可能为空。</p>
    </div>

    <form class="chat-input-row" @submit.prevent="send">
      <textarea
        v-model="input"
        rows="2"
        placeholder="输入问题；消息走本机 /v1/chat/completions SSE"
        :disabled="busy || config?.key_configured === false"
      />
      <button class="btn btn-primary" type="submit" :disabled="busy || !input.trim()">
        {{ busy ? '流式生成中…' : '发送' }}
      </button>
    </form>
  </section>
</template>
