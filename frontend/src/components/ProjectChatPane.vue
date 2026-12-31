<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { boardLabel, profileLabel, workspaceStatus } from '../uiLabels.ts';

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
  download_url: string;
}

interface ChatHistoryItem {
  id: number;
  message_text: string;
  session_id?: string | null;
}

interface ProjectInfo {
  id: number;
  name?: string;
  slug: string;
  workspace_root: string;
  board_slug?: string | null;
  repo_owner?: string | null;
  repo_name?: string | null;
}

interface TeamMember {
  code: string;
  name?: string;
  role_code?: string | null;
  hermes_profile?: string | null;
  leader_flag?: boolean;
  status?: string;
}

interface TeamResponse { members: TeamMember[] }

interface UploadListResponse { items: UploadItem[] }
interface UploadPostResponse { item?: UploadItem; detail?: string }
interface ChatHistoryReply {
  message_text: string;
  agent_profile_code?: string;
}
interface ChatHistoryItem {
  id: number;
  message_text: string;
  session_id?: string | null;
  reply?: ChatHistoryReply;
}
interface ChatResponse {
  answer?: string;
  session_id?: string | null;
  leader_profile?: string | null;
  agent_code?: string | null;
  workspace_root?: string;
  assistant_text_persisted?: boolean;
  detail?: string;
}
interface Bubble { role: 'user' | 'assistant'; content: string; agent_name?: string }

const props = defineProps<{ projectId: number }>();
const uploads = ref<UploadItem[]>([]);
const attachedIds = ref<number[]>([]);
const historyItems = ref<ChatHistoryItem[]>([]);
const projectInfo = ref<ProjectInfo | null>(null);
const teamMembers = ref<TeamMember[]>([]);
const selectedAgentCode = ref('');
const activeMember = computed(() => teamMembers.value.find((member) => member.code === selectedAgentCode.value) ?? null);
const activeProfile = computed(() => activeMember.value?.hermes_profile ?? '');
const input = ref('');
const bubbles = ref<Bubble[]>([]);
const answerSession = ref('');
const busyChat = ref(false);
const uploading = ref(false);
const dragOver = ref(false);
const libraryOpen = ref(false);
const workspaceInfoOpen = ref(false);
const leaderInfoOpen = ref(false);
const uploadError = ref('');
const chatError = ref('');
const fileInput = ref<HTMLInputElement | null>(null);

const attachedUploads = computed(() =>
  uploads.value.filter((item) => attachedIds.value.includes(item.id)),
);

async function loadUploads() {
  try {
    const response = await fetch(`/api/projects/${props.projectId}/uploads`);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const body = await response.json() as UploadListResponse;
    uploads.value = body.items ?? [];
  } catch (err) {
    uploadError.value = `附件库读取失败：${(err as Error).message}`;
  }
}

async function loadHistory() {
  try {
    const response = await fetch(`/api/projects/${props.projectId}/chat`);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const body = await response.json() as { items?: ChatHistoryItem[] };
    historyItems.value = body.items ?? [];
    const chronological = [...historyItems.value].reverse();
    bubbles.value = [];
    for (const item of chronological) {
      if (item.message_text?.trim()) bubbles.value.push({ role: 'user', content: item.message_text });
      const replyText = item.reply?.message_text?.trim();
      if (!replyText) continue;
      const replyMember = teamMembers.value.find((member) => member.code === item.reply?.agent_profile_code);
      bubbles.value.push({
        role: 'assistant',
        content: replyText,
        agent_name: replyMember?.name || '项目成员',
      });
    }
  } catch {
    historyItems.value = [];
  }
}

async function loadContext() {
  try {
    const [projectResponse, teamResponse] = await Promise.all([
      fetch(`/api/projects/${props.projectId}`),
      fetch(`/api/projects/${props.projectId}/team`),
    ]);
    if (projectResponse.ok) projectInfo.value = await projectResponse.json() as ProjectInfo;
    if (teamResponse.ok) {
      const team = await teamResponse.json() as TeamResponse;
      teamMembers.value = team.members ?? [];
      const currentExists = teamMembers.value.some((member) => member.code === selectedAgentCode.value);
      if (!currentExists) {
        const leader = teamMembers.value.find((member) => member.leader_flag === true);
        selectedAgentCode.value = leader?.code ?? teamMembers.value[0]?.code ?? '';
      }
    }
  } catch {
    projectInfo.value = null;
    teamMembers.value = [];
  }
}

onMounted(async () => {
  await Promise.all([loadUploads(), loadContext()]);
  await loadHistory();
});

function extensionOf(filename: string): string {
  const dot = filename.lastIndexOf('.');
  return dot >= 0 ? filename.slice(dot + 1).toUpperCase() : 'FILE';
}

function toggleLibrary() {
  libraryOpen.value = !libraryOpen.value;
  workspaceInfoOpen.value = false;
  leaderInfoOpen.value = false;
}

function toggleWorkspaceInfo() {
  workspaceInfoOpen.value = !workspaceInfoOpen.value;
  libraryOpen.value = false;
  leaderInfoOpen.value = false;
}

function toggleLeaderInfo() {
  leaderInfoOpen.value = !leaderInfoOpen.value;
  libraryOpen.value = false;
  workspaceInfoOpen.value = false;
}

async function addFiles(files: FileList | File[]) {
  const list = Array.from(files);
  if (!list.length) return;
  uploading.value = true;
  uploadError.value = '';
  for (const file of list) {
    const form = new FormData();
    form.append('file', file);
    try {
      const response = await fetch(`/api/projects/${props.projectId}/uploads`, { method: 'POST', body: form });
      const body = await response.json() as UploadPostResponse;
      if (!response.ok || !body.item) throw new Error(body.detail || `HTTP ${response.status}`);
      uploads.value.unshift(body.item);
      if (!attachedIds.value.includes(body.item.id)) attachedIds.value.push(body.item.id);
    } catch (err) {
      uploadError.value = `上传失败：${(err as Error).message}`;
    }
  }
  uploading.value = false;
}

async function handleFileInput(event: Event) {
  const target = event.target as HTMLInputElement;
  if (target.files?.length) await addFiles(target.files);
  target.value = '';
}

async function onDrop(event: DragEvent) {
  event.preventDefault();
  dragOver.value = false;
  if (event.dataTransfer?.files.length) await addFiles(event.dataTransfer.files);
}

function toggleAttach(id: number) {
  attachedIds.value = attachedIds.value.includes(id)
    ? attachedIds.value.filter((item) => item !== id)
    : [...attachedIds.value, id];
}

function removeAttachment(id: number) {
  attachedIds.value = attachedIds.value.filter((item) => item !== id);
}

async function send() {
  const message = input.value.trim();
  if (!message || busyChat.value) return;
  if (!activeProfile.value) {
    chatError.value = '当前选中的项目成员尚未 Provision；先创建真实 Hermes profile，不伪造回答。';
    return;
  }
  chatError.value = '';
  bubbles.value.push({ role: 'user', content: message });
  input.value = '';
  busyChat.value = true;
  try {
    const response = await fetch(`/api/projects/${props.projectId}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        message,
        upload_ids: attachedIds.value,
        agent_code: selectedAgentCode.value || null,
      }),
    });
    const body = await response.json() as ChatResponse;
    if (!response.ok) throw new Error(body.detail || `HTTP ${response.status}`);
    answerSession.value = body.session_id ?? '';
    bubbles.value.push({ role: 'assistant', content: body.answer || '(选中成员回答为空；未伪造)' });
  } catch (err) {
    chatError.value = `项目成员 CLI桥失败：${(err as Error).message}`;
  } finally {
    busyChat.value = false;
  }
}
</script>

<template>
  <section class="oh-chat-thread">
    <header class="oh-chat-head">
      <div>
        <h2>项目团队 Chat</h2>
        <p class="muted">{{ activeMember?.name || '当前对话成员' }} · 选中成员的 Hermes CLI桥；PDF/Word/TXT抽取、图片vision路径；成功回答入历史。</p>
      </div>
    </header>

    <article v-if="!activeProfile" class="oh-info-card">
      <strong>选中的项目成员未 Provision</strong>
      <p class="muted">先创建真实 Hermes profile；Chat不会伪造选中成员回答。</p>
    </article>

    <p class="oh-chat-meta">历史对话 {{ historyItems.length }} 条（用户+助手均入库） · session={{ answerSession || '尚未建立' }}</p>
    <div class="oh-chat-scroll">
      <article v-for="(bubble, index) in bubbles" :key="`c-${index}`" class="oh-message" :class="bubble.role">
        <span class="who">{{ bubble.role === 'user' ? '我' : (bubble.agent_name || activeMember?.name || activeProfile || '项目成员') }}</span>
        <p>{{ bubble.content }}</p>
      </article>
      <div v-if="!bubbles.length" class="oh-empty">
        <strong>你想让哪个开发成员做什么？</strong>
        <p class="muted">先选对话成员，再添加附件/发送；成员可读workspace docs/code，真实Hermes CLI执行，不伪造task_id。</p>
      </div>
    </div>

    <footer class="oh-composer-shell">
      <p v-if="uploadError" class="inline-error">{{ uploadError }}</p>
      <div
        class="oh-composer"
        :class="{ 'is-dragover': dragOver }"
        @dragover.prevent="dragOver = true"
        @dragleave.prevent="dragOver = false"
        @drop.prevent="onDrop"
      >
        <div v-if="dragOver" class="oh-drag-overlay">释放文件以添加到附件库</div>

        <div v-if="attachedUploads.length" class="oh-uploaded-files">
          <template v-for="item in attachedUploads" :key="`att-${item.id}`">
            <div v-if="item.kind === 'image'" class="oh-image-chip" :title="`${item.filename} · image_path → vision_analyze`">
              <img :src="item.download_url" :alt="item.filename">
              <button class="oh-chip-remove" type="button" title="从本次发送移除（不删文件库）" @click="removeAttachment(item.id)">×</button>
            </div>
            <div v-else class="oh-file-chip">
              <svg aria-hidden viewBox="0 0 24 22" fill="none" stroke="#979797" stroke-width="1.8"><path d="M6 2h7l5 5v13H6z"/><path d="M13 2v6h6"/></svg>
              <div class="oh-file-main">
                <strong>{{ item.filename }}</strong>
                <small>{{ extensionOf(item.filename) }} · {{ item.text_status }}{{ item.extract_reason ? ` (${item.extract_reason})` : '' }}</small>
              </div>
              <button class="oh-chip-remove" type="button" title="从本次发送移除（不删文件库）" @click="removeAttachment(item.id)">×</button>
            </div>
          </template>
        </div>

        <div class="oh-composer-row">
          <textarea
            v-model="input"
            rows="2"
            class="oh-chat-input"
            placeholder="你想让当前选中的开发成员做什么？可读附件/代码并回答或起草。"
            :disabled="busyChat || uploading"
            @keydown.enter.exact.prevent="send"
          ></textarea>
        </div>

        <div class="oh-composer-toolbar">
          <div class="oh-toolbar-left">
            <label class="oh-agent-select" aria-label="选择对话成员">
              <select v-model="selectedAgentCode" title="选择本项目开发团队成员">
                <option value="">对话成员 · 选择成员</option>
                <option v-for="member in teamMembers" :key="member.code"
                        :value="member.code" :disabled="!member.hermes_profile">
                  {{ member.name || '项目成员' }} · {{ member.leader_flag ? 'PM Leader' : '开发成员' }}
                </option>
              </select>
            </label>
            <button class="oh-icon-button" type="button" title="附件库（已上传文件）" :class="{ 'open': libraryOpen }" @click="toggleLibrary">
              <svg aria-hidden viewBox="0 0 24 20" fill="none" stroke="#979797" stroke-width="2"><path d="M12 4v16"/><path d="M4 12h16"/></svg>
            </button>
            <button class="oh-icon-button" type="button" title="添加附件（pdf/docx/md/txt/png/jpg/webp）" @click="fileInput?.click()">
              <svg aria-hidden viewBox="0 0 24 22" fill="none" stroke="#979797" stroke-width="1.85"><path d="M21 11l-9 9a6 6 0 01-8.5-8.5l9-9a4 4 0 015.7 5.7l-9 9a2 2 0 01-2.8-2.8l8.5-8.5"/></svg>
            </button>
            <button class="oh-pill" :class="{ 'open': leaderInfoOpen }" type="button" title="当前对话成员信息" @click="toggleLeaderInfo">
              <svg aria-hidden viewBox="0 0 24 22" fill="none" stroke="#979797" stroke-width="1.8"><rect x="7" y="7" width="10" height="10"/><path d="M9 3v4 M15 17v4 M3 10h4 M21 14h-4"/></svg>
              <strong>{{ activeMember?.name || '选成员' }}</strong>
              <span class="caret">
                <svg aria-hidden viewBox="0 0 24 20" fill="none" stroke="#979797" stroke-width="1.85"><path d="M6 9l6 7 6-7"/></svg>
              </span>
            </button>
          </div>
          <div class="oh-toolbar-right">
            <button
              class="oh-send-button"
              type="submit"
              aria-label="发送给当前对话成员"
              :disabled="busyChat || !input.trim()"
              @click.prevent="send"
            >
              <svg v-if="busyChat" class="oh-spin" aria-hidden viewBox="0 0 24 20" fill="none" stroke="#737373" stroke-width="2"><path d="M21 12a9 8.5 0 11-6.2-8"/></svg>
              <svg v-else aria-hidden viewBox="0 0 24 20" fill="none" stroke="#181818" stroke-width="2.2"><path d="M12 19V5"/><path d="M5 12l7-7 7 7"/></svg>
            </button>
          </div>
        </div>

        <input
          ref="fileInput"
          type="file"
          multiple
          class="oh-hidden-file"
          accept=".pdf,.docx,.md,.txt,.png,.jpg,.webp"
          @change="handleFileInput"
        >
      </div>

      <div class="oh-composer-chips">
        <button class="oh-chip selected" type="button" @click="toggleWorkspaceInfo">
          <svg aria-hidden viewBox="0 0 24 20" fill="none" stroke="#979797" stroke-width="1.8"><path d="M3 5h6l2-2h10v14H3z"/></svg>
          <strong>{{ projectInfo?.name || '项目工作台' }}</strong>
          <span class="caret">
            <svg aria-hidden viewBox="0 0 24 20" fill="none" stroke="#979797" stroke-width="1.85"><path d="M6 9l6 7 6-7"/></svg>
          </span>
        </button>
        <button class="oh-chip" type="button" @click="toggleLibrary">
          <svg aria-hidden viewBox="0 0 24 22" fill="none" stroke="#979797" stroke-width="1.85"><path d="M21 11l-9 9a6 6 0 01-8.5-8.5l9-9a4 4 0 015.7 5.7l-9 9a2 2 0 01-2.8-2.8l8.5-8.5"/></svg>
          <strong>{{ uploading ? '上传中…' : `附件库 ${uploads.length}` }}</strong>
          <span class="caret">
            <svg aria-hidden viewBox="0 0 24 20" fill="none" stroke="#979797" stroke-width="1.85"><path d="M6 9l6 7 6-7"/></svg>
          </span>
        </button>
      </div>

      <div v-if="libraryOpen" class="oh-popover oh-popover-library">
        <p class="oh-popover-title">附件库 · 选择本次发送</p>
        <div class="oh-popover-list">
          <button v-for="item in uploads" :key="`lib-${item.id}`" class="oh-menu-item" type="button" @click="toggleAttach(item.id)">
            <span class="oh-lib-state">{{ attachedIds.includes(item.id) ? '✓' : '○' }}</span>
            <strong>{{ item.filename }}</strong>
            <small>{{ extensionOf(item.filename) }} · {{ item.kind }} · {{ item.text_status }}</small>
          </button>
        </div>
        <p class="muted">移除只从本次发送，不删文件库/DB。</p>
      </div>

      <div v-if="workspaceInfoOpen" class="oh-popover oh-popover-info">
        <p class="oh-popover-title">项目信息</p>
        <div class="oh-detail-row"><span>项目目录</span><strong>{{ workspaceStatus(projectInfo?.workspace_root) }}</strong></div>
        <div class="oh-detail-row"><span>项目标识</span><strong>{{ projectInfo?.slug || '-' }}</strong></div>
        <div class="oh-detail-row"><span>看板</span><strong>{{ boardLabel(projectInfo?.board_slug) }}</strong></div>
        <div class="oh-detail-row"><span>远程仓库</span><strong>{{ projectInfo?.repo_owner ? `${projectInfo.repo_owner}/${projectInfo.repo_name}` : '未配置' }}</strong></div>
      </div>

      <div v-if="leaderInfoOpen" class="oh-popover oh-popover-info">
        <p class="oh-popover-title">当前对话成员</p>
        <div class="oh-detail-row"><span>成员名称</span><strong>{{ activeMember?.name || '-' }}</strong></div>
        <div class="oh-detail-row"><span>团队角色</span><strong>{{ activeMember?.leader_flag ? 'PM Leader' : (activeMember?.role_code || '开发成员') }}</strong></div>
        <div class="oh-detail-row"><span>Hermes Profile</span><strong>{{ profileLabel(activeProfile) }}</strong></div>
        <div class="oh-detail-row"><span>Profile状态</span><strong>{{ activeMember?.status || 'unlinked' }}</strong></div>
      </div>

      <p v-if="chatError" class="inline-error">{{ chatError }}</p>
    </footer>
  </section>
</template>

<style scoped>
.oh-hidden-file { display: none; }
.oh-lib-state {
  flex: none;
  width: 16px;
  color: #f7f7f7;
  text-align: center;
}
.oh-file-chip > svg { flex: none; width: 14px; height: 12px; }

.oh-agent-select {
  display: flex;
  min-width: 0;
  align-items: center;
}

.oh-agent-select > select {
  appearance: none;
  min-width: 0;
  max-width: min(13rem, 38vw);
  min-height: 36px;
  padding-right: 1.95rem;
  border: 1px solid rgba(255, 253, 252, .16);
  border-radius: .52rem;
  background:
    url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='14' height='8' viewBox='0 0 24 20' fill='none' stroke='%23979797' stroke-width='2.1'%3E%3Cpath d='M6 9l6 7 6-7'/%3E%3C/svg%3E")
    no-repeat right .68rem center,
    #282828;
  color: #ececec;
  transition:
    border-color .18s ease,
    background-color .2s ease,
    box-shadow .22s ease;
}

.oh-agent-select > select:hover {
  border-color: rgba(255, 253, 252, .32);
}

.oh-agent-select > select:focus-visible {
  outline: none;
  border-color: rgba(255, 253, 252, .42);
  box-shadow: 0 0 0 .16rem rgba(255, 253, 252, .08);
}

.oh-composer-toolbar,
.oh-toolbar-left {
  gap: clamp(.45rem, 1vw, .65rem);
}
</style>
