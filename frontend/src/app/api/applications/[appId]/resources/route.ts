import { NextRequest, NextResponse } from 'next/server';

const API_URL = process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';

type RawResourceValue = string | number | boolean | null | undefined | Record<string, unknown>;

interface ResourceEntry {
  type: string;
  name: string;
  id?: string;
  arn?: string;
  uri?: string;
  dns_name?: string;
  endpoint?: string;
  [key: string]: unknown;
}

const RESOURCE_KEY_MAP: Record<string, { type: string; name?: string }> = {
  ecs_cluster_name: { type: 'ecs_cluster' },
  ecs_service_name: { type: 'ecs_service' },
  task_definition_arn: { type: 'task_definition', name: 'Task Definition' },
  load_balancer_arn: { type: 'alb', name: 'Application Load Balancer' },
  target_group_arn: { type: 'target_group', name: 'Target Group' },
  ecr_repository_uri: { type: 'ecr', name: 'Container Registry' },
  log_group_name: { type: 'logs', name: 'CloudWatch Logs' },
  db_endpoint: { type: 'rds', name: 'Database Endpoint' },
  db_name: { type: 'rds', name: 'Database' },
  s3_bucket_name: { type: 's3', name: 'S3 Bucket' },
  cloudfront_distribution_id: { type: 'cloudfront', name: 'CloudFront Distribution' },
  cloudfront_domain: { type: 'cloudfront', name: 'CloudFront Domain' },
  lambda_function_name: { type: 'lambda_function' },
  lambda_function_arn: { type: 'lambda_function', name: 'Lambda Function ARN' },
  api_gateway_id: { type: 'api_gateway', name: 'API Gateway' },
};

function toResourceEntries(resources: unknown): ResourceEntry[] {
  if (Array.isArray(resources)) {
    return resources.filter((entry): entry is ResourceEntry => Boolean(entry && typeof entry === 'object'));
  }

  if (!resources || typeof resources !== 'object') {
    return [];
  }

  return Object.entries(resources as Record<string, RawResourceValue>)
    .filter(([, value]) => value !== null && value !== undefined && value !== '')
    .map(([key, value]) => {
      const mapped = RESOURCE_KEY_MAP[key];
      if (typeof value === 'object' && value !== null) {
        return {
          type: mapped?.type || key,
          name: mapped?.name || String((value as Record<string, unknown>).name || key),
          ...(value as Record<string, unknown>),
        };
      }

      const scalar = String(value);
      return {
        type: mapped?.type || key,
        name: mapped?.name || scalar,
        id: key.endsWith('_arn') ? undefined : scalar,
        arn: key.endsWith('_arn') ? scalar : undefined,
        uri: key.includes('uri') ? scalar : undefined,
        dns_name: key.includes('domain') ? scalar : undefined,
      };
    });
}

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ appId: string }> },
) {
  const { appId } = await context.params;

  try {
    const token = request.cookies.get('auth_token')?.value;
    if (!token) {
      return NextResponse.json({ error: 'Authentication required' }, { status: 401 });
    }

    const deploymentsResponse = await fetch(
      `${API_URL}/deployments?app_id=${encodeURIComponent(appId)}&limit=20`,
      {
        headers: { Authorization: `Bearer ${token}` },
        cache: 'no-store',
      },
    );

    const deploymentsPayload = await deploymentsResponse.json().catch(() => ({}));
    if (!deploymentsResponse.ok) {
      return NextResponse.json(
        { error: deploymentsPayload?.detail || deploymentsPayload?.error || 'Failed to fetch deployments' },
        { status: deploymentsResponse.status },
      );
    }

    const deployments = Array.isArray(deploymentsPayload)
      ? deploymentsPayload
      : (Array.isArray(deploymentsPayload?.data) ? deploymentsPayload.data : []);

    const latestWithResources = deployments.find((deployment: Record<string, unknown>) => {
      const resources = deployment.resources;
      return Array.isArray(resources)
        ? resources.length > 0
        : Boolean(resources && typeof resources === 'object' && Object.keys(resources as Record<string, unknown>).length > 0);
    });

    if (!latestWithResources) {
      return NextResponse.json({
        resources: [],
        deploymentType: '',
        deploymentUrl: '',
        region: 'us-east-1',
      });
    }

    return NextResponse.json({
      resources: toResourceEntries(latestWithResources.resources),
      deploymentType: latestWithResources.deployment_type || latestWithResources.deploymentType || '',
      deploymentUrl: latestWithResources.url || '',
      region: latestWithResources.awsRegion || latestWithResources.region || 'us-east-1',
    });
  } catch (error) {
    console.error('Error proxying application resources:', error);
    return NextResponse.json({ error: 'Failed to fetch resources' }, { status: 500 });
  }
}
