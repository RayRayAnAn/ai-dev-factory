import { defineStore } from 'pinia';
import { computed, ref } from 'vue';
import { fetchJson } from '../api.ts';
import type {
  Document,
  ExecutionConfig,
  Feature,
  Health,
  Project,
  Projection,
} from '../types.ts';

export type ToastTone = 'success' | 'error' | 'info';
interface Toast {
  id: number;
  message: string;
  tone: ToastTone;
}

export const useAppStore = defineStore('app', () => {
  const health = ref<Health | null>(null);
  const projects = ref<Project[]>([]);
  const docs = ref<Document[]>([]);
  const features = ref<Feature[]>([]);
  const projection = ref<Projection | null>(null);
  const executionConfig = ref<ExecutionConfig | null>(null);

  const loadingHealth = ref(false);
  const loadingProjects = ref(false);
  const loadingDocs = ref(false);
  const loadingFeatures = ref(false);
  const refreshingAll = ref(false);

  const toasts = ref<Toast[]>([]);
  const errorMessage = ref('');
  let toastSeq = 0;

  function notify(message: string, tone: ToastTone = 'info') {
    const id = ++toastSeq;
    toasts.value.push({ id, message, tone });
    window.setTimeout(() => {
      toasts.value = toasts.value.filter((item) => item.id !== id);
    }, 4200);
  }

  function dismissToast(id: number) {
    toasts.value = toasts.value.filter((item) => item.id !== id);
  }

  function dismissError() {
    errorMessage.value = '';
  }

  const counts = computed(() => ({
    projects: projects.value.length,
    docs: docs.value.length,
    features: features.value.filter((item) => item.status !== '开发中').length,
    inDevelopment: features.value.filter((item) => item.status === '开发中').length,
  }));

  async function loadHealth(): Promise<boolean> {
    loadingHealth.value = true;
    try {
      health.value = await fetchJson<Health>('/api/health');
      return true;
    } catch {
      health.value = null;
      return false;
    } finally {
      loadingHealth.value = false;
    }
  }

  async function loadProjects(quiet = false): Promise<boolean> {
    loadingProjects.value = true;
    try {
      projects.value = await fetchJson<Project[]>('/api/projects');
      return true;
    } catch (err) {
      if (!quiet) notify(`项目列表刷新失败：${(err as Error).message}`, 'error');
      return false;
    } finally {
      loadingProjects.value = false;
    }
  }

  async function loadDocs(quiet = false): Promise<boolean> {
    loadingDocs.value = true;
    try {
      docs.value = await fetchJson<Document[]>('/api/docs');
      return true;
    } catch (err) {
      if (!quiet) notify(`文档列表刷新失败：${(err as Error).message}`, 'error');
      return false;
    } finally {
      loadingDocs.value = false;
    }
  }

  async function loadFeatures(quiet = false): Promise<boolean> {
    loadingFeatures.value = true;
    try {
      features.value = await fetchJson<Feature[]>('/api/features');
      return true;
    } catch (err) {
      if (!quiet) notify(`Feature列表刷新失败：${(err as Error).message}`, 'error');
      return false;
    } finally {
      loadingFeatures.value = false;
    }
  }

  async function loadProjection(quiet = false, project?: string): Promise<boolean> {
    try {
      const query = project ? `?project=${encodeURIComponent(project)}` : '';
      projection.value = await fetchJson<Projection>(`/api/cards/projection${query}`);
      return true;
    } catch (err) {
      if (!quiet) notify(`Board投影刷新失败：${(err as Error).message}`, 'error');
      return false;
    }
  }

  async function loadExecutionConfig(): Promise<boolean> {
    try {
      executionConfig.value = await fetchJson<ExecutionConfig>('/api/execution/config');
      return true;
    } catch (err) {
      notify(`执行配置读取失败：${(err as Error).message}`, 'error');
      return false;
    }
  }

  async function refreshAll() {
    refreshingAll.value = true;
    errorMessage.value = '';
    try {
      const results = await Promise.all([
        loadHealth(),
        loadProjects(true),
        loadDocs(true),
        loadFeatures(true),
      ]);
      if (results.some((ok) => !ok)) {
        errorMessage.value = '部分数据刷新失败；已保留上一次成功读取的数据。';
        notify('部分数据刷新失败，旧数据保持不变', 'error');
      }
    } finally {
      refreshingAll.value = false;
    }
  }

  return {
    health,
    projects,
    docs,
    features,
    projection,
    executionConfig,
    loadingHealth,
    loadingProjects,
    loadingDocs,
    loadingFeatures,
    refreshingAll,
    counts,
    toasts,
    errorMessage,
    notify,
    dismissToast,
    dismissError,
    loadHealth,
    loadProjects,
    loadDocs,
    loadFeatures,
    loadProjection,
    loadExecutionConfig,
    refreshAll,
  };
});
