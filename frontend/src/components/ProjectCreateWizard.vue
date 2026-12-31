<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue';
import AddTeamAgentDialog from './AddTeamAgentDialog.vue';
import { fetchJson } from '../api.ts';
import type {
  Account,
  AgentTemplateItem,
  Project,
  ProjectProvisionResponse,
} from '../types.ts';
import { useAppStore } from '../stores/app.ts';

interface RemoteBranchItem {
  name: string;
}

interface RemoteBranchesResponse {
  status: 'ok';
  remote_url?: string;
  count: number;
  items: RemoteBranchItem[];
}

interface ProjectTeamMemberInput {
  role_code: string;
  template_code: string;
  employee_name: string;
  leader_flag: boolean;
  bound_account_id?: number | null;
  model_profile_id?: number | null;
  soul_md?: string;
  api_key_env?: string;
}

interface FullProjectResponse extends Project {
  environment?: { status: string };
  team?: { count?: number; leader_code?: string | null };
}

const props = defineProps<{ account: Account | null }>();
const emit = defineEmits<{
  (event: 'created', project: Project): void;
  (event: 'close'): void;
}>();

const store = useAppStore();
type WizardStep = 1 | 2 | 3;
const step = ref<WizardStep>(1);
const templates = ref<AgentTemplateItem[]>([]);
const dialogOpen = ref(false);
const localError = ref('');
const branchLoading = ref(false);
const branchesLoaded = ref(false);
const remoteBranches = ref<string[]>([]);
const branchError = ref('');
const submitting = ref(false);

const info = reactive({
  name: '',
  slug: '',
  description: '',
  git_url: '',
  default_branch: '',
});

type TeamMember = {
  role_code: string;
  template_code: string;
  employee_name: string;
  leader_flag: boolean;
  bound_account_id?: number | null;
  model_profile_id?: number | null;
  soul_md?: string;
  api_key_env?: string;
};

const teamMembers = ref<TeamMember[]>([]);

function defaultLeader(): TeamMember {
  return {
    role_code: 'product-manager',
    template_code: 'product-manager',
    employee_name: '项目经理 Agent',
    leader_flag: true,
    bound_account_id: props.account?.id ?? null,
    model_profile_id: null,
    soul_md: '',
    api_key_env: '',
  };
}

const environment = reactive({
  constraints_md: '',
  database_kind: 'sqlite',
  database_url: '',
  database_user: '',
  db_password_env: '',
  frontend_type: 'vue3',
  frontend_directory: '',
  frontend_stack: 'Vue3/Vite/Tailwind',
  frontend_port: '' as string | number,
  backend_type: 'fastapi',
  backend_directory: '',
  backend_jdk_version: '',
  backend_root_package: '',
  backend_runtime_context: '',
  backend_stack: 'FastAPI/Uvicorn/SQLite',
  backend_log_path: '',
  backend_port: '' as string | number,
});

const takenRoles = computed(() => teamMembers.value.map((member) => member.role_code));
const optionalCount = computed(() => Math.max(0, teamMembers.value.length - 1));

onMounted(async () => {
  teamMembers.value = [defaultLeader()];
  try {
    const body = await fetchJson<{ status: string; templates?: AgentTemplateItem[] }>('/api/agents/templates');
    templates.value = body.templates ?? [];
  } catch {
    templates.value = [];
  }
});

function roleLabel(code: string): string {
  return templates.value.find((item) => item.code === code)?.name ?? (
    code === 'product-manager' ? '项目经理 Agent' : '项目成员'
  );
}

function resetBranches() {
  remoteBranches.value = [];
  branchesLoaded.value = false;
  branchError.value = '';
  info.default_branch = '';
}

async function loadBranches() {
  localError.value = '';
  branchError.value = '';
  if (!info.git_url.trim()) {
    branchError.value = '请先填写 Git地址，再加载远端分支。';
    return;
  }
  branchLoading.value = true;
  try {
    const query = new URLSearchParams({ remote_url: info.git_url.trim() });
    const body = await fetchJson<RemoteBranchesResponse>(`/api/git/branches?${query.toString()}`);
    remoteBranches.value = body.items.map((item) => item.name);
    branchesLoaded.value = remoteBranches.value.length > 0;
    info.default_branch = remoteBranches.value.includes('main')
      ? 'main'
      : (remoteBranches.value[0] ?? '');
    if (!remoteBranches.value.length) branchError.value = '远端没有可加载分支；请核对Git地址或权限。';
  } catch (err) {
    remoteBranches.value = [];
    branchesLoaded.value = false;
    branchError.value = `分支加载失败：${(err as Error).message}`;
  } finally {
    branchLoading.value = false;
  }
}

function validateInfo(): boolean {
  if (!info.name.trim() || !info.slug.trim()) {
    localError.value = '项目名称与项目标识必填。';
    return false;
  }
  if (!info.git_url.trim()) {
    localError.value = 'Git地址必填；先加载远端分支。';
    return false;
  }
  if (!branchesLoaded.value || !remoteBranches.value.length) {
    localError.value = '请先点击刷新加载真实远端分支；不允许伪造默认分支。';
    return false;
  }
  if (!info.default_branch.trim()) {
    localError.value = '默认分支必填，需从已加载分支中选择。';
    return false;
  }
  return true;
}

function nextFromInfo() {
  if (!validateInfo()) return;
  step.value = 2;
}

function addMember(member: Omit<TeamMember, 'leader_flag'> & { leader_flag?: boolean }) {
  localError.value = '';
  if (takenRoles.value.includes(member.role_code)) {
    localError.value = `角色「${roleLabel(member.role_code)}」已在团队列表中。`;
    return;
  }
  teamMembers.value.push({
    ...member,
    leader_flag: false,
    bound_account_id: member.bound_account_id ?? props.account?.id ?? null,
  });
  dialogOpen.value = false;
}

function removeMember(index: number) {
  const member = teamMembers.value[index];
  if (!member || member.leader_flag) return;
  teamMembers.value.splice(index, 1);
}

function nextFromTeam() {
  localError.value = '';
  const leaders = teamMembers.value.filter((member) => member.leader_flag);
  if (leaders.length !== 1 || leaders[0]?.role_code !== 'product-manager') {
    localError.value = '团队列表必须保留一个默认 PM Leader（项目经理 Agent）。';
    return;
  }
  step.value = 3;
}

function portValue(raw: string | number): number {
  return Number.parseInt(String(raw), 10);
}

function validateEnvironment(): boolean {
  localError.value = '';
  const frontPort = portValue(environment.frontend_port);
  const backPort = portValue(environment.backend_port);
  if (!Number.isInteger(frontPort) || frontPort < 1 || frontPort > 65535) {
    localError.value = '前端端口必填，范围 1–65535。';
    return false;
  }
  if (!Number.isInteger(backPort) || backPort < 1 || backPort > 65535) {
    localError.value = '后端端口必填，范围 1–65535。';
    return false;
  }
  if (!environment.frontend_stack.trim() || !environment.backend_stack.trim()) {
    localError.value = '前端/后端技术栈必填。';
    return false;
  }
  return true;
}

async function createProject() {
  if (!validateInfo()) { step.value = 1; return; }
  const leaders = teamMembers.value.filter((member) => member.leader_flag);
  if (leaders.length !== 1 || leaders[0]?.role_code !== 'product-manager') {
    step.value = 2;
    localError.value = '团队列表必须保留一个默认 PM Leader。';
    return;
  }
  if (!validateEnvironment()) return;

  submitting.value = true;
  localError.value = '';
  try {
    const payload = {
      name: info.name.trim(),
      slug: info.slug.trim().toLowerCase(),
      description: info.description.trim() || null,
      git_url: info.git_url.trim(),
      default_branch: info.default_branch,
      environment: {
        constraints_md: environment.constraints_md.trim(),
        database_kind: environment.database_kind || null,
        database_url: environment.database_url.trim() || null,
        database_user: environment.database_user.trim() || null,
        db_password_env: environment.db_password_env.trim() || null,
        frontend_type: environment.frontend_type,
        frontend_directory: environment.frontend_directory.trim() || null,
        frontend_stack: environment.frontend_stack.trim(),
        frontend_port: portValue(environment.frontend_port),
        backend_type: environment.backend_type,
        backend_directory: environment.backend_directory.trim() || null,
        backend_jdk_version: environment.backend_type === 'java'
          ? (environment.backend_jdk_version.trim() || null) : null,
        backend_root_package: environment.backend_type === 'java'
          ? (environment.backend_root_package.trim() || null) : null,
        backend_runtime_context: environment.backend_type === 'java'
          ? (environment.backend_runtime_context.trim() || null) : null,
        backend_stack: environment.backend_stack.trim(),
        backend_log_path: environment.backend_log_path.trim() || null,
        backend_port: portValue(environment.backend_port),
      },
      team_members: teamMembers.value.map((member) => ({
        role_code: member.role_code,
        template_code: member.template_code,
        employee_name: member.employee_name.trim(),
        leader_flag: member.leader_flag,
        bound_account_id: member.bound_account_id ?? props.account?.id ?? null,
        model_profile_id: member.model_profile_id ?? null,
        soul_md: (member.soul_md ?? '').trim(),
        api_key_env: (member.api_key_env ?? '').trim() || null,
      })),
    };
    const created = await fetchJson<FullProjectResponse>('/api/projects/full', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    store.notify(`项目「${created.name}」已创建 · 团队 ${teamMembers.value.length}人`, 'success');

    try {
      const provision = await fetchJson<ProjectProvisionResponse>(
        `/api/projects/${created.id}/provision-profiles`,
        { method: 'POST' },
      );
      if (provision.counts.failed > 0) {
        store.notify(`项目已创建；Profile provision failed=${provision.counts.failed}，Chat未伪造可用`, 'error');
      } else {
        store.notify(`已真实创建 ${provision.counts.created}/${provision.counts.agents} 个 Hermes profiles`, 'success');
      }
    } catch (err) {
      store.notify(`项目已创建，但真实 Profile 未完成：${(err as Error).message}`, 'error');
    }

    emit('created', created);
  } catch (err) {
    localError.value = `项目创建失败：${(err as Error).message}`;
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <section class="project-wizard card">
    <header class="wizard-head">
      <div>
        <h2>新建项目</h2>
        <p class="field-hint">先完成项目信息、默认PM Leader团队与环境配置，再真实创建项目与 Hermes profiles。</p>
      </div>
      <button class="wizard-close" type="button" title="收起新建项目" @click="$emit('close')">×</button>
    </header>

    <ol class="wizard-steps" aria-label="创建项目步骤">
      <li :class="{ active: step === 1, done: step > 1 }">
        <span>1</span><strong>填写项目信息</strong>
      </li>
      <li :class="{ active: step === 2, done: step > 2 }">
        <span>2</span><strong>配置开发团队</strong>
      </li>
      <li :class="{ active: step === 3 }">
        <span>3</span><strong>设置项目环境</strong>
      </li>
    </ol>

    <form class="wizard-body" @submit.prevent="createProject">
      <template v-if="step === 1">
        <div class="wizard-grid">
          <label class="field"><span>项目名称 *</span><input v-model="info.name" placeholder="例如：合租短剧产品开发项目" /><small class="field-hint">团队看到和引用的项目名称。</small></label>
          <label class="field"><span>项目标识 *</span><input v-model="info.slug" placeholder="例如：roommate-drama-app-20261231" /><small class="field-hint">小写字母、数字与连字符；用于项目目录和看板标识。</small></label>
          <label class="field wizard-wide"><span>项目简介</span><textarea v-model="info.description" rows="2" placeholder="例如：面向本地生活场景的小程序，含账号、项目与交付闭环。"></textarea><small class="field-hint">选填；会进入右侧项目简介与技术架构摘要。</small></label>
          <label class="field wizard-wide"><span>Git地址 *</span><input v-model="info.git_url" placeholder="例如：ssh://git@ssh.github.com:443/RayRayAnAn/ai-dev-factory.git" @input="resetBranches" /><small class="field-hint">填写项目远程仓库；私库用SSH或令牌环境变量，不把密码写进地址。</small></label>
          <div class="field branch-field wizard-wide">
            <span>默认分支 *</span>
            <div class="branch-row">
              <select v-model="info.default_branch" :disabled="!branchesLoaded || !remoteBranches.length">
                <option value="">请先填写Git地址以加载分支</option>
                <option v-for="name in remoteBranches" :key="name" :value="name">{{ name }}</option>
              </select>
              <button class="btn btn-ghost branch-refresh" type="button" :disabled="branchLoading || !info.git_url.trim()" title="从远端重新加载分支" @click="loadBranches">
                {{ branchLoading ? '加载中…' : '刷新分支' }}
              </button>
            </div>
            <small class="field-hint">由真实 `git ls-remote --heads` 读取；失败不伪造分支列表。</small>
            <p v-if="branchError" class="form-error">{{ branchError }}</p>
          </div>
        </div>

        <footer class="wizard-foot">
          <span class="step-note">第 1 / 3 步 · Git地址与分支必填</span>
          <button class="btn btn-primary" type="button" @click="nextFromInfo">下一步：开发团队 →</button>
        </footer>
      </template>

      <template v-else-if="step === 2">
        <header class="team-head">
          <div>
            <h3>开发团队</h3>
            <p class="field-hint">默认一个项目经理 Agent（PM Leader）；其他角色可选，点按钮在弹窗选模板后加入。</p>
          </div>
          <button class="btn btn-ghost team-add" type="button" @click="dialogOpen = true">＋ 添加团队成员</button>
        </header>

        <div class="team-roster">
          <article v-for="(member, index) in teamMembers" :key="`${member.role_code}-${index}`"
                   class="team-row card" :class="{ 'leader-row': member.leader_flag }">
            <span class="team-avatar">{{ roleLabel(member.role_code).slice(0, 2) }}</span>
            <div class="team-main">
              <strong>{{ member.employee_name || roleLabel(member.role_code) }}</strong>
              <small>{{ roleLabel(member.role_code) }}<template v-if="member.model_profile_id"> · 指定模型</template></small>
            </div>
            <span class="pill-badge" :class="member.leader_flag ? 'badge-ok' : 'badge-neutral'">
              {{ member.leader_flag ? '默认PM Leader · 必留' : '可选成员' }}
            </span>
            <button v-if="!member.leader_flag" class="team-remove" type="button"
                    title="从团队列表移除（尚未创建）" @click="removeMember(index)">×</button>
          </article>
        </div>

        <p class="team-summary">默认 PM Leader 1人 · 可选成员 {{ optionalCount }}人；创建项目时一起生成真实 AgentProfile。</p>
        <footer class="wizard-foot">
          <button class="btn btn-ghost" type="button" @click="step = 1">← 返回项目信息</button>
          <span class="step-note">第 2 / 3 步 · 默认PM Leader必须保留</span>
          <button class="btn btn-primary" type="button" @click="nextFromTeam">下一步：环境配置 →</button>
        </footer>

        <AddTeamAgentDialog
          v-if="dialogOpen"
          :templates="templates"
          :account="props.account"
          :taken-roles="takenRoles"
          @add="addMember"
          @close="dialogOpen = false"
        />
      </template>

      <template v-else>
        <header class="env-head">
          <div>
            <h3>项目环境</h3>
            <p class="field-hint">保存数据库、前端与后端运行配置；右下项目页将显示真实地址/端口与探测状态。</p>
          </div>
        </header>

        <div class="env-groups">
          <section class="card env-card">
            <header><h4>数据库与约束</h4></header>
            <div class="wizard-grid">
              <label class="field"><span>数据库类型</span><select v-model="environment.database_kind"><option value="sqlite">SQLite</option><option value="postgres">PostgreSQL</option><option value="mysql">MySQL</option></select><small class="field-hint">项目运行数据库类型。</small></label>
              <label class="field"><span>数据库地址</span><input v-model="environment.database_url" placeholder="例如：127.0.0.1:5432/appdb（不含密码）" /><small class="field-hint">只填 host/db；不要写密码。</small></label>
              <label class="field"><span>数据库用户名</span><input v-model="environment.database_user" placeholder="例如：appuser（可留空）" /><small class="field-hint">选填。</small></label>
              <label class="field"><span>密码环境变量名</span><input v-model="environment.db_password_env" placeholder="例如：APP_DB_PASSWORD_ENV（可留空）" /><small class="field-hint">只存变量名，不存明文密钥。</small></label>
              <label class="field wizard-wide"><span>其他约束</span><textarea v-model="environment.constraints_md" rows="2" placeholder="例如：只允许内网访问；测试失败不自动合并。"></textarea><small class="field-hint">选填；项目运行与交付约束。</small></label>
            </div>
          </section>

          <section class="card env-card">
            <header><h4>前端环境</h4></header>
            <div class="wizard-grid">
              <label class="field"><span>前端类型</span><select v-model="environment.frontend_type"><option value="vue3">Vue3</option><option value="react">React</option></select><small class="field-hint">当前AI工厂默认 Vue3。</small></label>
              <label class="field"><span>前端目录</span><input v-model="environment.frontend_directory" placeholder="例如：frontend/src（可留空）" /><small class="field-hint">项目代码内的前端目录。</small></label>
              <label class="field"><span>技术栈</span><input v-model="environment.frontend_stack" placeholder="例如：Vue3/Vite/Tailwind" /><small class="field-hint">前端框架与构建链。</small></label>
              <label class="field"><span>前端端口 *</span><input v-model.number="environment.frontend_port" type="number" min="1" max="65535" placeholder="例如：9698" /><small class="field-hint">本地前端服务端口，1–65535。</small></label>
            </div>
          </section>

          <section class="card env-card">
            <header><h4>后端环境</h4></header>
            <div class="wizard-grid">
              <label class="field"><span>后端类型</span><select v-model="environment.backend_type"><option value="fastapi">FastAPI</option><option value="java">Java / Spring Boot</option></select><small class="field-hint">当前AI工厂默认 FastAPI。</small></label>
              <label class="field"><span>后端目录</span><input v-model="environment.backend_directory" placeholder="例如：backend/app（可留空）" /><small class="field-hint">项目代码内的后端目录。</small></label>
              <label class="field"><span>技术栈</span><input v-model="environment.backend_stack" placeholder="例如：FastAPI/Uvicorn/SQLite" /><small class="field-hint">后端框架与运行链。</small></label>
              <label v-if="environment.backend_type === 'java'" class="field"><span>JDK版本</span><input v-model="environment.backend_jdk_version" placeholder="例如：17" /><small class="field-hint">仅 Java 后端需要。</small></label>
              <label v-if="environment.backend_type === 'java'" class="field"><span>根包名</span><input v-model="environment.backend_root_package" placeholder="例如：com.example.app" /><small class="field-hint">仅 Java 后端需要。</small></label>
              <label v-if="environment.backend_type === 'java'" class="field"><span>运行上下文</span><input v-model="environment.backend_runtime_context" placeholder="例如：/api/v1（可留空）" /><small class="field-hint">仅 Java 后端需要。</small></label>
              <label class="field"><span>日志路径</span><input v-model="environment.backend_log_path" placeholder="例如：logs/app.log（可留空）" /><small class="field-hint">运行日志位置。</small></label>
              <label class="field"><span>后端端口 *</span><input v-model.number="environment.backend_port" type="number" min="1" max="65535" placeholder="例如：10241" /><small class="field-hint">本地后端服务端口，1–65535。</small></label>
            </div>
          </section>
        </div>

        <p v-if="localError" class="form-error">{{ localError }}</p>
        <footer class="wizard-foot">
          <button class="btn btn-ghost" type="button" :disabled="submitting" @click="step = 2">← 返回开发团队</button>
          <span class="step-note">第 3 / 3 步 · 环境必填后才可创建</span>
          <button class="btn btn-primary" type="submit" :disabled="submitting">
            {{ submitting ? '创建项目与 profiles…' : '创建项目 →' }}
          </button>
        </footer>
      </template>

      <p v-if="step !== 3 && localError" class="form-error">{{ localError }}</p>
    </form>
  </section>
</template>

<style scoped>
.project-wizard {
  width: 100%;
  min-width: 0;
  padding: clamp(1rem, 2vw, 1.35rem);
}

.wizard-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: .8rem;
}

.wizard-head h2 {
  margin-bottom: .35rem;
}

.wizard-close {
  min-width: 2.5rem;
  min-height: 44px;
  border: 1px solid var(--line);
  border-radius: .55rem;
  background: transparent;
  color: var(--muted);
}

.wizard-steps {
  display: grid;
  gap: .65rem;
  margin: clamp(.8rem, 2vw, 1.05rem) 0;
  padding: clamp(.55rem, 1.4vw, .8rem);
  border: 1px solid var(--line);
  border-radius: .75rem;
  list-style: none;
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.wizard-steps li {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: .42rem;
  color: var(--muted);
}

.wizard-steps li > span {
  display: inline-grid;
  width: 1.6rem;
  height: 1.9rem;
  place-items: center;
  border-radius: .5rem;
  background: rgba(162, 79, 32, .12);
}

.wizard-steps li.active {
  color: var(--ink);
}

.wizard-steps li.active > span,
.wizard-steps li.done > span {
  background: var(--accent-wash);
}

.wizard-steps li.done > span {
  color: var(--accent-strong);
}

.wizard-steps li strong {
  font-size: clamp(.72rem, 1.7vw, .85rem);
}

.wizard-body {
  display: flex;
  min-width: 0;
  flex-direction: column;
}

.wizard-grid {
  display: grid;
  gap: clamp(.72rem, 1.8vw, .95rem);
}

.branch-field > span {
  display: block;
  margin-bottom: .42rem;
}

.branch-row {
  display: flex;
  gap: clamp(.75rem, 1.6vw, .9rem);
  align-items: stretch;
}

.branch-row > select {
  flex: 1 1 auto;
  min-width: 0;
}

.branch-refresh {
  white-space: nowrap;
}

.wizard-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: clamp(.95rem, 2vw, 1.15rem);
  margin-top: clamp(.85rem, 2vw, 1.25rem);
}

.step-note {
  color: var(--muted);
  font-size: clamp(.7rem, 1.8vw, .82rem);
}

.wizard-foot > button {
  min-height: 44px;
}

.team-head,
.env-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: clamp(.85rem, 1.8vw, 1.05rem);
}

.team-head h3,
.env-head h3 {
  margin-bottom: .35rem;
}

.team-add {
  white-space: nowrap;
}

.team-roster {
  display: grid;
  gap: .55rem;
  margin-top: clamp(.65rem, 1.6vw, .9rem);
}

.team-row {
  display: grid;
  min-width: 0;
  align-items: center;
  gap: clamp(.65rem, 1.4vw, .85rem);
  padding: clamp(.62rem, 1.5vw, .82rem);
  grid-template-columns: auto minmax(0, 1fr) auto auto;
}

.leader-row {
  border-color: var(--accent-wash);
}

.team-avatar {
  display: inline-grid;
  width: 2rem;
  height: 1.5rem;
  place-items: center;
  border-radius: .45rem;
  background: var(--accent-wash);
  color: var(--ink);
}

.team-main {
  min-width: 0;
}

.team-main strong,
.team-main small {
  display: block;
}

.team-remove {
  min-width: 2rem;
  min-height: 32px;
  border-radius: .4rem;
  border: 1px solid var(--line);
  background: transparent;
}

.team-summary {
  margin-top: clamp(.5rem, 1.3vw, .7rem);
  color: var(--muted);
}

.env-groups {
  display: grid;
  gap: clamp(.75rem, 1.8vw, .95rem);
}

.env-card {
  padding: clamp(.75rem, 1.8vw, .95rem);
}

.env-card > header {
  margin-bottom: clamp(.5rem, 1.2vw, .65rem);
}

@media (min-width: 768px) {
  .wizard-grid,
  .env-groups {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .wizard-wide {
    grid-column: span 2;
  }
}

@media (max-width: 479px) {
  .wizard-steps strong {
    white-space: normal;
  }

  .team-head,
  .env-head,
  .wizard-foot {
    flex-direction: column;
    align-items: stretch;
  }

  .team-row {
    grid-template-columns: auto minmax(0, 1fr) auto;
  }

  .team-row > .pill-badge {
    grid-column: span 2;
    justify-self: start;
  }

  .team-row > .team-remove {
    grid-column: auto / span 1;
  }

  .branch-row {
    flex-direction: column;
  }
}

@media (min-width: 768px) {
  .project-wizard {
    max-height: calc(100svh - 15.25rem);
    overflow-y: auto;
  }

  .wizard-foot {
    position: sticky;
    bottom: 0;
    z-index: 2;
    padding-block: clamp(.65rem, 1.4vw, .8rem);
    background: var(--surface-2);
  }
}
</style>
