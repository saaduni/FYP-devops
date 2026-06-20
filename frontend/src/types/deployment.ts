/**
 * Deployment-related type definitions
 * Matches backend API responses for deployment management
 */

export type DeploymentStatus =
  | 'draft'
  | 'pending'
  | 'pending_approval'
  | 'starting'
  | 'applying'
  | 'in_progress'
  | 'deploying'
  | 'building'
  | 'redeploying_env'
  | 'stabilizing'
  | 'succeeded'
  | 'completed'
  | 'failed'
  | 'partial'
  | 'rolled_back'
  | 'rolling_back'
  | 'rollback_failed';

export type PlanStatus = 'draft' | 'ready_for_approval' | 'approved' | 'obsolete';

export type TierCheckStatus = 'within_limits' | 'exceeds_limits';

export interface Deployment {
  deploymentId: string;
  deployment_id?: string;
  tenantId: string;
  appId: string;
  app_id?: string;
  appName?: string;
  envId: string;
  planId: string;
  triggeredByUserId: string;
  status: DeploymentStatus;
  progress: number;
  currentStep: string;
  awsRegion: string;
  startTime: string;
  endTime?: string;
  infraVersion: number;
  rollbackOfDeploymentId?: string;
  errorDetails?: string;
  url?: string;
  deployment_type?: string;
  created_at?: string;
  resources?: Record<string, unknown>;
  // Version tracking fields
  version?: number;
  commitSha?: string;
  commit_sha?: string;
  commitMessage?: string;
  commit_message?: string;
  branch?: string;
  trigger?: 'webhook' | 'agent' | 'manual' | 'auto_rollback' | 'env_vars_update';
  pusher?: string;
  previousVersionId?: string;
  previous_version_id?: string;
  rollbackTargetId?: string;
  rollback_target_id?: string;
  rollbackReason?: string;
  rollback_reason?: string;
  approval_status?: 'pending_approval' | 'approved' | 'rejected';
  approval_reason?: string;
  cost_estimate?: {
    total_cost?: number;
    estimate?: Record<string, unknown>;
    recommendations?: Array<Record<string, unknown>>;
  };
}

export interface CostBreakdownItem {
  service: string;
  amount: number;
}

export interface PlanSpec {
  resources: PlanResource[];
  changes: PlanChange[];
}

export interface PlanResource {
  type: string;
  name: string;
  configuration: Record<string, unknown>;
}

export interface PlanChange {
  action: 'create' | 'update' | 'delete';
  resourceType: string;
  resourceName: string;
  details: string;
}

export interface DeploymentPlan {
  planId: string;
  appId: string;
  envId: string;
  requestedByUserId: string;
  sessionId?: string;
  planSpec: PlanSpec;
  costEstimateUsd: number;
  costBreakdown: CostBreakdownItem[];
  tierCheckStatus: TierCheckStatus;
  warnings: string[];
  status: PlanStatus;
  createdAt: string;
}

export interface DeploymentFilters {
  appId?: string;
  envId?: string;
  status?: DeploymentStatus;
  startDate?: string;
  endDate?: string;
  page?: number;
  limit?: number;
}

export interface PaginationInfo {
  page: number;
  limit: number;
  total: number;
  totalPages: number;
}

export interface PaginatedResponse<T> {
  data: T[];
  pagination: PaginationInfo;
}

export interface DeploymentStage {
  id: string;
  name: string;
  status: 'pending' | 'running' | 'completed' | 'failed';
  duration?: number;
  details?: string;
}

export interface PlanModification {
  resourceId: string;
  field: string;
  oldValue: unknown;
  newValue: unknown;
}

// ---------------------------------------------------------------------------
// Smart Deployment Mode types
// ---------------------------------------------------------------------------

export type RepoMode = 'single_app' | 'fullstack_coupled' | 'monorepo_multi_app' | 'ambiguous';

export type DeploymentMode = 'fullstack_bundle' | 'single' | 'component';

export type DeploymentPolicyDecision =
  | 'auto_fullstack'
  | 'choose_mode'
  | 'select_component'
  | 'single_flow'
  | 'manual_guidance';

export type ComponentType = 'frontend' | 'backend' | 'fullstack' | 'mobile' | 'unknown';

export type ComponentStatus = 'pending' | 'running' | 'succeeded' | 'failed' | 'partial' | 'rolled_back' | 'not_deployed';

export interface ComponentInfo {
  id: string;
  path: string;
  type: ComponentType;
  framework: string;
  confidence: 'high' | 'medium' | 'low';
  hasApi: boolean;
  hasDatabase: boolean;
  buildCommand?: string;
  startCommand?: string;
  port?: number;
  // Merged from latest deployment
  status?: ComponentStatus;
  url?: string;
  lastDeployedAt?: string;
  errorDetails?: string;
}

export interface ComponentRun {
  componentId: string;
  path: string;
  type: ComponentType;
  status: ComponentStatus;
  url?: string;
  logsRef?: string;
  startedAt?: string;
  completedAt?: string;
  errorDetails?: string;
}

export interface DeployOption {
  mode: DeploymentMode;
  label: string;
  description: string;
  componentIds: string[];
  isRecommended: boolean;
}

export interface PolicyResult {
  decision: DeploymentPolicyDecision;
  repo_mode: RepoMode;
  components: ComponentInfo[];
  options: DeployOption[];
  requiresChoice: boolean;
  friendlyMessage?: string;
  recommendedMode?: DeploymentMode;
}

export interface FullStackDeploymentResult {
  deployment_id: string;
  deployment_mode: 'fullstack_bundle';
  status: 'pending' | 'running' | 'partial' | 'succeeded' | 'failed' | 'rolled_back';
  component_runs: ComponentRun[];
  backend_url?: string;
  frontend_url?: string;
  health_report?: HealthReport;
  error?: string;
}

export interface HealthReport {
  backend: {
    healthy: boolean;
    url?: string;
    details?: string;
  };
  frontend: {
    healthy: boolean;
    url?: string;
    details?: string;
  };
}

export interface EnvResolutionReport {
  [componentId: string]: {
    build_env: Record<string, { source: string; value: string; mapped_from?: string }>;
    component_type: string;
    validation?: {
      is_valid: boolean;
      missing_vars: string[];
    };
  };
}

export interface DeploymentLog {
  id: string;
  component_id: string;
  stage: string;
  message: string;
  tag?: string;
  timestamp: string;
  level?: 'info' | 'warn' | 'error' | 'debug';
}

export interface ApplicationComponentsResponse {
  app_id: string;
  repo_mode: RepoMode;
  is_fullstack_coupled: boolean;
  components: ComponentInfo[];
  latest_deployment_id?: string;
  latest_deployment_status?: string;
}

export interface DeploymentLogsResponse {
  deployment_id: string;
  component_id?: string;
  stage?: string;
  logs: DeploymentLog[];
  count: number;
}
