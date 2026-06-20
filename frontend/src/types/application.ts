/**
 * Application-related type definitions
 * Matches backend API responses for application management
 */

export type SourceType = 'github' | 'zip';

export type EnvironmentStatus = 'active' | 'deploying' | 'failed' | 'stopped' | 'pending_approval';

export interface SourceRepo {
  owner: string;
  repo: string;
  branch: string;
}

export interface SourceZip {
  bucket: string;
  key: string;
  originalFilename: string;
  uploadedAt: string;
  sizeBytes: number;
}

export interface ResourceConfig {
  vcpu: number;
  memoryGb: number;
  minReplicas: number;
  maxReplicas: number;
}

export interface Environment {
  envId: string;
  name: string;
  region: string;
  status: EnvironmentStatus;
  desiredResources: ResourceConfig;
  lastDeploymentId?: string;
}

/**
 * Summary of one child "component app" attached to a fullstack parent.
 *
 * The backend materialises a separate `applications/{parentId}-{componentId}`
 * document per component (frontend / backend) to keep AWS resources
 * isolated. Users see only the parent on the list and drill into
 * components from the parent's detail page.
 */
export interface ApplicationComponentSummary {
  componentAppId: string;
  componentId: string | null;
  componentType: 'frontend' | 'backend' | 'fullstack' | string | null;
  componentPath: string | null;
  name: string | null;
  url: string | null;
  status: string | null;
  latestDeploymentId: string | null;
}

export interface Application {
  appId: string;
  tenantId: string;
  name: string;
  description?: string;
  sourceType: SourceType;
  sourceRepo?: SourceRepo;
  sourceZip?: SourceZip;
  techStack: string;
  createdByUserId: string;
  createdAt: string;
  updatedAt: string;
  environments: Environment[];
  isFullstackCoupled?: boolean;
  /**
   * True when the backend enriched this record with `components[]`
   * (i.e. the application has one or more child component apps).
   * Drives the "Fullstack" badge on the card and unlocks the drill-in
   * UI on the detail page.
   */
  isFullstack?: boolean;
  components?: ApplicationComponentSummary[];
  repoMode?: 'single_app' | 'fullstack_coupled' | 'monorepo_multi_app' | 'ambiguous';
  /**
   * Canonical deployment truth attached by the backend's application list /
   * detail endpoints (B1 contract). App cards, the dashboard overview, and
   * the app detail header derive state from this object rather than
   * recomputing from `environments[]` or `updatedAt`.
   *
   * Optional because legacy API payloads may not include it yet; consumers
   * must fall back to the environments-based heuristic in that case.
   */
  deploymentSummary?: import('./deployment-summary').ApplicationDeploymentSummary | null;
}

export interface CreateApplicationData {
  appId?: string;
  name: string;
  description?: string;
  sourceType: SourceType;
  sourceRepo?: SourceRepo;
  techStack: string;
  environments?: CreateEnvironmentData[];
}

export interface UpdateApplicationData {
  name?: string;
  description?: string;
  sourceRepo?: SourceRepo;
  techStack?: string;
}

export interface CreateEnvironmentData {
  name: string;
  region: string;
  desiredResources: ResourceConfig;
}

export interface ProvisionedResource {
  resourceId: string;
  envId: string;
  resourceType: 'ec2' | 'rds' | 's3' | 'lambda' | 'vpc' | 'security_group' | 'load_balancer';
  name: string;
  configuration: Record<string, unknown>;
  status: 'provisioning' | 'active' | 'updating' | 'deleting' | 'failed';
  costPerMonth: number;
  createdAt: string;
  updatedAt: string;
}

export interface ResourceChanges {
  resourceId: string;
  changes: Record<string, unknown>;
}

export interface GitHubRepo {
  id: number;
  name: string;
  fullName: string;
  owner: string;
  defaultBranch: string;
  private: boolean;
  url: string;
}
