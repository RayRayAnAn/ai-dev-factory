export interface Health {
  status: 'ok' | 'degraded';
  version: string;
  port: number;
  db_path: string;
  db_healthy: boolean;
}

export interface Project {
  id: number;
  name: string;
  slug: string;
  owner_account_id?: number | null;
  workspace_root: string;
  docs_root?: string | null;
  docs_independent_of_git?: boolean;
  repo_owner?: string | null;
  repo_name?: string | null;
  default_branch: string;
  board_slug?: string | null;
  created_at: string;
}

export interface Feature {
  id: number;
  project_id: number;
  title: string;
  module?: string | null;
  priority: string;
  status: '待审查' | '待派发' | '开发中';
  reviewed_by?: string | null;
  review_at?: string | null;
  created_at: string;
  updated_at: string;
}

export type DocStage = '00' | '01' | '02' | '03' | '04' | '05' | '06' | '07' | '08';
export type DocStatus = 'draft' | 'review' | 'published';

export interface Document {
  id: number;
  project_id: number;
  stage: DocStage;
  title: string;
  path?: string | null;
  version: number;
  status: DocStatus;
  owner?: string | null;
  content_md: string;
  created_at: string;
}

export interface ProjectionTask {
  id: string;
  title: string;
  assignee?: string | null;
  status: string;
  priority?: number | null;
  project_id?: string | null;
  branch_name?: string | null;
  workspace_kind?: string | null;
  block_kind?: string | null;
  consecutive_failures: number;
  claimed: boolean;
  parent_count: number;
  child_count: number;
}

export interface Projection {
  status: 'ok' | 'connected_empty' | 'adapter_unavailable' | 'schema_mismatch' | 'projection_error';
  board: string;
  groups: Record<'needs_you' | 'working' | 'idle' | 'resolved', ProjectionTask[]>;
  group_labels?: Record<string, string>;
  counts: Record<string, number>;
  status_counts: Record<string, number>;
  truncated?: boolean;
  reason?: string;
  generated_at: string;
}

export interface ExecutionConfig {
  default_backend: 'hermes' | 'openhands';
  allowed_backends: string[];
  openhands: {
    enabled_for_execution: boolean;
    url: string;
    version_pin: string;
    session_key_configured: boolean;
  };
}

export interface ExecutionSession {
  id: number;
  project_id: number;
  task_id?: string | null;
  backend_type: string;
  external_session_id?: string | null;
  agent_profile_code?: string | null;
  workspace_path?: string | null;
  status: string;
  started_at?: string | null;
  closed_at?: string | null;
  created_at: string;
}

export interface ExecutionEvent {
  id: number;
  session_id: number;
  seq: number;
  event_type: string;
  payload: Record<string, unknown>;
  artifact_ref?: string | null;
  created_at: string;
}

export interface WorkspaceEntry {
  name: string;
  path: string;
  type: 'dir' | 'file';
  size: number;
  modified_at: number;
}

export interface WorkspaceListing {
  status: string;
  root?: string;
  path?: string;
  parent?: string;
  items: WorkspaceEntry[];
}

export interface GitResult {
  status: 'available' | 'git_unavailable' | 'timeout' | 'git_error';
  action?: string;
  output?: string;
  message?: string;
  error_class?: string | null;
}

export interface GithubConfig {
  secret_configured: boolean;
  accepting_webhooks: boolean;
  deliveries_total: number;
}

export interface CronJobPlanItem {
  name: string;
  schedule: string;
  command: string;
  enabled: boolean;
}

export interface CronPlan {
  status: 'ok' | 'cron_plan_unavailable' | 'cron_plan_invalid';
  reason?: string;
  source?: string;
  project_id: number;
  runner_enabled: boolean;
  count: number;
  jobs: CronJobPlanItem[];
}


export interface ModelProfile {
  id: number;
  name: string;
  base_url: string;
  model_id: string;
  context_length: number;
  max_tokens: number;
  thinking_budget?: number | null;
  precision: string;
  api_key_env?: string | null;
  api_key_configured: boolean;
  enabled: boolean;
  created_at: string;
}

export interface ModelsResponse {
  status: 'ok';
  count: number;
  items: ModelProfile[];
}

export interface AgentTemplateItem {
  code: string;
  name: string;
  role_description: string;
  skills: string[];
  tools: string[];
}

export interface AgentTemplatesResponse {
  status: 'ok';
  count: number;
  spawn_supported: boolean;
  templates: AgentTemplateItem[];
}

export interface TeamAgent {
  id: number;
  code: string;
  name: string;
  role_description: string;
  template_code?: string | null;
  project_id?: number | null;
  leader_flag: boolean;
  role_code?: string | null;
  model_profile_id?: number | null;
  skills: string[];
  tools: string[];
  mcp_servers?: string[];
  hermes_profile?: string | null;
  status: string;
  created_at: string;
}

export interface ProjectTeamResponse {
  status: 'ok';
  project_id: number;
  member_count: number;
  leader_code?: string | null;
  spawn_supported: boolean;
  reason: string;
  members: TeamAgent[];
}

export interface ProjectProvisionRecord {
  agent_code: string;
  namespace: string;
  profile_dir_exists: boolean;
  model_config_written?: boolean;
  skills_count_local?: number;
  mcp_state: 'mcp_unconfigured' | 'declared_unavailable';
  manifest_state: string;
  status: 'created' | 'existing_verified';
}

export interface ProjectProvisionResponse {
  status: 'provisioned' | 'provisioned_existing' | 'partial';
  project_id: number;
  account_id?: number | null;
  counts: { agents: number; created: number; existing: number; failed: number };
  leader_count: number;
  single_leader_enforced: boolean;
  spawn_supported_for_project_tasks: false;
  kanban_worker_smoke_separate?: boolean;
  profiles_root?: string;
  records: ProjectProvisionRecord[];
}

export interface DocsTreeGroup {
  stage_dir: string;
  files: { path: string; size: number }[];
}

export interface ProjectDocsTreeResponse {
  status: 'ok' | 'docs_missing';
  reason?: string;
  docs_root?: string;
  file_count?: number;
  groups?: DocsTreeGroup[];
}


export interface HumanGate {
  code: 'H1' | 'H2';
  label: string;
  state: 'pending' | 'approved_by_human';
}

export interface DispatchState {
  state: 'not_dispatched';
  reason: string;
}

export interface FeatureTaskDraftItem {
  id: number;
  feature_id: number;
  plan_key: string;
  plan_version: number;
  role_code: 'dev-ray' | 'product-manager' | 'dev-master' | 'test-master' | 'code-reviewer' | 'ci-runner';
  title: string;
  acceptance_criteria: string[];
  dependencies: string[];
  gate_state: string;
  dispatch_status: 'not_dispatched';
  approved_by_human: boolean;
  reviewer_name?: string | null;
}

export interface FeaturePlanResponse {
  status: 'plan_created' | 'plan_latest' | 'no_plan';
  feature_id: number;
  plan_key?: string;
  plan_version?: number;
  task_count: number;
  human_gates: HumanGate[];
  dispatch: DispatchState;
  items: FeatureTaskDraftItem[];
}


export interface FeaturePlanGateResponse {
  status: 'gate_recorded';
  feature_id: number;
  plan_key: string;
  gate_code: 'H1' | 'H2';
  reviewer_name: string;
  created: boolean;
  human_gates: HumanGate[];
  dispatch: DispatchState;
}


export interface Account {
  id: number;
  username: string;
  nickname: string;
  phone?: string | null;
  email?: string | null;
  created_at: string;
}

export interface AccountSessionResponse {
  status: 'ok' | 'logged_in' | 'registered';
  logged_in?: boolean;
  account: Account;
}

export interface RoleTemplateItem {
  id: number;
  code: string;
  name: string;
  role_description: string;
  skills: string[];
  tools: string[];
  mcp_servers: string[];
  version: number;
  agents_using_count: number;
  updated_at: string;
}

export interface RoleTemplatesResponse {
  status: 'ok';
  count: number;
  account_scoped: boolean;
  items: RoleTemplateItem[];
}

export interface TemplateAgentItem extends TeamAgent {
  project_name?: string | null;
}

export interface TemplateAgentsResponse {
  status: 'ok';
  code: string;
  count: number;
  account_scoped: boolean;
  items: TemplateAgentItem[];
}

export interface GithubReadiness {
  status: 'repo_ready_not_pushed' | 'remote_configured_actions_unverified'
    | 'repo_skeleton_missing' | 'repo_skeleton_invalid';
  workflow_exists: boolean;
  jobs?: string[];
  ruleset_exists: boolean;
  required_status_checks?: string[];
  required_checks_match?: boolean;
  remote_configured?: boolean;
  remote_names?: string[];
  head_commit?: string | null;
  actions_green: boolean;
  reason: string;
}
