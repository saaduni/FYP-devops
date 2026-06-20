/**
 * Chat-related type definitions
 * Matches backend API responses for AI chat functionality
 */

export type ChatSessionStatus = 'active' | 'archived';

export type MessageSenderType = 'user' | 'system' | 'ai';

export type MessageRole = 'user' | 'assistant' | 'system';

export interface ChatSession {
  sessionId: string;
  tenantId: string;
  userId: string;
  appId?: string;
  envId?: string;
  topic?: string;
  status: ChatSessionStatus;
  createdAt: string;
  lastMessageAt: string;
}

export interface ChatMessageMetadata {
  modelUsed?: string;
  linkedPlanId?: string;
  agent?: string;
  intent?: string;
}

export interface ChatMessage {
  messageId: string;
  sessionId: string;
  senderType: MessageSenderType;
  senderId: string;
  content: string;
  role: MessageRole;
  createdAt: string;
  metadata?: ChatMessageMetadata;
}

export interface CreateChatSessionData {
  appId?: string;
  envId?: string;
  topic?: string;
}

export interface SendMessageData {
  sessionId: string;
  content: string;
}

export type AIActivityStage =
  | 'idle'
  | 'thinking'
  | 'analyzing_requirements'
  | 'checking_infrastructure'
  | 'building_terraform'
  | 'validating_security'
  | 'estimating_costs'
  | 'generating_plan'
  | 'awaiting_approval';

export type DeploymentStageType =
  | 'initializing'
  | 'building_terraform'
  | 'validating_plan'
  | 'provisioning_vpc'
  | 'provisioning_security_groups'
  | 'provisioning_ec2'
  | 'provisioning_rds'
  | 'provisioning_s3'
  | 'provisioning_lambda'
  | 'configuring_load_balancer'
  | 'deploying_application'
  | 'running_health_checks'
  | 'finalizing'
  | 'completed'
  | 'failed'
  | 'rolling_back';

export interface DeploymentProgressStage {
  type: DeploymentStageType;
  status: 'pending' | 'running' | 'completed' | 'failed';
  startTime?: string;
  endTime?: string;
  message?: string;
}

export interface ChatProgressState {
  aiActivity: AIActivityStage;
  aiActivityMessage: string;
  deploymentProgress?: {
    deploymentId: string;
    stages: DeploymentProgressStage[];
    currentStage: DeploymentStageType;
    overallProgress: number;
    logs: string[];
  };
}

export const STAGE_MESSAGES: Record<DeploymentStageType, string> = {
  initializing: 'Initializing deployment...',
  building_terraform: 'Building Terraform configuration...',
  validating_plan: 'Validating deployment plan...',
  provisioning_vpc: 'Provisioning VPC and networking...',
  provisioning_security_groups: 'Configuring security groups...',
  provisioning_ec2: 'Launching EC2 instances...',
  provisioning_rds: 'Setting up RDS database...',
  provisioning_s3: 'Creating S3 buckets...',
  provisioning_lambda: 'Deploying Lambda functions...',
  configuring_load_balancer: 'Configuring load balancer...',
  deploying_application: 'Deploying application code...',
  running_health_checks: 'Running health checks...',
  finalizing: 'Finalizing deployment...',
  completed: 'Deployment completed successfully!',
  failed: 'Deployment failed',
  rolling_back: 'Rolling back changes...',
};

export interface QuickAction {
  id: string;
  label: string;
  icon: string;
  prompt: string;
}
