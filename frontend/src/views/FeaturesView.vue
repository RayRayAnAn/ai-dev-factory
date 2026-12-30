<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue';
import { ApiError, fetchJson } from '../api.ts';
import type { Feature, FeaturePlanGateResponse, FeaturePlanResponse, Project } from '../types.ts';
import { useAppStore } from '../stores/app.ts';

const store = useAppStore();
const selectedProjectId = ref<number | null>(null);
const formOpen = ref(false);
const submitting = ref(false);
const updatingId = ref<number | null>(null);
const planLoadingId = ref<number | null>(null);
const gateLoading = ref<'H1' | 'H2' | null>(null);
const planReviewer = ref('');
const localError = ref('');
const planResults = reactive<Record<number, FeaturePlanResponse>>({});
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

const reviewers = reactive<Record<number, string>>({});
const reviewingId = ref<number | null>(null);
const dispatchLoadingId = ref<number | null>(null);

async function reviewFeature(feature: Feature) {
  const reviewer = (reviewers[feature.id] ?? '').trim();
  if (!reviewer) {
    store.notify('评审必须填写实名确认者；拒绝匿名。', 'error');
    return;
  }
  reviewingId.value = feature.id;
  try {
    const response = await fetchJson<{ status: string; feature: Feature }>(`/api/features/${feature.id}/review`, {
      method: 'POST',
      body: JSON.stringify({ reviewer_name: reviewer }),
    });
    store.notify(`「${feature.title}」评审通过（${response.feature.reviewed_by}）→ ${response.feature.status}`, 'success');
    await store.loadFeatures();
  } catch (err) {
    const message = err instanceof ApiError ? err.message : String(err);
    store.notify(`评审失败：${message}`, 'error');
  } finally {
    reviewingId.value = null;
  }
}

async function requestDispatch(feature: Feature) {
  dispatchLoadingId.value = feature.id;
  try {
    const response = await fetchJson<{ status: string; dispatch?: { state: string } }>(`/api/features/${feature.id}/dispatch`, {
      method: 'POST',
    });
    store.notify(`派发请求已登记 · 实际状态 ${response.dispatch?.state ?? response.status}（不伪造 Kanban）`, 'success');
  } catch (err) {
    const message = err instanceof ApiError ? err.message : String(err);
    store.notify(`派发登记失败：${message}`, 'error');
  } finally {
    dispatchLoadingId.value = null;
  }
}

async function generatePlan(feature: Feature) {
  if (planLoadingId.value !== null) return;
  planLoadingId.value = feature.id;
  try {
    const plan = await fetchJson<FeaturePlanResponse>(`/api/features/${feature.id}/plan`, {
      method: 'POST',
      body: JSON.stringify({ approved_by_human: false }),
    });
    planResults[feature.id] = plan;
    store.notify(`计划 ${plan.plan_key} · 6角色任务；H1/H2待人工确认，未写Kanban`, 'success');
  } catch (err) {
    const message = err instanceof ApiError ? err.message : String(err);
    store.notify(`任务计划生成失败：${message}`, 'error');
  } finally {
    planLoadingId.value = null;
  }
}

async function approveGate(feature: Feature, gateCode: 'H1' | 'H2') {
  const reviewer = planReviewer.value.trim();
  if (!reviewer) {
    store.notify('人工确认必须先填写实名确认者；拒绝匿名自动批准。', 'error');
    return;
  }
  if (gateLoading.value !== null) return;
  gateLoading.value = gateCode;
  try {
    const response = await fetchJson<FeaturePlanGateResponse>(`/api/features/${feature.id}/plan/${gateCode}`, {
      method: 'POST',
      body: JSON.stringify({ reviewer_name: reviewer }),
    });
    const current = planResults[feature.id];
    if (current) {
      current.human_gates = response.human_gates;
      current.dispatch = response.dispatch;
    }
    store.notify(`${gateCode} 人工确认已记录（${response.reviewer_name}）· dispatch ${response.dispatch.state}`, 'success');
  } catch (err) {
    const message = err instanceof ApiError ? err.message : String(err);
    store.notify(`${gateCode} 确认记录失败：${message}`, 'error');
  } finally {
    gateLoading.value = null;
  }
}

function gateSummary(feature: Feature): string {
  const plan = planResults[feature.id];
  if (!plan) return '';
  return plan.human_gates.map((gate) => `${gate.code} ${gate.state === 'pending' ? '待人工确认' : '已记录人工确认'}`).join(' · ');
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
            <small class="field-hint">选择 Feature 归属项目；没有可见项目时不能创建。</small>
          </label>
          <label class="field"><span>标题 *</span><input v-model="form.title" placeholder="例如：Board 投影移动端适配" /><small class="field-hint">一句话描述要实现的功能。</small></label>
          <label class="field"><span>所属模块</span><input v-model="form.module" placeholder="例如：board（可留空）" /><small class="field-hint">功能所在模块；留空则仅按标题归类。</small></label>
          <label class="field"><span>优先级</span>
            <select v-model="form.priority">
              <option value="H">高（H）</option>
              <option value="M">中（M）</option>
              <option value="L">低（L）</option>
            </select>
            <small class="field-hint">影响看板排序与派发顺序。</small>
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
        <button
          class="btn btn-ghost plan-btn"
          type="button"
          :disabled="planLoadingId === feature.id"
          @click="generatePlan(feature)"
        >
          {{ planLoadingId === feature.id ? '生成计划中…' : '生成六角色任务计划（不派发）' }}
        </button>
      </footer>

      <div v-if="feature.status === '待审查' || feature.status === '待派发'" class="filter-row">
        <label class="field"><span>评审人 *</span>
          <input v-model="reviewers[feature.id]" placeholder="填写团队实名，如 product-manager" />
          <small class="field-hint">用于记录真实评审人，不自动代填。</small>
        </label>
        <button
          v-if="feature.status === '待审查'"
          class="btn btn-ghost"
          type="button"
          :disabled="reviewingId === feature.id || !(reviewers[feature.id] ?? '').trim()"
          @click="reviewFeature(feature)"
        >
          {{ reviewingId === feature.id ? '评审记录中…' : '评审通过 → 待派发' }}
        </button>
        <button
          v-else
          class="btn btn-ghost"
          type="button"
          :disabled="dispatchLoadingId === feature.id"
          @click="requestDispatch(feature)"
        >
          {{ dispatchLoadingId === feature.id ? '登记中…' : '登记派发请求（不真派）' }}
        </button>
      </div>

      <div v-if="planResults[feature.id]" class="plan-preview">
        <header class="plan-head">
          <strong>{{ planResults[feature.id].plan_key }}</strong>
          <span class="pill-badge badge-warn">{{ planResults[feature.id].task_count }} 任务</span>
        </header>
        <ul class="plan-roles" aria-label="六角色计划">
          <li v-for="item in planResults[feature.id].items" :key="`${planResults[feature.id].plan_key}-${item.role_code}`">
            {{ item.role_code }}
          </li>
        </ul>
        <p class="plan-gates">{{ gateSummary(feature) }}</p>
        <div class="plan-gate-controls">
          <label class="field plan-reviewer-field"><span>人工确认者 *</span>
            <input v-model="planReviewer" placeholder="填写团队实名人工确认者，不自动批准" />
            <small class="field-hint">必须是真人；用于 H1/H2 人工门禁记录。</small>
          </label>
          <div class="plan-gate-buttons">
            <button
              class="btn btn-ghost gate-btn"
              type="button"
              :disabled="gateLoading !== null || !planReviewer.trim()"
              @click="approveGate(feature, 'H1')"
            >{{ gateLoading === 'H1' ? '记录中…' : '记录 H1 人工确认' }}</button>
            <button
              class="btn btn-ghost gate-btn"
              type="button"
              :disabled="gateLoading !== null || !planReviewer.trim()"
              @click="approveGate(feature, 'H2')"
            >{{ gateLoading === 'H2' ? '记录中…' : '记录 H2 人工确认' }}</button>
          </div>
        </div>
        <small>计划 ≠ 派发：{{ planResults[feature.id].dispatch.state }}；不写 Hermes task_id/Kanban。</small>
      </div>
    </article>
  </div>
</template>
