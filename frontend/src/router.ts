import { createRouter, createWebHashHistory } from 'vue-router';
import DashboardView from './views/DashboardView.vue';
import ProjectsView from './views/ProjectsView.vue';
import ProjectDetailView from './views/ProjectDetailView.vue';
import DocsView from './views/DocsView.vue';
import FeaturesView from './views/FeaturesView.vue';
import BoardView from './views/BoardView.vue';
import ExecutionView from './views/ExecutionView.vue';
import AgentsView from './views/AgentsView.vue';

const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', redirect: '/dashboard' },
    { path: '/dashboard', component: DashboardView, meta: { label: '总览' } },
    { path: '/projects', component: ProjectsView, meta: { label: '项目' } },
    { path: '/projects/:id', component: ProjectDetailView, props: true, meta: { label: '项目详情' } },
    { path: '/docs', component: DocsView, meta: { label: '文档' } },
    { path: '/features', component: FeaturesView, meta: { label: 'Feature' } },
    { path: '/board', component: BoardView, meta: { label: '看板' } },
    { path: '/execution', component: ExecutionView, meta: { label: '执行' } },
    { path: '/agents', component: AgentsView, meta: { label: '智能体' } },
  ],
});

export default router;
