<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue';
import { ApiError, fetchJson } from '../api.ts';
import type { Feature, Project } from '../types.ts';
import { useAppStore } from '../stores/app.ts';

const store = useAppStore();
const selectedProjectId = ref<number | null>(null);
const formOpen = ref(false);
const submitting = ref(false);
const updatingId = ref<number | null>(null);
const localError = ref('');
const form = reactive({
  project_id: null as number | null,
  title: '',
  module: '',
  priority: 'M',
});

const filteredFeatures = computed(() => {
  if (selectedProjectId.value === null) return store.features;
  return store.features.filter((feature) => feature.project_id === selectedProjectId.value);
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
    localError.value = '必须选择项目并填写 Feature 标题。';
    return;
  }
  submitting.value = true;
  try {
    const created = await fetchJson<Feature>('/api/features', {
      method: 'POST',
      body: JSON.stringify({
        project_id: form.project_id,
        title: form.title.trim(),
        module: form.module.trim() || null,
        priority: form.priority,
      }),
    });
    store.notify(`Feature「${created.title}」已入 backlog`, 'success');
    await store.loadFeatures();
    formOpen.value = false;
    Object.assign(form, { title: '', module: '' });
  } catch (err) {
    const message = err instanceof ApiError ? err.message : String(err);
    localError.value = `Feature创建失败：${message}`;
    store.notify(`Feature创建失败：${message}`, 'error');
  } finally {
    submitting.value = false;
  }
}

async function updateStatus(feature: Feature, event: Event) {
  const next = (event.target as HTMLSelectElement).value as Feature['status'];
  updatingId.value = feature.id;
  try {
    const updated = await fetchJson<Feature>(`/api/features/${feature.id}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ status: next }),
    });
    store.notify(`「${updated.title}」→ ${updated.status}`, 'success');
    await store.loadFeatures();
  } catch (err) {
    store.notify(`Feature状态更新失败：${(err as Error).message}`, 'error');
  } finally {
    updatingId.value = null;
  }
}

function projectName(feature: Feature): string {
  return store.projects.find((project) => project.id === feature.project_id)?.name ?? `项目#${feature.project_id}`;
}

function tone(feature: Feature) {
  return feature.status === '开发中' ? 'badge-working' : feature.status === '待派发' ? 'badge-warn' : 'badge-neutral';
}
</script>

<template>
  <section class="page-head">
    <div>
      <p class="kicker">FEATURE BACKLOG</p>
      <h1>Feature backlog</h1>
      <p>待审查 → 待派发 → 开发中；状态更新真实落 SQLite。Feature→Kanban Task转化尚未接线时保持空态。</p>
    </div>
  </section>

  <section class="panel form-panel">
    <button class="form-toggle-btn" type="button" :aria-expanded="formOpen" @click="toggleForm">
      {{ formOpen ? '收起新建表单' : '＋ 新建 Feature' }}
    </button>
    <div v-if="formOpen" class="card form-card">
      <p v-if="!store.projects.length" class="form-error">先创建项目，Feature必须挂真实 project_id。</p>
      <form @submit.prevent="submit">
        <div class="form-grid">
          <label class="field"><span>项目 *</span>
            <select v-model.number="form.project_id">
              <option :value="null" disabled>选择项目</option>
              <option v-for="project in store.projects" :key="project.id" :value="project.id">{{ project.name }}</option>
            </select>
          </label>
          <label class="field"><span>标题 *</span><input v-model="form.title" placeholder="Board投影移动端适配" /></label>
          <label class="field"><span>module</span><input v-model="form.module" placeholder="board（可留空）" /></label>
          <label class="field"><span>优先级</span>
            <select v-model="form.priority">
              <option value="H">H</option>
              <option value="M">M</option>
              <option value="L">L</option>
            </select>
          </label>
        </div>
        <p v-if="localError" class="form-error">{{ localError }}</p>
        <button class="btn btn-primary" type="submit" :disabled="submitting || !store.projects.length">
          {{ submitting ? '创建中…' : '入 backlog' }}
        </button>
      </form>
    </div>
  </section>

  <div class="filter-row">
    <select v-model.number="selectedProjectId" aria-label="按项目筛选Feature">
      <option :value="null">全部项目</option>
      <option v-for="project in store.projects" :key="`f-${project.id}`" :value="project.id">{{ project.name }}</option>
    </select>
  </div>

  <section v-if="!filteredFeatures.length" class="empty-state">
    <strong>当前项目没有 Feature</strong>
    <p>先登记 backlog；在 Hermes board 接线后才把 Feature转成真实 T2/T3任务卡，不在此伪造 Kanban task。</p>
    <button class="btn btn-primary" type="button" @click="formOpen = true">＋ 新建 Feature</button>
  </section>

  <div v-else class="entity-grid">
    <article v-for="feature in filteredFeatures" :key="feature.id" class="card entity-card">
      <header class="card-head">
        <h3>{{ feature.title }}</h3>
        <span class="pill-badge status-dot" :class="tone(feature)">{{ feature.status }}</span>
      </header>
      <dl class="meta-grid compact">
        <div><dt>项目</dt><dd>{{ projectName(feature) }}</dd></div>
        <div><dt>module</dt><dd>{{ feature.module ?? '未标注' }}</dd></div>
        <div><dt>priority</dt><dd>{{ feature.priority }}</dd></div>
        <div><dt>updated</dt><dd>{{ new Date(feature.updated_at).toLocaleDateString('zh-CN') }}</dd></div>
      </dl>
      <footer class="card-foot">
        <label class="muted" for="status-{{ feature.id }}">流转状态</label>
        <select
          :id="`status-${feature.id}`"
          :value="feature.status"
          :disabled="updatingId === feature.id"
          @change="updateStatus(feature, $event)"
        >
          <option value="待审查">待审查</option>
          <option value="待派发">待派发</option>
          <option value="开发中">开发中</option>
        </select>
      </footer>
    </article>
  </div>
</template>
