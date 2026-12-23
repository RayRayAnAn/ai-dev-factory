<script setup lang="ts">
import { onMounted, ref } from 'vue';

interface UploadItem {
  id: number;
  filename: string;
  rel_path: string;
  sha256: string;
  size: number;
  kind: 'doc' | 'image';
  text_status: string;
  extract_reason: string;
  text_preview: string;
}

interface ChatHistoryItem {
  id: number;
  message_text: string;
  session_id?: string | null;
}

interface Bubble {
  role: 'user' | 'assistant';
  content: string;
}

const props = defineProps<{ projectId: number }>();
const uploads = ref<UploadItem[]>([]);
const selectedIds = ref<number[]>([]);
const historyItems = ref<ChatHistoryItem[]>([]);
const input = ref('');
const bubbles = ref<Bubble[]>([]);
const answerSession = ref('');
const busyChat = ref(false);
const uploadError = ref('');
const chatError = ref('');

async function loadUploads() {
  try {
    const response = await fetch(`/api/projects/${props.projectId}/uploads`);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    uploads.value = (await response.json()).items;
  } catch (err) {
    uploadError.value = `附件列表读取失败：${(err as Error).message}`;
  }
}

async function loadHistory() {
  try {
    const response = await fetch(`/api/projects/${props.projectId}/chat`);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    historyItems.value = (await response.json()).items;
  } catch {
    historyItems.value = [];
  }
}

onMounted(async () => { await Promise.all([loadUploads(), loadHistory()]); });

async function uploadFiles(event: Event) {
  const target = event.target as HTMLInputElement;
  if (!target.files?.length) return;
  uploadError.value = '';
  for (const file of Array.from(target.files)) {
    const form = new FormData();
    form.append('file', file);
    try {
      const response = await fetch(`/api/projects/${props.projectId}/uploads`, { method: 'POST', body: form });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail || `HTTP ${response.status}`);
      uploads.value.unshift(body.item);
      if (!selectedIds.value.includes(body.item.id)) selectedIds.value.push(body.item.id);
    } catch (err) {
      uploadError.value = `上传失败：${(err as Error).message}`;
    }
  }
  target.value = '';
}

function toggleUpload(id: number) {
  selectedIds.value = selectedIds.value.includes(id)
    ? selectedIds.value.filter((item) => item !== id)
    : [...selectedIds.value, id];
}

async function send() {
  const message = input.value.trim();
  if (!message || busyChat.value) return;
  chatError.value = '';
  bubbles.value.push({ role: 'user', content: message });
  input.value = '';
  busyChat.value = true;
  try {
    const response = await fetch(`/api/projects/${props.projectId}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message, upload_ids: selectedIds.value }),
    });
    const body = await response.json();
    if (!response.ok) throw new Error(body.detail || `HTTP ${response.status}`);
    answerSession.value = body.session_id ?? '';
    bubbles.value.push({ role: 'assistant', content: body.answer || '(leader回答为空；未伪造)' });
    await loadHistory();
  } catch (err) {
    chatError.value = `Leader CLI桥失败：${(err as Error).message}`;
  } finally {
    busyChat.value = false;
  }
}
</script>

<template>
  <section class="panel chat-pane project-leader-chat">
    <div class="card-head">
      <h2>项目 Leader Chat · Hermes CLI桥</h2>
      <span class="pill-badge" :class="uploads.length ? 'badge-ok' : 'badge-warn'">
        附件 {{ uploads.length }} · 选中 {{ selectedIds.length }}
      </span>
    </div>

    <p class="muted">真实leader profile `-z` one-shot，cwd项目workspace；PDF/Word/TXT抽取、图片vision路径；DB只存用户消息+session，不复制Hermes正文。</p>
    <p v-if="uploadError" class="inline-error">{{ uploadError }}</p>

    <article class="card attachment-card">
      <header class="card-head"><h3>文档/图片附件</h3><small>白名单 pdf/docx/md/txt/png/jpg/webp</small></header>
      <label class="btn btn-primary file-pick">
        选择附件（多选）
        <input type="file" multiple accept=".pdf,.docx,.md,.txt,.png,.jpg,.webp" @change="uploadFiles">
      </label>
      <ul v-if="uploads.length" class="attachment-list">
        <li v-for="item in uploads" :key="`u-${item.id}`" class="attachment-row">
          <input type="checkbox" :checked="selectedIds.includes(item.id)" @change="toggleUpload(item.id)">
          <span class="attachment-main">
            <strong>{{ item.filename }}</strong>
            <small>{{ item.kind }} · {{ item.text_status }}{{ item.extract_reason ? ` (${item.extract_reason})` : '' }} · sha {{ item.sha256.slice(0, 12) }}</small>
          </span>
        </li>
      </ul>
      <p v-else class="muted">尚未上传；Chat可先发文字，附件落盘后才交给leader读取。</p>
    </article>

    <p class="muted">历史用户消息 {{ historyItems.length }} 条（assistant正文不入库）；session={{ answerSession || '尚未建立' }}</p>
    <div class="chat-log">
      <article v-for="(bubble, index) in bubbles" :key="`c-${index}`" class="chat-bubble" :class="bubble.role">
        <span class="who">{{ bubble.role === 'user' ? '我' : '项目 Leader' }}</span>
        <p class="answer-text">{{ bubble.content }}</p>
      </article>
      <p v-if="!bubbles.length" class="chat-placeholder">真实CLI桥：选择附件→发送；leader可读workspace docs/code，不伪造task_id。</p>
    </div>

    <form class="chat-input-row" @submit.prevent="send">
      <textarea v-model="input" rows="3" placeholder="让项目leader读附件/代码并回答或起草；真实Hermes CLI桥执行" :disabled="busyChat"></textarea>
      <button class="btn btn-primary" type="submit" :disabled="busyChat || !input.trim()">
        {{ busyChat ? 'Leader CLI执行中…' : `发送（附件${selectedIds.length}）` }}
      </button>
    </form>
    <p v-if="chatError" class="inline-error">{{ chatError }}</p>
  </section>
</template>

<style scoped>
.file-pick { display: inline-flex; gap: 0.4rem; cursor: pointer; }
.file-pick input { display: none; }
.attachment-card { margin-block: 0.75rem; padding: 0.9rem; }
.attachment-list { list-style: none; margin: 0.65rem 0 0; padding: 0; display: grid; gap: 0.45rem; }
.attachment-row { display: flex; align-items: center; gap: 0.55rem; min-width: 0; }
.attachment-main { display: flex; flex-direction: column; gap: 0.15rem; min-width: 0; overflow-wrap: anywhere; }
.attachment-main small { color: var(--muted-ink); font-size: 0.76rem; }
.answer-text { white-space: pre-wrap; overflow-wrap: anywhere; margin: 0; }
@media (max-width: 479px) {
  .attachment-row { align-items: flex-start; }
}
</style>
