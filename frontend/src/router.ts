import { createRouter, createWebHashHistory } from 'vue-router';
import { ApiError, fetchJson } from './api.ts';
import type { AccountSessionResponse, Project } from './types.ts';
import DashboardView from './views/DashboardView.vue';
import ProjectsView from './views/ProjectsView.vue';
import ProjectIdeView from './views/ProjectIdeView.vue';
import ProjectDevWorkbenchView from './views/ProjectDevWorkbenchView.vue';
import DocsView from './views/DocsView.vue';
import FeaturesView from './views/FeaturesView.vue';
import BoardView from './views/BoardView.vue';
import ExecutionView from './views/ExecutionView.vue';
import AgentsView from './views/AgentsView.vue';
import AccountView from './views/AccountView.vue';
import RoleTemplatesView from './views/RoleTemplatesView.vue';
import SettingsView from './views/SettingsView.vue';

const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', redirect: '/dashboard' },
    { path: '/dashboard', component: DashboardView, meta: { label: '总览' } },
    { path: '/projects', component: ProjectsView, meta: { label: '项目' } },
    { path: '/projects/:id', component: ProjectDevWorkbenchView, props: true, meta: { label: '项目开发页' } },
    { path: '/projects/:id/ide', component: ProjectIdeView, props: true, meta: { label: '高级项目工作区' } },
    { path: '/docs', component: DocsView, meta: { label: '文档' } },
    { path: '/features', component: FeaturesView, meta: { label: 'Feature' } },
    { path: '/board', component: BoardView, meta: { label: '看板' } },
    { path: '/execution', component: ExecutionView, meta: { label: '执行通道' } },
    { path: '/agents', component: AgentsView, meta: { label: '智能体' } },
    { path: '/login', component: AccountView, meta: { label: '账号登录' } },
    { path: '/role-templates', component: RoleTemplatesView, meta: { label: '角色模板' } },
    { path: '/settings', component: SettingsView, meta: { label: '全部入口' } },
  ],
});

router.beforeEach(async (to) => {
  if (to.path === '/login') return true;
  try {
    const session = await fetchJson<AccountSessionResponse>('/api/accounts/me');
    if (!session.account) throw new ApiError('no_session', 401);
    const match = /^\/projects\/([^/]+)/.exec(to.path);
    if (match) {
      const projectId = Number.parseInt(match[1], 10);
      if (!Number.isInteger(projectId) || projectId < 1) {
        return { path: '/projects' };
      }
      const project = await fetchJson<Project>(`/api/projects/${projectId}`);
      if (!project?.id) return { path: '/projects' };
    }
    return true;
  } catch (err) {
    if (err instanceof ApiError && err.statusCode === 404) {
      return { path: '/projects' };
    }
    // no session cookie or project read failure: authentication entry owns the redirect
  }
  return { path: '/login', query: { redirect: to.fullPath || '/dashboard' } };
});

export default router;
