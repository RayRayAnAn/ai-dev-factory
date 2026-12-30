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
  slug: string;
  workspace_root: string;
  board_slug?: string | null;
  repo_owner?: string | null;
  repo_name?: string | null;
}

interface TeamMember {
  code: string;
  role_code?: string;
  hermes_profile?: string | null;
  leader_flag?: boolean;
}

interface TeamResponse { members: TeamMember[] }

interface UploadListResponse { items: UploadItem[] }
interface UploadPostResponse { item?: UploadItem; detail?: string }
interface ChatResponse {
  answer?: string;
  session_id?: string | null;
  leader_profile?: string | null;
  workspace_root?: string;
  detail?: string;
}
interface Bubble { role: 'user' | 'assistant'; content: string }

const props = defineProps<{ projectId: number }>();
const uploads = ref<UploadItem[]>([]);
const attachedIds = ref<number[]>([]);
const historyItems = ref<ChatHistoryItem[]>([]);
const projectInfo = ref<ProjectInfo | null>(null);
const teamLeader = ref<TeamMember | null>(null);
const leaderProfile = ref('');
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
      teamLeader.value = (team.members ?? []).find((member) => member.leader_flag === true) ?? null;
      leaderProfile.value = teamLeader.value?.hermes_profile ?? '';
    }
  } catch {
    projectInfo.value = null;
    teamLeader.value = null;
  }
}

onMounted(async () => {
  await Promise.all([loadUploads(), loadHistory(), loadContext()]);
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
  chatError.value = '';
  bubbles.value.push({ role: 'user', content: message });
  input.value = '';
  busyChat.value = true;
  try {
    const response = await fetch(`/api/projects/${props.projectId}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message, upload_ids: attachedIds.value }),
    });
    const body = await response.json() as ChatResponse;
    if (!response.ok) throw new Error(body.detail || `HTTP ${response.status}`);
    answerSession.value = body.session_id ?? '';
    leaderProfile.value = body.leader_profile ?? leaderProfile.value;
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
  <section class="oh-chat-thread">
    <header class="oh-chat-head">
      <div>
        <h2>项目 Leader Chat</h2>
        <p class="muted">真实leader profile `-z` one-shot · Hermes CLI桥；PDF/Word/TXT抽取、图片vision路径；DB只存用户消息+session。</p>
      </div>
    </header>

    <article v-if="!leaderProfile" class="oh-info-card">
      <strong>Leader profile 未 provision</strong>
      <p class="muted">先到团队页 Provision Profiles；Chat不会伪造leader回答。</p>
    </article>

    <p class="oh-chat-meta">历史用户消息 {{ historyItems.length }} 条（assistant正文不入库） · session={{ answerSession || '尚未建立' }}</p>
    <div class="oh-chat-scroll">
      <article v-for="(bubble, index) in bubbles" :key="`c-${index}`" class="oh-message" :class="bubble.role">
        <span class="who">{{ bubble.role === 'user' ? '我' : (leaderProfile || '项目 Leader') }}</span>
        <p>{{ bubble.content }}</p>
      </article>
      <div v-if="!bubbles.length" class="oh-empty">
        <strong>你想让项目 Leader 做什么？</strong>
        <p class="muted">添加附件 → 发送；leader可读workspace docs/code，真实Hermes CLI执行，不伪造task_id。</p>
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
            placeholder="你想开发什么？让项目leader读附件/代码并回答或起草。"
            :disabled="busyChat || uploading"
            @keydown.enter.exact.prevent="send"
          ></textarea>
        </div>

        <div class="oh-composer-toolbar">
          <div class="oh-toolbar-left">
            <button class="oh-icon-button" type="button" title="附件库（已上传文件）" :class="{ 'open': libraryOpen }" @click="toggleLibrary">
              <svg aria-hidden viewBox="0 0 24 20" fill="none" stroke="#979797" stroke-width="2"><path d="M12 4v16"/><path d="M4 12h16"/></svg>
            </button>
            <button class="oh-icon-button" type="button" title="添加附件（pdf/docx/md/txt/png/jpg/webp）" @click="fileInput?.click()">
              <svg aria-hidden viewBox="0 0 24 22" fill="none" stroke="#979797" stroke-width="1.85"><path d="M21 11l-9 9a6 6 0 01-8.5-8.5l9-9a4 4 0 015.7 5.7l-9 9a2 2 0 01-2.8-2.8l8.5-8.5"/></svg>
            </button>
            <button class="oh-pill" :class="{ 'open': leaderInfoOpen }" type="button" title="项目leader profile信息" @click="toggleLeaderInfo">
              <svg aria-hidden viewBox="0 0 24 22" fill="none" stroke="#979797" stroke-width="1.8"><rect x="7" y="7" width="10" height="10"/><path d="M9 3v4 M15 17v4 M3 10h4 M21 14h-4"/></svg>
              <strong>{{ leaderProfile || '未provision' }}</strong>
              <span class="caret">
                <svg aria-hidden viewBox="0 0 24 20" fill="none" stroke="#979797" stroke-width="1.85"><path d="M6 9l6 7 6-7"/></svg>
              </span>
            </button>
          </div>
          <div class="oh-toolbar-right">
            <button
              class="oh-icon-button"
              type="button"
              aria-label="语音听写未接入MVP（disabled）"
              title="语音听写未接入MVP；禁用不伪造转写"
              disabled
            >
              <svg aria-hidden viewBox="0 0 24 22" fill="none" stroke="#565656" stroke-width="1.8"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 10a7 6.8 0 0014 0"/><path d="M12 18v3"/></svg>
            </button>
            <button
              class="oh-send-button"
              type="submit"
              aria-label="发送给项目leader"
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
          <strong>{{ projectInfo?.slug || `项目#${projectId}` }}</strong>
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
        <p class="oh-popover-title">项目负责人</p>
        <div class="oh-detail-row"><span>Hermes Profile</span><strong>{{ profileLabel(leaderProfile) }}</strong></div>
        <div class="oh-detail-row"><span>Agent 标识</span><strong>{{ teamLeader?.code || '-' }}</strong></div>
        <div class="oh-detail-row"><span>团队角色</span><strong>{{ teamLeader?.role_code || 'commander' }}</strong></div>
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
</style>
