<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue';
import { fetchJson } from '../api.ts';
import type { Account, AgentTemplateItem } from '../types.ts';

interface ModelProfileLite {
  id: number;
  name: string;
  model_id: string;
}

const props = defineProps<{
  templates: AgentTemplateItem[];
  account: Account | null;
  takenRoles: string[];
}>();

const emit = defineEmits<{
  (event: 'add', member: {
    role_code: string;
    template_code: string;
    employee_name: string;
    leader_flag: false;
    bound_account_id: number | null;
    model_profile_id: number | null;
    soul_md: string;
    api_key_env: string;
  }): void;
  (event: 'close'): void;
}>();

const models = ref<ModelProfileLite[]>([]);
const localError = ref('');
const form = reactive({
  role_code: '',
  employee_name: '',
  bound_account_id: props.account?.id ?? null,
  model_profile_id: null as number | null,
  soul_md: '',
  api_key_env: '',
});

const availableRoles = computed(() =>
  props.templates.filter(
    (item) => item.code !== 'product-manager' && item.code !== 'commander'
      && !props.takenRoles.includes(item.code),
  ),
);

const selectedTemplate = computed(() =>
  availableRoles.value.find((item) => item.code === form.role_code) ?? null,
);

onMounted(async () => {
  try {
    const body = await fetchJson<{ status: string; items?: ModelProfileLite[] }>('/api/models');
    models.value = body.items ?? [];
  } catch {
    models.value = [];
  }
});

function add() {
  localError.value = '';
  if (!form.role_code) {
    localError.value = '请选择角色类型。';
    return;
  }
  const template = selectedTemplate.value;
  if (!template) {
    localError.value = '该角色模板当前不可用。';
    return;
  }
  emit('add', {
    role_code: template.code,
    template_code: template.code,
    employee_name: form.employee_name.trim() || template.name,
    leader_flag: false,
    bound_account_id: form.bound_account_id,
    model_profile_id: form.model_profile_id,
    soul_md: form.soul_md.trim(),
    api_key_env: form.api_key_env.trim(),
  });
}
</script>

<template>
  <div class="agent-dialog-backdrop" role="dialog" aria-modal="true" aria-label="添加开发团队成员">
    <section class="agent-dialog card">
      <header class="dialog-head">
        <div>
          <h2>添加开发团队成员</h2>
          <p class="field-hint">从角色模板选一种，再绑定本项目的执行 Agent；默认 PM Leader 不在这里重复添加。</p>
        </div>
        <button class="dialog-close" type="button" title="关闭弹窗" @click="$emit('close')">×</button>
      </header>

      <form class="dialog-form" @submit.prevent="add">
        <label class="field">
          <span>角色类型 *</span>
          <select v-model="form.role_code">
            <option value="">选择开发角色</option>
            <option v-for="item in availableRoles" :key="item.code" :value="item.code">{{ item.name }}</option>
          </select>
          <small class="field-hint">角色模板决定职责、Skills 与 Tools；已在列表中的角色不会重复出现。</small>
        </label>

        <label class="field">
          <span>员工名称（选填）</span>
          <input v-model="form.employee_name" placeholder="例如：测试负责人小周（可留空用模板名）" />
          <small class="field-hint">展示在团队列表与 Chat 选择器中；代号由项目标识自动生成。</small>
        </label>

        <label class="field">
          <span>绑定用户 *</span>
          <select v-model="form.bound_account_id">
            <option :value="props.account?.id ?? null">{{ props.account ? `${props.account.nickname}（项目 owner）` : '当前登录账号' }}</option>
          </select>
          <small class="field-hint">MVP 只允许绑定项目 owner；多人账号绑定后续开放。</small>
        </label>

        <label class="field">
          <span>模型配置（选填）</span>
          <select v-model="form.model_profile_id">
            <option :value="null">沿用项目默认模型</option>
            <option v-for="item in models" :key="item.id" :value="item.id">{{ item.name }} · {{ item.model_id }}</option>
          </select>
          <small class="field-hint">选“沿用项目默认模型”即可；Provision 时复用 Hermes 主模型配置。</small>
        </label>

        <label class="field">
          <span>API密钥变量名（选填）</span>
          <input v-model="form.api_key_env" placeholder="例如：DEEPSEEK_API_KEY（可留空）" />
          <small class="field-hint">只填环境变量名，不在这里填写密钥值。</small>
        </label>

        <label class="field">
          <span>成员职责补充</span>
          <textarea v-model="form.soul_md" rows="3" placeholder="例如：负责单元测试与E2E验证；失败回开发修复，不伪造通过结果。"></textarea>
          <small class="field-hint">选填；会写入该成员的职责说明与项目成员设置。</small>
        </label>

        <p v-if="localError" class="form-error">{{ localError }}</p>
        <footer class="dialog-foot">
          <button class="btn cancel-btn" type="button" @click="$emit('close')">取消</button>
          <button class="btn btn-primary" type="submit">加入团队列表</button>
        </footer>
      </form>
    </section>
  </div>
</template>

<style scoped>
.agent-dialog-backdrop {
  position: fixed;
  inset: 0;
  z-index: 30;
  display: grid;
  place-items: center;
  padding: clamp(.75rem, 2vw, 1.25rem);
  background: rgba(16, 18, 22, .62);
}

.agent-dialog {
  width: min(34rem, calc(100vw - 1.5rem));
  max-height: calc(100svh - 2rem);
  overflow-y: auto;
  padding: clamp(1rem, 2vw, 1.35rem);
}

.dialog-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: .75rem;
}

.dialog-head h2 {
  margin-bottom: .45rem;
}

.dialog-close {
  min-width: 2.5rem;
  min-height: 44px;
  border: 1px solid var(--line);
  border-radius: .55rem;
  background: transparent;
  color: var(--muted);
}

.dialog-form {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: clamp(.75rem, 1.8vw, .95rem);
}

.dialog-foot {
  display: flex;
  justify-content: flex-end;
  gap: clamp(.65rem, 1.6vw, .85rem);
  margin-top: clamp(.55rem, 1.3vw, .8rem);
}

.cancel-btn {
  min-height: 44px;
  padding-inline: .9rem;
  border: 1px solid var(--line);
  background: transparent;
  color: var(--ink);
}

@media (max-width: 479px) {
  .dialog-foot {
    flex-direction: column-reverse;
  }

  .dialog-foot > button {
    width: 100%;
  }
}
</style>
