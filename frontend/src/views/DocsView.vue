<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue';
import { ApiError, fetchJson } from '../api.ts';
import type { Document, DocStage, Project } from '../types.ts';
import { useAppStore } from '../stores/app.ts';

const store = useAppStore();
const stageLabels: Record<DocStage, string> = {
  '00': '立项',
  '01': '需求',
  '02': '架构',
  '03': '任务计划',
  '04': '开发',
  '05': '测试',
  '06': '审查',
  '07': '发布',
  '08': '复盘/经验模板',
};

const selectedProjectId = ref<number | null>(null);
const formOpen = ref(false);
const submitting = ref(false);
const localError = ref('');
const openDocId = ref<number | null>(null);
const updatingStatusId = ref<number | null>(null);
const form = reactive({
  project_id: null as number | null,
  stage: '00' as DocStage,
  title: '',
  path: '',
  owner: '',
  content_md: '',
});

const filteredDocs = computed(() => {
  if (selectedProjectId.value === null) return store.docs;
  return store.docs.filter((doc) => doc.project_id === selectedProjectId.value);
});

onMounted(async () => {
  if (!store.projects.length) await store.loadProjects();
  if (selectedProjectId.value === null && store.projects.length) {
    selectedProjectId.value = store.projects[0].id;
  }
});

function toggleForm() {
  formOpen.value = !formOpen.value;
  localError.value = '';
  if (form.project_id === null && store.projects.length) form.project_id = selectedProjectId.value ?? store.projects[0].id;
}

async function submit() {
  if (!form.project_id || !form.title.trim()) {
    localError.value = '必须选择项目并填写文档标题。';
    return;
  }
  submitting.value = true;
  try {
    const created = await fetchJson<Document>('/api/docs', {
      method: 'POST',
      body: JSON.stringify({
        project_id: form.project_id,
        stage: form.stage,
        title: form.title.trim(),
        path: form.path.trim() || null,
        owner: form.owner.trim() || null,
        content_md: form.content_md,
      }),
    });
    store.notify(`文档「${created.title}」已创建 · v${created.version}`, 'success');
    await store.loadDocs();
    formOpen.value = false;
    Object.assign(form, { title: '', path: '', owner: '', content_md: '' });
  } catch (err) {
    const message = err instanceof ApiError ? err.message : String(err);
    localError.value = `文档创建失败：${message}`;
    store.notify(`文档创建失败：${message}`, 'error');
  } finally {
    submitting.value = false;
  }
}

const docReviewers = reactive<Record<number, string>>({});
const approvingId = ref<number | null>(null);

async function moveStatus(doc: Document, status: 'review' | 'published') {
  updatingStatusId.value = doc.id;
  try {
    const updated = await fetchJson<Document>(`/api/docs/${doc.id}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    });
    store.notify(`「${updated.title}」→ ${status === 'review' ? '待审查' : '已发布'} · v${updated.version}`, 'success');
    await store.loadDocs();
  } catch (err) {
    store.notify(`状态更新失败：${(err as Error).message}`, 'error');
  } finally {
    updatingStatusId.value = null;
  }
}

async function approveAndPublish(doc: Document) {
  const reviewer = (docReviewers[doc.id] ?? '').trim();
  if (!reviewer) {
    store.notify('发布前必须填写实名审批人；拒绝匿名批准。', 'error');
    return;
  }
  approvingId.value = doc.id;
  try {
    await fetchJson(`/api/docs/${doc.id}/approve`, {
      method: 'POST',
      body: JSON.stringify({ reviewer_name: reviewer, decision: 'approved' }),
    });
    const updated = await fetchJson<Document>(`/api/docs/${doc.id}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ status: 'published' }),
    });
    store.notify(`「${updated.title}」审批通过并发布 · v${updated.version}（快照已记）`, 'success');
    await store.loadDocs();
  } catch (err) {
    const message = err instanceof ApiError ? err.message : String(err);
    store.notify(`审批/发布失败：${message}`, 'error');
  } finally {
    approvingId.value = null;
  }
}

function statusTone(doc: Document) {
  return doc.status === 'published' ? 'badge-ok' : doc.status === 'review' ? 'badge-warn' : 'badge-neutral';
}

function statusLabel(doc: Document) {
  return doc.status === 'published' ? '已发布' : doc.status === 'review' ? '待审查' : '草稿';
}

function projectName(doc: Document): string {
  return store.projects.find((project) => project.id === doc.project_id)?.name ?? `项目#${doc.project_id}`;
}

function toggleDoc(docId: number) {
  openDocId.value = openDocId.value === docId ? null : docId;
}
</script>

<template>
  <section class="page-head">
    <div>
      <p class="kicker">DOCUMENT LIFECYCLE</p>
      <h1>文档 registry</h1>

    </div>
  </section>

  <section class="panel form-panel">
    <button class="form-toggle-btn" type="button" :aria-expanded="formOpen" @click="toggleForm">
      {{ formOpen ? '收起新建表单' : '＋ 新建文档' }}
    </button>
    <div v-if="formOpen" class="card form-card">
      <p v-if="!store.projects.length" class="form-error">先创建项目，文档必须挂在真实 project_id 上。</p>
      <form @submit.prevent="submit">
        <div class="form-grid">
          <label class="field"><span>项目 *</span>
            <select v-model.number="form.project_id">
              <option :value="null" disabled>选择项目</option>
              <option v-for="project in store.projects" :key="project.id" :value="project.id">{{ project.name }}</option>
            </select>
            <small class="field-hint">选择文档归属项目；没有可见项目时不能创建。</small>
          </label>
          <label class="field"><span>阶段 *</span>
            <select v-model="form.stage">
              <option v-for="(label, stage) in stageLabels" :key="stage" :value="stage">{{ label }}（{{ stage }}）</option>
            </select>
            <small class="field-hint">按交付阶段归档。</small>
          </label>
          <label class="field"><span>标题 *</span><input v-model="form.title" placeholder="例如：架构决策文档" /><small class="field-hint">文档标题，用于列表与引用。</small></label>
          <label class="field"><span>文档路径</span><input v-model="form.path" placeholder="例如：docs/02-architecture.md（可留空）" /><small class="field-hint">相对项目目录的 Git-backed 文档路径；可留空。</small></label>
          <label class="field"><span>负责人</span><input v-model="form.owner" placeholder="填写团队角色或账号（可留空）" /><small class="field-hint">负责该文档的团队实名；可留空。</small></label>
          <label class="field span2"><span>Markdown 内容</span><textarea v-model="form.content_md" placeholder="输入 Markdown 正文，例如：## 背景"></textarea><small class="field-hint">可选；填写后作为文档正文。</small></label>
        </div>
        <p v-if="localError" class="form-error">{{ localError }}</p>
        <button class="btn btn-primary" type="submit" :disabled="submitting || !store.projects.length">
          {{ submitting ? '创建中…' : '建文档' }}
        </button>
      </form>
    </div>
  </section>

  <div class="filter-row">
    <select v-model.number="selectedProjectId" aria-label="按项目筛选文档">
      <option :value="null">全部项目</option>
      <option v-for="project in store.projects" :key="`d-${project.id}`" :value="project.id">{{ project.name }}</option>
    </select>
  </div>

  <section v-if="!filteredDocs.length" class="empty-state">
    <strong>当前项目还没有文档</strong>
  </section>

  <div v-else class="entity-grid">
    <article v-for="doc in filteredDocs" :key="doc.id" class="card entity-card">
      <header class="card-head">
        <h3>{{ doc.title }}</h3>
        <span class="pill-badge status-dot" :class="statusTone(doc)">{{ statusLabel(doc) }}</span>
      </header>
      <dl class="meta-grid compact">
        <div><dt>阶段</dt><dd>{{ doc.stage }} · {{ stageLabels[doc.stage] }}</dd></div>
        <div><dt>项目</dt><dd>{{ projectName(doc) }}</dd></div>
        <div><dt>version</dt><dd>v{{ doc.version }}</dd></div>
        <div><dt>owner / path</dt><dd>{{ doc.owner ?? '未指定' }} · {{ doc.path ?? '本地DB only' }}</dd></div>
      </dl>

      <button class="btn btn-ghost" type="button" @click="toggleDoc(doc.id)">
        {{ openDocId === doc.id ? '收起内容' : '查看 Markdown 内容' }}
      </button>
      <pre v-if="openDocId === doc.id" class="code-pane">{{ doc.content_md || '（空内容）' }}</pre>

      <footer class="card-foot">
        <button
          v-if="doc.status === 'draft'"
          class="btn btn-ghost"
          type="button"
          :disabled="updatingStatusId === doc.id"
          @click="moveStatus(doc, 'review')"
        >
          送审 → review
        </button>
      </footer>

      <div v-if="doc.status === 'review'" class="filter-row">
        <label class="field"><span>审批人 *</span>
          <input v-model="docReviewers[doc.id]" placeholder="填写团队实名，如 owner-ray" />
          <small class="field-hint">用于记录真实人工审批；不自动代填。</small>
        </label>
        <button
          class="btn btn-primary"
          type="button"
          :disabled="approvingId === doc.id || !(docReviewers[doc.id] ?? '').trim()"
          @click="approveAndPublish(doc)"
        >
          {{ approvingId === doc.id ? '审批/发布中…' : '人工审批通过并发布' }}
        </button>
      </div>
    </article>
  </div>
</template>
