<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { ApiError, fetchJson } from '../api.ts';

interface AgentTemplate {
  code: string;
  name: string;
  role_description: string;
  skills: string[];
  tools: string[];
}

interface AgentProfile {
  id: number;
  code: string;
  name: string;
  template_code?: string | null;
  model_profile_id?: number | null;
  status?: string;
}

interface AgentsResponse {
  status: string;
  count: number;
  items: AgentProfile[];
}

interface TemplatesResponse {
  status: string;
  count: number;
  items: AgentTemplate[];
}

interface GatewayConfig {
  spawn_supported: boolean;
  port_range: number[];
  reason?: string;
}

const templates = ref<AgentTemplate[]>([]);
const agents = ref<AgentProfile[]>([]);
const gateway = ref<GatewayConfig | null>(null);
const loading = ref(true);
const errorText = ref('');

async function loadRegistry() {
  loading.value = true;
  errorText.value = '';
  try {
    const [tpl, profiles, gw] = await Promise.all([
      fetchJson<TemplatesResponse>('/api/agents/templates'),
      fetchJson<AgentsResponse>('/api/agents'),
      fetchJson<GatewayConfig>('/api/agents/gateway/config'),
    ]);
    templates.value = tpl.items;
    agents.value = profiles.items;
    gateway.value = gw;
  } catch (err) {
    errorText.value =
      err instanceof ApiError ? `${err.statusCode} ${err.message}` : (err as Error).message;
  } finally {
    loading.value = false;
  }
}

onMounted(loadRegistry);
</script>

<template>
  <div class="page-shell">
    <section class="page-head">
      <p class="eyebrow">Agents / registry</p>
      <h1>智能体注册表</h1>
      <p class="muted">
        七角色模板 + Hermes profile 登记；staging 不伪造 worker/gateway spawn。
      </p>
      <RouterLink to="/role-templates" class="btn btn-primary">角色模板卡片 →</RouterLink>
    </section>

    <div class="grid cards-grid">
      <article v-for="tpl in templates" :key="tpl.code" class="card">
        <p class="badge">{{ tpl.code }}</p>
        <h2>{{ tpl.name }}</h2>
        <p class="muted">{{ tpl.role_description }}</p>
        <div class="chip-row">
          <span v-for="skill in tpl.skills" :key="`s-${tpl.code}-${skill}`" class="chip">{{ skill }}</span>
          <span v-for="tool in tpl.tools" :key="`t-${tpl.code}-${tool}`" class="chip chip-alt">{{ tool }}</span>
        </div>
      </article>
    </div>

    <section class="panel">
      <h2>已登记 AgentProfile</h2>
      <p v-if="loading" class="muted">读取注册表…</p>
      <p v-else-if="errorText" class="muted">{{ errorText }}</p>
      <ul v-else-if="agents.length" class="list-stack">
        <li v-for="agent in agents" :key="agent.id" class="list-row">
          <strong>{{ agent.code }}</strong>
          <span class="muted">{{ agent.name }} · {{ agent.template_code ?? 'custom' }}</span>
          <span class="chip">{{ agent.status ?? 'unlinked' }}</span>
        </li>
      </ul>
      <p v-else class="muted">暂无 AgentProfile；模板可注册但 profile 保持 unlinked。</p>
    </section>

    <section class="panel">
      <h2>Gateway 配置</h2>
      <p v-if="gateway" class="muted">
        spawn_supported={{ gateway.spawn_supported }} · 端口 {{ gateway.port_range.join('–') }}；
        {{ gateway.reason }}
      </p>
    </section>
  </div>
</template>
