const { createApp } = Vue;

const NAV_ITEMS = [
  {
    key: 'dashboard', label: '总览', mobileLabel: '总览',
    icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10"/><path d="M9 20v-6h6v6"/></svg>',
  },
  {
    key: 'projects', label: '项目', mobileLabel: '项目',
    icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 7h5l2 2h11v10H3z"/><path d="M8 13h8"/></svg>',
  },
  {
    key: 'docs', label: '文档', mobileLabel: '文档',
    icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M6 3h9l4 4v14H6z"/><path d="M15 7V3m0 0v4h-4"/><path d="M9 12h6M9 16h5"/></svg>',
  },
  {
    key: 'features', label: 'Feature', mobileLabel: '特性',
    icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 3l2.6 5.4L20 11l-5.4 2.6L12 19l-2.6-5.4L3 11l5.4-2.6z"/></svg>',
  },
  {
    key: 'cards', label: 'Kanban', mobileLabel: '看板',
    icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 8v10"/><path d="M15 8v6"/></svg>',
  },
  {
    key: 'board', label: 'Board投影', mobileLabel: '投影',
    icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 9h3v6H7zM11 12h3v4h-3zM15 8h3v7h-3"/></svg>',
  },
];

createApp({
  data() {
    return {
      view: 'dashboard',
      loading: false,
      error: '',
      loadedOnce: false,
      health: { status: '', version: '0.1', db_healthy: null },
      toasts: [],
      projects: [],
      docs: [],
      features: [],
      cards: { status: 'adapter_unavailable', board: 'default', items: [], reason: '' },
      projection: {
        status: 'adapter_unavailable',
        board: 'default',
        groups: { needs_you: [], working: [], idle: [], resolved: [] },
        counts: { total: 0, needs_you: 0, working: 0, idle: 0, resolved: 0 },
        status_counts: {},
        reason: '',
      },
      projectionGroups: [
        { key: 'needs_you', label: '需要你' },
        { key: 'working', label: '进行中' },
        { key: 'idle', label: '待派发/未领取' },
        { key: 'resolved', label: '已完成' },
      ],
      executionConfig: {
        default_backend: 'hermes',
        allowed_backends: [],
        openhands: { enabled_for_execution: false, url: 'http://127.0.0.1:18000', version_pin: '1.73.1' },
      },
      stages: Array.from({ length: 9 }, (_, i) => String(i).padStart(2, '0')),
      featureStatuses: ['待审查', '待派发', '开发中'],
      formsOpen: { projects: false, docs: false, features: false },
      projectForm: { name: '', slug: '', workspace_root: '' },
      docForm: { project_id: '', stage: '00', title: '', owner: '' },
      featureForm: { project_id: '', title: '', module: '', priority: 'M' },
      navItems: NAV_ITEMS,
    };
  },
  computed: {
    healthLabel() {
      if (this.loading) return '同步中';
      const h = this.health;
      if (!h || !h.status) return '未连接';
      if (h.status !== 'ok') return '服务异常';
      return h.db_healthy ? '运行正常' : '数据库异常';
    },
    healthBadgeClass() {
      if (this.loading) return 'badge-neutral';
      const h = this.health;
      if (!h || !h.status) return 'badge-neutral';
      if (h.status !== 'ok') return 'badge-danger';
      return h.db_healthy ? 'badge-success' : 'badge-warning';
    },
  },
  methods: {
    async fetchJSON(url, options) {
      const response = await fetch(url, options);
      if (!response.ok) {
        let detail = '请求失败';
        try {
          const body = await response.json();
          detail = body.detail || detail;
        } catch (_) {}
        const requestError = new Error(detail);
        requestError.statusCode = response.status;
        throw requestError;
      }
      return response.json();
    },

    notify(kind, text) {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
      this.toasts.push({ id, kind, text });
      if (this.toasts.length > 3) this.toasts.shift();
      setTimeout(() => {
        this.toasts = this.toasts.filter((t) => t.id !== id);
      }, 4200);
    },

    badgeClass(status) {
      const map = {
        connected_empty: 'badge-neutral',
        adapter_unavailable: 'badge-warning',
        draft: 'badge-neutral',
        review: 'badge-warning',
        published: 'badge-success',
        待审查: 'badge-warning',
        待派发: 'badge-neutral',
        开发中: 'badge-success',
      };
      return map[status] || 'badge-neutral';
    },

    adapterLabel(status) {
      const map = {
        connected_empty: '已连接 · 暂无任务',
        adapter_unavailable: '适配器不可用',
      };
      return map[status] || status;
    },

    dismissError() {
      this.error = '';
    },

    toggleForm(name) {
      this.formsOpen[name] = !this.formsOpen[name];
    },

    setView(name) {
      this.view = name;
      this.formsOpen.projects = false;
      this.formsOpen.docs = false;
      this.formsOpen.features = false;
    },

    async refresh() {
      this.loading = true;

      const requests = [
        ['health', '/api/health'],
        ['projects', '/api/projects'],
        ['docs', '/api/docs'],
        ['features', '/api/features'],
        ['cards', '/api/cards'],
        ['projection', '/api/cards/projection'],
        ['executionConfig', '/api/execution/config'],
      ];

      try {
        const settled = await Promise.allSettled(
          requests.map(([, url]) => this.fetchJSON(url)),
        );
        const failures = [];
        settled.forEach((result, index) => {
          const [key] = requests[index];
          if (result.status === 'fulfilled') {
            this[key] = result.value;
          } else {
            failures.push(`${key}: ${result.reason.message}`);
          }
        });

        if (failures.length) {
          this.error = `部分数据刷新失败：${failures.join('；')}`;
          if (this.loadedOnce) this.notify('error', '刷新有异常，已保留上次数据');
        } else {
          this.error = '';
        }
      } catch (err) {
        this.error = err.message || String(err);
        this.notify('error', '刷新失败');
      } finally {
        this.loading = false;
        this.loadedOnce = true;
      }
    },

    async createProject() {
      if (this.loading) return;
      this.loading = true;
      const name = this.projectForm.name.trim();
      try {
        await this.fetchJSON('/api/projects', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ ...this.projectForm }),
        });
        this.projectForm = { name: '', slug: '', workspace_root: '' };
        await this.refresh();
        this.notify('success', `项目「${name}」已创建`);
      } catch (err) {
        this.error = err.message || String(err);
        this.notify('error', `项目创建失败：${err.message}`);
      } finally {
        this.loading = false;
      }
    },

    async createDoc() {
      if (this.loading) return;
      this.loading = true;
      const title = this.docForm.title.trim();
      try {
        await this.fetchJSON('/api/docs', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            ...this.docForm,
            project_id: Number(this.docForm.project_id),
            owner: this.docForm.owner || null,
          }),
        });
        this.docForm.title = '';
        this.docForm.owner = '';
        await this.refresh();
        this.notify('success', `文档「${title}」已登记`);
      } catch (err) {
        this.error = err.message || String(err);
        this.notify('error', `文档创建失败：${err.message}`);
      } finally {
        this.loading = false;
      }
    },

    async createFeature() {
      if (this.loading) return;
      this.loading = true;
      const title = this.featureForm.title.trim();
      try {
        await this.fetchJSON('/api/features', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            ...this.featureForm,
            project_id: Number(this.featureForm.project_id),
          }),
        });
        this.featureForm.title = '';
        await this.refresh();
        this.notify('success', `Feature「${title}」已登记`);
      } catch (err) {
        this.error = err.message || String(err);
        this.notify('error', `Feature 创建失败：${err.message}`);
      } finally {
        this.loading = false;
      }
    },

    async setFeatureStatus(id, status) {
      if (this.loading) return;
      this.loading = true;
      try {
        await this.fetchJSON(`/api/features/${id}/status`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ status }),
        });
        await this.refresh();
        this.notify('info', `Feature 状态更新为 ${status}`);
      } catch (err) {
        this.error = err.message || String(err);
        this.notify('error', `状态更新失败：${err.message}`);
      } finally {
        this.loading = false;
      }
    },
  },
  mounted() {
    this.refresh();
  },
}).mount('#app');
