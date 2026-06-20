'use client';

import React, { useState, useEffect } from 'react';
import { useParams, useRouter } from 'next/navigation';
import { 
  ArrowLeft,
  Server,
  Database,
  HardDrive,
  Globe,
  Activity,
  DollarSign,
  Trash2,
  AlertCircle,
  CheckCircle,
  Container,
  Box,
  Network,
} from 'lucide-react';
import { PageContainer } from '@/components/layout';
import { Card, Button, Badge } from '@/components/ui';

interface TenantDetails {
  user: {
    user_id: string;
    email: string;
    display_name: string;
  };
  aws_account: {
    account_id: string;
    email: string;
    name: string;
    status: string;
  };
  resources: {
    s3_buckets: Array<{
      name: string;
      region: string;
      creation_date: string;
      size_gb: number;
    }>;
    cloudfront_distributions: Array<{
      id: string;
      domain_name: string;
      status: string;
      enabled: boolean;
    }>;
    ec2_instances: Array<{
      instance_id: string;
      instance_type: string;
      state: string;
      launch_time: string;
    }>;
    rds_databases: Array<{
      instance_id: string;
      instance_class: string;
      engine: string;
      status: string;
    }>;
    cloudwatch_alarms: Array<{
      alarm_name: string;
      state_value: string;
      metric_name: string;
    }>;
    ecs_clusters: Array<{
      name: string;
      arn: string;
      status: string;
      running_tasks: number;
      active_services: number;
    }>;
    ecs_services: Array<{
      name: string;
      cluster: string;
      status: string;
      desired_count: number;
      running_count: number;
      launch_type: string;
    }>;
    ecr_repositories: Array<{
      name: string;
      uri: string;
      image_count: number;
      created_at: string;
    }>;
    load_balancers: Array<{
      name: string;
      dns_name: string;
      state: string;
      type: string;
      scheme: string;
    }>;
  };
  costs: {
    total_monthly_cost: number;
    breakdown: {
      s3: { total_cost: number };
      cloudfront: { total_cost: number };
      ec2: { total_cost: number };
      rds: { total_cost: number };
      lambda: { total_cost: number };
      ecs: { total_cost: number };
      alb: { total_cost: number };
    };
  };
}

export default function TenantDetailsPage() {
  const params = useParams();
  const router = useRouter();
  const tenantId = params.id as string;

  const [details, setDetails] = useState<TenantDetails | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  useEffect(() => {
    fetchTenantDetails();
  }, [tenantId]);

  const fetchTenantDetails = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const response = await fetch(`/api/admin/tenants/${tenantId}`);

      if (!response.ok) {
        throw new Error(`Failed to fetch tenant details: ${response.status}`);
      }

      const data = await response.json();
      setDetails(data);
    } catch (err) {
      setError('Failed to load tenant details. Please try again.');
      console.error('Error fetching tenant details:', err);
    } finally {
      setIsLoading(false);
    }
  };

  const handleCleanupResources = async (resourceType?: string) => {
    const label = resourceType ? resourceType.toUpperCase() : 'ALL';
    if (!confirm(`Are you sure you want to delete ${label} resources for this tenant? This action cannot be undone.`)) {
      return;
    }

    setIsDeleting(true);
    try {
      const url = resourceType 
        ? `/api/admin/tenants/${tenantId}/resources?resource_type=${resourceType}`
        : `/api/admin/tenants/${tenantId}/resources`;

      const response = await fetch(url, {
        method: 'DELETE',
      });

      if (response.ok) {
        const data = await response.json();
        alert(`✓ Cleanup task queued${data.task_id ? ` (Task: ${data.task_id.slice(0, 8)}...)` : ''}. Resources will be deleted in the background.`);
        // Refresh after a short delay to let the Celery task start
        setTimeout(() => fetchTenantDetails(), 3000);
      } else {
        const errData = await response.json().catch(() => ({}));
        alert(`Failed to cleanup resources: ${errData.error || `HTTP ${response.status}`}`);
      }
    } catch (err) {
      console.error('Error cleaning up resources:', err);
      alert('Failed to cleanup resources — check if the backend is running.');
    } finally {
      setIsDeleting(false);
    }
  };

  if (isLoading) {
    return (
      <PageContainer>
        <div className="flex items-center justify-center py-12">
          <div className="h-8 w-8 animate-spin rounded-full border-2 border-foreground-tertiary border-t-accent-blue" />
        </div>
      </PageContainer>
    );
  }

  if (error || !details) {
    return (
      <PageContainer>
        <div className="flex items-center gap-2 p-4 bg-status-error/10 border border-status-error/20 rounded-lg">
          <AlertCircle className="h-5 w-5 text-status-error" />
          <span className="text-sm text-status-error">{error || 'Tenant not found'}</span>
        </div>
      </PageContainer>
    );
  }

  const { user, aws_account, resources, costs } = details;

  // Safe cost access with defaults
  const totalCost = costs?.total_monthly_cost || 0;
  const s3Cost = costs?.breakdown?.s3?.total_cost || 0;
  const cloudfrontCost = costs?.breakdown?.cloudfront?.total_cost || 0;
  const ec2Cost = costs?.breakdown?.ec2?.total_cost || 0;
  const rdsCost = costs?.breakdown?.rds?.total_cost || 0;
  const lambdaCost = costs?.breakdown?.lambda?.total_cost || 0;
  const ecsCost = costs?.breakdown?.ecs?.total_cost || 0;
  const albCost = costs?.breakdown?.alb?.total_cost || 0;

  // Safe resource access with defaults
  const s3Buckets = resources?.s3_buckets || [];
  const cloudfrontDistributions = resources?.cloudfront_distributions || [];
  const ec2Instances = resources?.ec2_instances || [];
  const rdsDatabases = resources?.rds_databases || [];
  const cloudwatchAlarms = resources?.cloudwatch_alarms || [];
  const ecsClusters = resources?.ecs_clusters || [];
  const ecsServices = resources?.ecs_services || [];
  const ecrRepositories = resources?.ecr_repositories || [];
  const loadBalancers = resources?.load_balancers || [];

  return (
    <PageContainer>
      <div className="space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-4">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => router.push('/admin/tenants')}
            >
              <ArrowLeft className="h-4 w-4 mr-2" />
              Back
            </Button>
            <div>
              <h1 className="text-2xl font-semibold text-foreground">
                {user.display_name || user.email}
              </h1>
              <p className="text-sm text-foreground-secondary mt-1">
                AWS Account: {aws_account.account_id}
              </p>
            </div>
          </div>
          <Button
            variant="secondary"
            onClick={() => handleCleanupResources()}
            loading={isDeleting}
          >
            <Trash2 className="h-4 w-4 mr-2" />
            Cleanup All Resources
          </Button>
        </div>

        {/* Cost Summary */}
        <Card padding="lg">
          <div className="flex items-center justify-between">
            <div>
              <div className="text-sm text-foreground-secondary">Estimated Monthly Cost</div>
              <div className="text-3xl font-semibold text-foreground mt-1">
                ${totalCost.toFixed(2)}
              </div>
            </div>
            <DollarSign className="h-12 w-12 text-accent-blue opacity-20" />
          </div>
          <div className="grid grid-cols-7 gap-4 mt-6">
            <div>
              <div className="text-xs text-foreground-tertiary">S3</div>
              <div className="text-sm font-medium text-foreground">${s3Cost.toFixed(2)}</div>
            </div>
            <div>
              <div className="text-xs text-foreground-tertiary">CloudFront</div>
              <div className="text-sm font-medium text-foreground">${cloudfrontCost.toFixed(2)}</div>
            </div>
            <div>
              <div className="text-xs text-foreground-tertiary">EC2</div>
              <div className="text-sm font-medium text-foreground">${ec2Cost.toFixed(2)}</div>
            </div>
            <div>
              <div className="text-xs text-foreground-tertiary">RDS</div>
              <div className="text-sm font-medium text-foreground">${rdsCost.toFixed(2)}</div>
            </div>
            <div>
              <div className="text-xs text-foreground-tertiary">Lambda</div>
              <div className="text-sm font-medium text-foreground">${lambdaCost.toFixed(2)}</div>
            </div>
            <div>
              <div className="text-xs text-foreground-tertiary">ECS</div>
              <div className="text-sm font-medium text-foreground">${ecsCost.toFixed(2)}</div>
            </div>
            <div>
              <div className="text-xs text-foreground-tertiary">ALB</div>
              <div className="text-sm font-medium text-foreground">${albCost.toFixed(2)}</div>
            </div>
          </div>
        </Card>

        {/* S3 Buckets */}
        <Card padding="lg">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <HardDrive className="h-5 w-5 text-foreground-secondary" />
              <h2 className="text-lg font-semibold text-foreground">
                S3 Buckets ({s3Buckets.length})
              </h2>
            </div>
            {s3Buckets.length > 0 && (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => handleCleanupResources('s3')}
              >
                <Trash2 className="h-4 w-4 mr-2" />
                Delete All
              </Button>
            )}
          </div>
          {s3Buckets.length === 0 ? (
            <p className="text-sm text-foreground-secondary">No S3 buckets</p>
          ) : (
            <div className="space-y-2">
              {s3Buckets.map((bucket) => (
                <div
                  key={bucket.name}
                  className="flex items-center justify-between p-3 bg-background-tertiary rounded-lg"
                >
                  <div>
                    <div className="text-sm font-medium text-foreground">{bucket.name}</div>
                    <div className="text-xs text-foreground-tertiary">
                      {bucket.region} • Created {new Date(bucket.creation_date).toLocaleDateString()}
                    </div>
                  </div>
                  <div className="text-sm text-foreground-secondary">
                    {bucket.size_gb.toFixed(2)} GB
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>

        {/* CloudFront Distributions */}
        <Card padding="lg">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <Globe className="h-5 w-5 text-foreground-secondary" />
              <h2 className="text-lg font-semibold text-foreground">
                CloudFront Distributions ({cloudfrontDistributions.length})
              </h2>
            </div>
            {cloudfrontDistributions.length > 0 && (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => handleCleanupResources('cloudfront')}
              >
                <Trash2 className="h-4 w-4 mr-2" />
                Delete All
              </Button>
            )}
          </div>
          {cloudfrontDistributions.length === 0 ? (
            <p className="text-sm text-foreground-secondary">No CloudFront distributions</p>
          ) : (
            <div className="space-y-2">
              {cloudfrontDistributions.map((dist) => (
                <div
                  key={dist.id}
                  className="flex items-center justify-between p-3 bg-background-tertiary rounded-lg"
                >
                  <div>
                    <div className="text-sm font-medium text-foreground">{dist.domain_name}</div>
                    <div className="text-xs text-foreground-tertiary">ID: {dist.id}</div>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge variant={dist.status === 'Deployed' ? 'success' : 'warning'}>
                      {dist.status}
                    </Badge>
                    {dist.enabled ? (
                      <CheckCircle className="h-4 w-4 text-status-success" />
                    ) : (
                      <AlertCircle className="h-4 w-4 text-status-warning" />
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>

        {/* EC2 Instances */}
        <Card padding="lg">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <Server className="h-5 w-5 text-foreground-secondary" />
              <h2 className="text-lg font-semibold text-foreground">
                EC2 Instances ({ec2Instances.length})
              </h2>
            </div>
            {ec2Instances.length > 0 && (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => handleCleanupResources('ec2')}
              >
                <Trash2 className="h-4 w-4 mr-2" />
                Delete All
              </Button>
            )}
          </div>
          {ec2Instances.length === 0 ? (
            <p className="text-sm text-foreground-secondary">No EC2 instances</p>
          ) : (
            <div className="space-y-2">
              {ec2Instances.map((instance) => (
                <div
                  key={instance.instance_id}
                  className="flex items-center justify-between p-3 bg-background-tertiary rounded-lg"
                >
                  <div>
                    <div className="text-sm font-medium text-foreground">{instance.instance_id}</div>
                    <div className="text-xs text-foreground-tertiary">
                      {instance.instance_type} • Launched {new Date(instance.launch_time).toLocaleDateString()}
                    </div>
                  </div>
                  <Badge variant={instance.state === 'running' ? 'success' : 'neutral'}>
                    {instance.state}
                  </Badge>
                </div>
              ))}
            </div>
          )}
        </Card>

        {/* RDS Instances */}
        <Card padding="lg">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <Database className="h-5 w-5 text-foreground-secondary" />
              <h2 className="text-lg font-semibold text-foreground">
                RDS Databases ({rdsDatabases.length})
              </h2>
            </div>
            {rdsDatabases.length > 0 && (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => handleCleanupResources('rds')}
              >
                <Trash2 className="h-4 w-4 mr-2" />
                Delete All
              </Button>
            )}
          </div>
          {rdsDatabases.length === 0 ? (
            <p className="text-sm text-foreground-secondary">No RDS databases</p>
          ) : (
            <div className="space-y-2">
              {rdsDatabases.map((db) => (
                <div
                  key={db.instance_id}
                  className="flex items-center justify-between p-3 bg-background-tertiary rounded-lg"
                >
                  <div>
                    <div className="text-sm font-medium text-foreground">{db.instance_id}</div>
                    <div className="text-xs text-foreground-tertiary">
                      {db.engine} • {db.instance_class}
                    </div>
                  </div>
                  <Badge variant={db.status === 'available' ? 'success' : 'warning'}>
                    {db.status}
                  </Badge>
                </div>
              ))}
            </div>
          )}
        </Card>

        {/* ECS Clusters */}
        <Card padding="lg">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <Container className="h-5 w-5 text-foreground-secondary" />
              <h2 className="text-lg font-semibold text-foreground">
                ECS Clusters ({ecsClusters.length})
              </h2>
            </div>
            {ecsClusters.length > 0 && (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => handleCleanupResources('ecs')}
              >
                <Trash2 className="h-4 w-4 mr-2" />
                Delete All
              </Button>
            )}
          </div>
          {ecsClusters.length === 0 ? (
            <p className="text-sm text-foreground-secondary">No ECS clusters</p>
          ) : (
            <div className="space-y-2">
              {ecsClusters.map((cluster) => (
                <div
                  key={cluster.arn}
                  className="flex items-center justify-between p-3 bg-background-tertiary rounded-lg"
                >
                  <div>
                    <div className="text-sm font-medium text-foreground">{cluster.name}</div>
                    <div className="text-xs text-foreground-tertiary">
                      {cluster.running_tasks} running tasks • {cluster.active_services} services
                    </div>
                  </div>
                  <Badge variant={cluster.status === 'ACTIVE' ? 'success' : 'neutral'}>
                    {cluster.status}
                  </Badge>
                </div>
              ))}
            </div>
          )}
        </Card>

        {/* ECS Services */}
        <Card padding="lg">
          <div className="flex items-center gap-2 mb-4">
            <Server className="h-5 w-5 text-foreground-secondary" />
            <h2 className="text-lg font-semibold text-foreground">
              ECS Services ({ecsServices.length})
            </h2>
          </div>
          {ecsServices.length === 0 ? (
            <p className="text-sm text-foreground-secondary">No ECS services</p>
          ) : (
            <div className="space-y-2">
              {ecsServices.map((service) => (
                <div
                  key={service.name}
                  className="flex items-center justify-between p-3 bg-background-tertiary rounded-lg"
                >
                  <div>
                    <div className="text-sm font-medium text-foreground">{service.name}</div>
                    <div className="text-xs text-foreground-tertiary">
                      Cluster: {service.cluster} • {service.launch_type} • {service.running_count}/{service.desired_count} tasks
                    </div>
                  </div>
                  <Badge variant={service.status === 'ACTIVE' ? 'success' : 'warning'}>
                    {service.status}
                  </Badge>
                </div>
              ))}
            </div>
          )}
        </Card>

        {/* ECR Repositories */}
        <Card padding="lg">
          <div className="flex items-center gap-2 mb-4">
            <Box className="h-5 w-5 text-foreground-secondary" />
            <h2 className="text-lg font-semibold text-foreground">
              ECR Repositories ({ecrRepositories.length})
            </h2>
          </div>
          {ecrRepositories.length === 0 ? (
            <p className="text-sm text-foreground-secondary">No ECR repositories</p>
          ) : (
            <div className="space-y-2">
              {ecrRepositories.map((repo) => (
                <div
                  key={repo.name}
                  className="flex items-center justify-between p-3 bg-background-tertiary rounded-lg"
                >
                  <div>
                    <div className="text-sm font-medium text-foreground">{repo.name}</div>
                    <div className="text-xs text-foreground-tertiary">
                      {repo.uri}
                    </div>
                  </div>
                  <div className="text-sm text-foreground-secondary">
                    {repo.image_count} images
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>

        {/* Load Balancers */}
        <Card padding="lg">
          <div className="flex items-center gap-2 mb-4">
            <Network className="h-5 w-5 text-foreground-secondary" />
            <h2 className="text-lg font-semibold text-foreground">
              Application Load Balancers ({loadBalancers.length})
            </h2>
          </div>
          {loadBalancers.length === 0 ? (
            <p className="text-sm text-foreground-secondary">No load balancers</p>
          ) : (
            <div className="space-y-2">
              {loadBalancers.map((lb) => (
                <div
                  key={lb.name}
                  className="flex items-center justify-between p-3 bg-background-tertiary rounded-lg"
                >
                  <div>
                    <div className="text-sm font-medium text-foreground">{lb.name}</div>
                    <div className="text-xs text-foreground-tertiary">
                      {lb.dns_name} • {lb.scheme}
                    </div>
                  </div>
                  <Badge variant={lb.state === 'active' ? 'success' : 'warning'}>
                    {lb.state}
                  </Badge>
                </div>
              ))}
            </div>
          )}
        </Card>

        {/* CloudWatch Alarms */}
        <Card padding="lg">
          <div className="flex items-center gap-2 mb-4">
            <Activity className="h-5 w-5 text-foreground-secondary" />
            <h2 className="text-lg font-semibold text-foreground">
              CloudWatch Alarms ({cloudwatchAlarms.length})
            </h2>
          </div>
          {cloudwatchAlarms.length === 0 ? (
            <p className="text-sm text-foreground-secondary">No CloudWatch alarms</p>
          ) : (
            <div className="space-y-2">
              {cloudwatchAlarms.map((alarm) => (
                <div
                  key={alarm.alarm_name}
                  className="flex items-center justify-between p-3 bg-background-tertiary rounded-lg"
                >
                  <div>
                    <div className="text-sm font-medium text-foreground">{alarm.alarm_name}</div>
                    <div className="text-xs text-foreground-tertiary">Metric: {alarm.metric_name}</div>
                  </div>
                  <Badge 
                    variant={
                      alarm.state_value === 'OK' ? 'success' : 
                      alarm.state_value === 'ALARM' ? 'error' : 
                      'neutral'
                    }
                  >
                    {alarm.state_value}
                  </Badge>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    </PageContainer>
  );
}
