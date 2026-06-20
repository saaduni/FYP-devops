/**
 * Types for the Deploy Application feature
 */

import type { Application, Environment, ResourceConfig } from '@/types';

export type DeploymentPhase = 'configure' | 'deploying' | 'completed' | 'failed';

export type ConfigMode = 'ai' | 'manual';

export interface DeploymentConfig {
  environment: string;
  region: string;
  branch: string;
  deploymentType: 'auto' | 'static_site' | 'ecs_app' | 'ecs_with_db' | 'ec2_app';
  resources: ResourceConfig;
  buildCommand?: string;
  startCommand?: string;
  port?: number;
  healthCheckPath?: string;
  dbInstanceType?: string;
  basePath?: string;
  envVariables: EnvVariable[];
}

export interface EnvVariable {
  key: string;
  value: string;
  isSecret: boolean;
}

export interface AIGeneratedConfig extends DeploymentConfig {
  reasoning?: string;
  suggestions?: string[];
}

export interface DeploymentLogEntry {
  timestamp: string;
  level: 'info' | 'warn' | 'error' | 'success';
  message: string;
}

export interface DeploymentProgress {
  phase: string;
  progress: number;
  currentStep: string;
  estimatedTimeRemaining?: number;
  startTime: Date;
  logs: DeploymentLogEntry[];
}
