<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import Icon from '../components/Icon.vue';
import { fetchJson } from '../api.ts';
import { useAppStore } from '../stores/app.ts';
import type { AgentTemplatesResponse, CronPlan, GithubConfig, GithubReadiness, ModelsResponse } from '../types.ts';

const store = useAppStore();

const githubConfig = ref<GithubConfig | null>(null);
const cronPlan = ref<CronPlan | null>(null);
const githubReadiness = ref<GithubReadiness | null>(null);
const modelsRegistry = ref<ModelsResponse | null>(null);
const agentTemplates = ref<AgentTemplatesResponse | null>(null);

onMounted(() => {
  if (!store.projection) store.loadProjection(true);
  if (!store.executionConfig) store.loadExecutionConfig();
  void loadIntegrations();
});

async function loadIntegrations(): Promise<void> {
  try {
    githubConfig.value = await fetchJson<GithubConfig>('/api/github/config');
  } catch {
    githubConfig.value = null;
  }
  if (!store.projects.length) await store.loadProjects(true);
  const projectId = store.projects[0]?.id ?? 1;
  try {
    cronPlan.value = await fetchJson<CronPlan>(`/api/cron/plan?project_id=${projectId}`);
  } catch {
    cronPlan.value = null;
  }
  try {
    modelsRegistry.value = await fetchJson<ModelsResponse>('/api/models');
  } catch {
    modelsRegistry.value = null;
  }
  try {
    agentTemplates.value = await fetchJson<AgentTemplatesResponse>('/api/agents/templates');
  } catch {
    agentTemplates.value = null;
  }
  try {
    githubReadiness.value = await fetchJson<GithubReadiness>('/api/github/repo-readiness');
  } catch {
    githubReadiness.value = null;
  }
}

const statCards = computed(() => [
  { value: String(store.counts.projects), label: '项目 registry' },
  { value: String(store.counts.docs), label: '文档台账 · 00–08阶段' },
  { value: String(store.counts.features), label: 'Feature backlog · 待派发' },
  { value: String(store.counts.inDevelopment), label: 'Feature · 开发中' },
  { value: String(store.projection?.counts.total ?? 0), label: 'Hermes任务 · 真实投影' },
]);

const healthTone = computed(() => {
  if (!store.health) return 'badge-neutral';
  return store.health.status === 'ok' ? 'badge-ok' : 'badge-danger';
});

const healthLabel = computed(() => {
  if (!store.health) return '未连接';
  return store.health.status === 'ok' ? `正常 · DB ${store.health.db_healthy ? '健康' : '异常'}` : '服务降级';
});

const projectionLabel = computed(() => {
  if (!store.projection) return '读取中';
  const status = store.projection.status;
  if (status === 'ok') return `在线 · ${store.projection.counts.total}张卡`;
  if (status === 'connected_empty') return '已连接 · 当前0任务';
  if (status === 'adapter_unavailable') return '适配器不可用';
  if (status === 'schema_mismatch') return 'Schema不匹配';
  return '投影异常';
});

const projectionTone = computed(() => {
  if (!store.projection) return 'badge-neutral';
  return store.projection.status === 'ok' ? 'badge-ok' : store.projection.status === 'connected_empty' ? 'badge-neutral' : 'badge-warn';
});

const executionLabel = computed(() => {
  if (!store.executionConfig) return '读取中';
  const enabled = store.executionConfig.openhands.enabled_for_execution;
  return `默认 ${store.executionConfig.default_backend} · OpenHands ${enabled ? '启用' : '关闭'}`;
});

const executionTone = computed(() => {
  if (!store.executionConfig) return 'badge-neutral';
  return store.executionConfig.openhands.enabled_for_execution ? 'badge-working' : 'badge-neutral';
});

const githubLabel = computed(() => {
  if (!githubConfig.value) return '读取中';
  return githubConfig.value.secret_configured
    ? `HMAC已配置 · ${githubConfig.value.deliveries_total}事件`
    : '未配置 → 503诚实拒绝';
});

const githubTone = computed(() => {
  if (!githubConfig.value) return 'badge-neutral';
  return githubConfig.value.secret_configured ? 'badge-ok' : 'badge-warn';
});

const cronLabel = computed(() => {
  if (!cronPlan.value) return '读取中';
  const status = cronPlan.value.status;
  if (status === 'ok') return `${cronPlan.value.count}条git-backed计划`;
  if (status === 'cron_plan_unavailable') return '.cronjobs.yaml不存在';
  return '计划格式无效';
});

const cronTone = computed(() => {
  if (!cronPlan.value) return 'badge-neutral';
  return cronPlan.value.status === 'ok' ? 'badge-ok' : 'badge-warn';
});
</script>

<template>
  <section class="page-head">
    <div>
      <p class="kicker">LOCAL CONTROL PLANE</p>
      <h1>本地控制面总览</h1>
      <p>项目、文档、Feature与Hermes Kanban 投影的统一入口。数据来自本机 API，未接入的适配器会明确标注。</p>
    </div>
  </section>

  <section class="hero">
    <article class="panel hero-copy">
      <p class="eyebrow">AI-NATIVE FACTORY</p>
      <h2>从需求到审查，一条真实可验收的开发控制面。</h2>
      <p>Hermes Projects/Kanban仍是编排与人工闸门主事实源；OpenHands只作为可选执行层，默认关闭。页面不伪造任务、覆盖率或CI结论。</p>
      <div class="hero-actions">
        <RouterLink to="/projects" class="btn btn-primary">进入项目 registry</RouterLink>
        <RouterLink to="/board" class="btn btn-ghost">查看 Board 投影</RouterLink>
        <RouterLink to="/execution" class="btn btn-ghost">
          <Icon name="execution" :size="17" />
          执行适配器
        </RouterLink>
      </div>
    </article>

    <aside class="card hero-signals">
      <div class="signal-list">
        <div class="signal">
          <strong>API / SQLite</strong>
          <span class="pill-badge status-dot" :class="healthTone">{{ healthLabel }}</span>
        </div>
        <div class="signal">
          <strong>Hermes Kanban</strong>
          <span class="pill-badge status-dot" :class="projectionTone">{{ projectionLabel }}</span>
        </div>
        <div class="signal">
          <strong>Board</strong>
          <span>{{ store.projection?.board ?? 'default' }} · 只读</span>
        </div>
        <div class="signal">
          <strong>ExecutionAdapter</strong>
          <span class="pill-badge status-dot" :class="executionTone">{{ executionLabel }}</span>
        </div>
      </div>
    </aside>

    <section class="stats-grid" aria-label="控制面统计">
      <article v-for="card in statCards" :key="card.label" class="card stat-card">
        <strong>{{ card.value }}</strong>
        <span>{{ card.label }}</span>
      </article>
    </section>

    <div class="dashboard-columns">
      <article class="card">
        <header class="card-head">
          <h3>Hermes Kanban 适配器</h3>
          <span class="pill-badge status-dot" :class="projectionTone">{{ projectionLabel }}</span>
        </header>
        <dl class="meta-grid compact">
          <div><dt>board</dt><dd>{{ store.projection?.board ?? 'default' }}</dd></div>
          <div><dt>status</dt><dd>{{ store.projection?.status ?? '读取中' }}</dd></div>
          <div><dt>任务总数</dt><dd>{{ store.projection?.counts.total ?? 0 }}</dd></div>
          <div><dt>需要你</dt><dd>{{ store.projection?.counts.needs_you ?? 0 }} · blocked/H闸门</dd></div>
        </dl>
        <p class="muted">
          {{ store.projection?.status === 'connected_empty'
            ? '已连接真实 Hermes DB，但当前 board 没有任务；不伪造卡片。'
            : '投影只读 Hermes tasks，不复制 Projects 表，也不允许 UI 改写闸门。' }}
        </p>
      </article>

      <article class="card">
        <header class="card-head">
          <h3>执行适配器</h3>
          <small>ExecutionAdapter</small>
        </header>
        <dl class="meta-grid compact">
          <div><dt>默认 backend</dt><dd>{{ store.executionConfig?.default_backend ?? 'hermes' }}</dd></div>
          <div><dt>允许 backend</dt><dd>{{ store.executionConfig?.allowed_backends.join(' · ') ?? 'hermes' }}</dd></div>
          <div><dt>OpenHands opt-in</dt><dd>{{ store.executionConfig?.openhands.enabled_for_execution ? '开启' : '关闭（默认）' }}</dd></div>
          <div><dt>会话密钥</dt><dd>{{ store.executionConfig?.openhands.session_key_configured ? '已配置（不回显）' : '未配置 → 不可创建外部会话' }}</dd></div>
        </dl>
        <p class="muted">Hermes只链接真实 Kanban card；OpenHands仅 REST 可选适配，不改其后端源码。</p>
      </article>
    </div>

    <article class="card integration-card">
      <header class="card-head">
        <h3>GitHub &amp; Cron 集成骨架</h3>
        <small>Webhook HMAC · git-backed plan</small>
      </header>
      <dl class="meta-grid compact">
        <div><dt>GitHub HMAC</dt><dd>{{ githubConfig?.secret_configured ? '已配置（不回显）' : '未配置 → 503拒绝' }}</dd></div>
        <div><dt>Webhook接收</dt><dd>{{ githubConfig?.accepting_webhooks ? '开启' : '关闭' }}</dd></div>
        <div><dt>Delivery台账</dt><dd>{{ githubConfig?.deliveries_total ?? 0 }} · X-GitHub-Delivery dedup</dd></div>
        <div><dt>CI workflow</dt><dd>{{ githubReadiness?.workflow_exists ? ((githubReadiness.jobs ?? []).join(' · ') || 'jobs未声明') : '缺失' }}</dd></div>
        <div><dt>Ruleset</dt><dd>{{ githubReadiness?.ruleset_exists ? (githubReadiness.required_checks_match ? 'valid · checks匹配' : 'invalid · checks不匹配') : '缺失' }}</dd></div>
        <div><dt>Remote / Actions</dt><dd>{{ githubReadiness?.remote_configured ? '已配 remote · 未验绿证' : '本地骨架 · 未推送远端' }} · green={{ githubReadiness?.actions_green ? 'true' : 'false(不伪造)' }}</dd></div>
        <div><dt>Cron plan</dt><dd>{{ cronLabel }}</dd></div>
        <div><dt>计划条数</dt><dd>{{ cronPlan?.count ?? 0 }}</dd></div>
        <div><dt>Runner</dt><dd>{{ cronPlan?.runner_enabled ? '启用' : '未启用（只解析）' }}</dd></div>
      </dl>
      <p class="muted">HMAC校验通过前不读payload；只存安全元数据。Cron仅解析 .cronjobs.yaml，不在本机调度执行。</p>
    </article>

    <article class="card registry-card">
      <header class="card-head">
        <h3>Model &amp; Agent registry</h3>
        <small>M2 control-plane skeleton</small>
      </header>
      <dl class="meta-grid compact">
        <div><dt>模型 profiles</dt><dd>{{ modelsRegistry?.count ?? 0 }} · local-only</dd></div>
        <div><dt>首个 profile</dt><dd>{{ modelsRegistry?.items[0]?.name ?? '未登记' }}</dd></div>
        <div><dt>模型精度</dt><dd>{{ modelsRegistry?.items[0]?.precision ?? '—' }}</dd></div>
        <div><dt>Agent 模板</dt><dd>{{ agentTemplates?.count ?? 0 }} · 六角色</dd></div>
        <div><dt>Spawn supported</dt><dd>{{ agentTemplates?.spawn_supported ? '是' : '否（不伪建 worker）' }}</dd></div>
      </dl>
      <p class="muted">模型测试仅允许 loopback/RFC1918；密钥只报告presence不回显。Agent模板不冒充 Hermes profile/gateway。</p>
    </article>
  </section>
</template>
