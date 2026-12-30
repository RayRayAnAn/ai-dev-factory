<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue';
import { ApiError, fetchJson } from '../api.ts';
import type {
  Account,
  AccountSessionResponse,
  RoleTemplateItem,
  RoleTemplatesResponse,
  TemplateAgentsResponse,
} from '../types.ts';

const templates = ref<RoleTemplateItem[]>([]);
const account = ref<Account | null>(null);
const loading = ref(true);
const errorText = ref('');
const editingCode = ref<string | null>(null);
const selectedAgentsCode = ref<string | null>(null);
const agentItems = ref<TemplateAgentsResponse['items']>([]);
const savingCode = ref<string | null>(null);
const draft = reactive({ name: '', description: '', skills: '', tools: '', mcp: '' });

async function loadSession() {
  try {
    const me = await fetchJson<AccountSessionResponse>('/api/accounts/me');
    account.value = me.account;
  } catch (err) {
    if (!(err instanceof ApiError && err.statusCode === 401)) errorText.value = String(err);
    account.value = null;
  }
}

async function loadTemplates() {
  loading.value = true;
  try {
    const response = await fetchJson<RoleTemplatesResponse>('/api/role-templates');
    templates.value = response.items;
  } catch (err) {
    errorText.value = err instanceof ApiError ? `${err.statusCode} ${err.message}` : String(err);
  } finally {
    loading.value = false;
  }
}

function startEdit(item: RoleTemplateItem) {
  editingCode.value = item.code;
  draft.name = item.name;
  draft.description = item.role_description;
  draft.skills = item.skills.join(', ');
  draft.tools = item.tools.join(', ');
  draft.mcp = item.mcp_servers.join(', ');
}

function splitChips(raw: string) {
  return raw.split(',').map((part) => part.trim()).filter(Boolean);
}

async function saveEdit(code: string) {
  savingCode.value = code;
  try {
    await fetchJson<{ status: string }>(`/api/role-templates/${code}`, {
      method: 'PATCH',
      body: JSON.stringify({
        name: draft.name.trim(),
        role_description: draft.description.trim(),
        skills: splitChips(draft.skills),
        tools: splitChips(draft.tools),
        mcp_servers: splitChips(draft.mcp),
      }),
    });
    editingCode.value = null;
    await loadTemplates();
  } catch (err) {
    errorText.value = err instanceof ApiError ? `${err.statusCode} ${err.message}` : String(err);
  } finally {
    savingCode.value = null;
  }
}

async function showAgents(code: string) {
  selectedAgentsCode.value = code;
  agentItems.value = [];
  try {
    const response = await fetchJson<TemplateAgentsResponse>(`/api/role-templates/${code}/agents`);
    agentItems.value = response.items;
  } catch (err) {
    errorText.value = err instanceof ApiError ? `${err.statusCode} ${err.message}` : String(err);
  }
}

onMounted(async () => {
  await loadSession();
  await loadTemplates();
});
</script>

<template>
  <div class="page-shell">
    <section class="page-head template-head">
      <p class="eyebrow">ROLE TEMPLATES</p>
      <h1>角色模板卡片</h1>
      <p class="muted">Skills/Tools/MCP 可编辑；新 Agent 读取最新版本。</p>
      <span v-if="account" class="badge badge-ok">账号 {{ account.nickname }} · 计数已按本账号过滤</span>
    </section>

    <p v-if="errorText" class="alert-card">{{ errorText }}</p>
    <div v-if="loading && !templates.length" class="entity-grid">
      <article v-for="n in 3" :key="`tpl-skel-${n}`" class="card skeleton-card">
        <div class="skeleton-line"></div>
        <div class="skeleton-line"></div>
      </article>
    </div>

    <section v-else class="entity-grid template-grid">
      <article v-for="item in templates" :key="`role-${item.code}`" class="card template-card">
        <header class="card-head">
          <h3>{{ item.name }}</h3>
          <span class="pill-badge badge-neutral">v{{ item.version }} · {{ item.agents_using_count }} agent</span>
        </header>
        <p class="mono">{{ item.code }}</p>
        <p>{{ item.role_description }}</p>
        <div class="chip-row">
          <span v-for="skill in item.skills" :key="`r-sk-${item.code}-${skill}`" class="chip">{{ skill }}</span>
          <span v-for="tool in item.tools" :key="`r-tl-${item.code}-${tool}`" class="chip chip-alt">{{ tool }}</span>
          <span v-for="mcp in item.mcp_servers" :key="`r-mc-${item.code}-${mcp}`" class="chip chip-mcp">MCP · {{ mcp }}</span>
          <span v-if="!item.mcp_servers.length" class="chip chip-muted">MCP 未配置</span>
        </div>

        <template v-if="editingCode === item.code">
          <div class="edit-grid">
            <label><span>名称</span><input v-model="draft.name" placeholder="例如：product-manager" /><small class="field-hint">角色显示名，团队与模板列表用。</small></label>
            <label><span>角色说明</span><input v-model="draft.description" placeholder="一句话职责，例如：拆任务与验收" /><small class="field-hint">说明该角色负责什么。</small></label>
            <label><span>技能（逗号分隔）</span><input v-model="draft.skills" placeholder="例如：planning, docs" /><small class="field-hint">填该 Agent 可用的技能代码。</small></label>
            <label><span>工具（逗号分隔）</span><input v-model="draft.tools" placeholder="例如：read_file, terminal" /><small class="field-hint">填该 Agent 可用的工具名。</small></label>
            <label><span>MCP 服务（逗号分隔，可选）</span><input v-model="draft.mcp" placeholder="例如：hermes-filesystem（可留空）" /><small class="field-hint">只填已安装的 MCP 服务名。</small></label>
          </div>
          <footer class="card-foot">
            <button class="btn btn-primary" type="button" :disabled="savingCode === item.code" @click="saveEdit(item.code)">
              {{ savingCode === item.code ? '保存中…' : '保存并递增版本' }}
            </button>
            <button class="btn btn-ghost" type="button" @click="editingCode = null">取消</button>
          </footer>
        </template>

        <footer v-else class="card-foot">
          <button class="btn btn-primary" type="button" @click="startEdit(item)">编辑模板</button>
          <button class="btn btn-ghost" type="button" @click="showAgents(item.code)">查看 {{ item.agents_using_count }} agents</button>
        </footer>
      </article>
    </section>

    <section v-if="selectedAgentsCode" class="panel agents-panel">
      <header>
        <h2>模板 {{ selectedAgentsCode }} 的 agents</h2>
        <button class="btn btn-ghost" type="button" @click="selectedAgentsCode = null">关闭</button>
      </header>
      <p v-if="!agentItems.length" class="muted">本账号暂无使用该模板的 agent；切换其他账号不会显示其列表。</p>
      <div v-else class="entity-grid">
        <article v-for="agent in agentItems" :key="`tmpl-agent-${agent.id}`" class="card">
          <header class="card-head"><h3>{{ agent.code }}</h3><span class="pill-badge badge-neutral">{{ agent.status ?? 'unlinked' }}</span></header>
          <p>{{ agent.project_name ?? '全局 registry' }}</p>
          <div class="chip-row">
            <span v-for="skill in agent.skills" :key="`a-sk-${agent.id}-${skill}`" class="chip">{{ skill }}</span>
            <span v-for="mcp in agent.mcp_servers" :key="`a-mc-${agent.id}-${mcp}`" class="chip chip-mcp">MCP · {{ mcp }}</span>
          </div>
        </article>
      </div>
    </section>
  </div>
</template>

<style scoped>
.template-head {
  max-width: 780px;
}
.template-grid {
  align-items: start;
}
.template-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.edit-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}
.edit-grid label {
  display: grid;
  gap: 4px;
}
.edit-grid input {
  width: 100%;
  min-width: 0;
}
.chip-mcp {
  background: color-mix(in srgb, #8b5cf6 18%, transparent);
}
.chip-muted {
  opacity: 0.7;
}
@media (max-width: 767px) {
  .edit-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
