/**
 * User-related type definitions
 * Matches backend API responses for user management
 */

export interface GitHubProfile {
  githubId: number;
  githubUsername: string;
  githubAvatarUrl?: string;
}

export type UserRole = 'admin' | 'devops_engineer' | 'developer' | 'viewer';

export type UserStatus = 'active' | 'inactive' | 'suspended' | 'pending_verification';

export type AuthProvider = 'email' | 'github';

export interface User {
  uid: string;
  username: string;
  email: string;
  fullName?: string;
  role: UserRole;
  status: UserStatus;
  authProvider: AuthProvider;
  githubProfile?: GitHubProfile;
  avatarUrl?: string;
  tenantId: string;
  createdAt: string;
  lastLoginAt?: string;
}

export interface RegisterData {
  username: string;
  email: string;
  password: string;
  fullName?: string;
}

export interface LoginCredentials {
  email: string;
  password: string;
}

export interface AuthResponse {
  token: string;
  user: User;
}

export interface Tenant {
  tenantId: string;
  name: string;
  primaryUserId: string;
  subscriptionTierId: string;
  status: 'active' | 'suspended' | 'cancelled';
  createdAt: string;
  updatedAt: string;
}

export interface SubscriptionTier {
  tierId: string;
  name: string;
  maxApplications: number;
  maxEnvironments: number;
  maxDeploymentsPerMonth: number;
  maxCostPerMonth: number;
  features: string[];
}

export interface UsageSummary {
  tenantId: string;
  applicationsCount: number;
  environmentsCount: number;
  deploymentsThisMonth: number;
  costThisMonth: number;
}
