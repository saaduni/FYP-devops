"use client";

import * as React from "react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import {
  Server,
  Database,
  Globe,
  Shield,
  Layers,
  Box,
  Cloud,
  HardDrive,
  Network,
  Container,
  ExternalLink,
  Copy,
  Check,
} from "lucide-react";
import { useApplicationEvents, type ApplicationEventMessage } from "@/hooks";

interface ApplicationResourcesTabProps {
  appId: string;
}

interface ResourceEntry {
  type: string;
  name: string;
  id?: string;
  arn?: string;
  uri?: string;
  dns_name?: string;
  [key: string]: unknown;
}

/**
 * Resources tab for the application detail page.
 * Shows live AWS infrastructure resources from the latest deployment.
 */
export function ApplicationResourcesTab({
  appId,
}: ApplicationResourcesTabProps) {
  const [resources, setResources] = React.useState<ResourceEntry[]>([]);
  const [deploymentType, setDeploymentType] = React.useState<string>("");
  const [deploymentUrl, setDeploymentUrl] = React.useState<string>("");
  const [region, setRegion] = React.useState<string>("us-east-1");
  const [loading, setLoading] = React.useState(true);
  const [copiedId, setCopiedId] = React.useState<string | null>(null);

  const fetchResources = React.useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch(`/api/applications/${appId}/resources`, {
        cache: "no-store",
      });
      if (!res.ok) throw new Error("Failed to fetch resources");

      const data = await res.json();
      setResources(Array.isArray(data.resources) ? data.resources : []);
      setDeploymentType(data.deploymentType || "");
      setDeploymentUrl(data.deploymentUrl || "");
      setRegion(data.region || "us-east-1");
    } catch {
      // Keep the last successful snapshot visible if a refresh fails.
    } finally {
      setLoading(false);
    }
  }, [appId]);

  React.useEffect(() => {
    fetchResources();
  }, [fetchResources]);

  const handleApplicationEvent = React.useCallback(
    (event: ApplicationEventMessage) => {
      if (!event?.type) return;
      if (
        event.type === "app_deployment_started" ||
        event.type === "app_deployment_completed"
      ) {
        void fetchResources();
      }
    },
    [fetchResources],
  );

  useApplicationEvents({
    appId,
    onEvent: handleApplicationEvent,
  });

  const handleCopy = (text: string, id: string) => {
    navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  if (loading) {
    return (
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {[...Array(4)].map((_, i) => (
          <Card key={i} padding="lg" className="h-28 animate-pulse">
            <div className="h-4 w-24 bg-[var(--background-tertiary)] rounded mb-3" />
            <div className="h-4 w-40 bg-[var(--background-tertiary)] rounded" />
          </Card>
        ))}
      </div>
    );
  }

  if (resources.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center py-16 text-center">
        <div className="rounded-full bg-[var(--background-tertiary)] p-4 mb-4">
          <Server className="h-8 w-8 text-[var(--text-tertiary)]" />
        </div>
        <h3 className="text-lg font-medium text-[var(--text-primary)] mb-2">
          No infrastructure resources
        </h3>
        <p className="text-sm text-[var(--text-secondary)] max-w-md">
          Deploy your application to provision AWS infrastructure. Resources
          like ECS clusters, load balancers, and container registries will
          appear here.
        </p>
      </div>
    );
  }

  // Group resources by category
  const networking = resources.filter((r) =>
    [
      "alb",
      "nlb",
      "target_group",
      "security_group",
      "listener",
      "vpc",
      "subnet",
      "api_gateway",
    ].includes(r.type),
  );
  const compute = resources.filter((r) =>
    [
      "ecs_cluster",
      "ecs_service",
      "task_definition",
      "ec2_instance",
      "lambda_function",
      "iam_role",
    ].includes(r.type),
  );
  const storage = resources.filter((r) =>
    [
      "ecr",
      "s3",
      "s3_bucket",
      "rds",
      "rds_instance",
      "dynamodb_table",
      "ebs_volume",
    ].includes(r.type),
  );
  const monitoring = resources.filter((r) =>
    ["logs", "log_group", "cloudwatch_alarm", "dashboard"].includes(r.type),
  );
  const other = resources.filter(
    (r) => ![...networking, ...compute, ...storage, ...monitoring].includes(r),
  );

  return (
    <div className="space-y-6">
      {/* Summary Banner */}
      <Card padding="lg">
        <div className="flex items-center justify-between flex-wrap gap-4">
          <div className="flex items-center gap-3">
            <div className="rounded-lg bg-[var(--accent-purple)]/10 p-2.5">
              <Cloud className="h-5 w-5 text-[var(--accent-purple)]" />
            </div>
            <div>
              <h3 className="text-sm font-medium text-[var(--text-primary)]">
                Infrastructure Overview
              </h3>
              <p className="text-xs text-[var(--text-tertiary)]">
                {resources.length} resources • {region} •{" "}
                {deploymentType.replace(/_/g, " ").toUpperCase() || "Auto"}
              </p>
            </div>
          </div>
          {deploymentUrl && (
            <a
              href={deploymentUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-1 text-sm text-emerald-400 hover:underline"
            >
              <Globe className="h-4 w-4" />
              {deploymentUrl.replace(/^https?:\/\//, "")}
              <ExternalLink className="h-3 w-3" />
            </a>
          )}
        </div>
      </Card>

      {/* Resource Groups */}
      {compute.length > 0 && (
        <ResourceGroup
          title="Compute"
          icon={<Container className="h-4 w-4" />}
          resources={compute}
          copiedId={copiedId}
          onCopy={handleCopy}
        />
      )}

      {networking.length > 0 && (
        <ResourceGroup
          title="Networking"
          icon={<Network className="h-4 w-4" />}
          resources={networking}
          copiedId={copiedId}
          onCopy={handleCopy}
        />
      )}

      {storage.length > 0 && (
        <ResourceGroup
          title="Storage & Registry"
          icon={<HardDrive className="h-4 w-4" />}
          resources={storage}
          copiedId={copiedId}
          onCopy={handleCopy}
        />
      )}

      {monitoring.length > 0 && (
        <ResourceGroup
          title="Monitoring"
          icon={<Layers className="h-4 w-4" />}
          resources={monitoring}
          copiedId={copiedId}
          onCopy={handleCopy}
        />
      )}

      {other.length > 0 && (
        <ResourceGroup
          title="Other Resources"
          icon={<Box className="h-4 w-4" />}
          resources={other}
          copiedId={copiedId}
          onCopy={handleCopy}
        />
      )}
    </div>
  );
}

function ResourceGroup({
  title,
  icon,
  resources,
  copiedId,
  onCopy,
}: {
  title: string;
  icon: React.ReactNode;
  resources: ResourceEntry[];
  copiedId: string | null;
  onCopy: (text: string, id: string) => void;
}) {
  return (
    <div>
      <h3 className="flex items-center gap-2 text-sm font-medium text-[var(--text-secondary)] mb-3">
        {icon}
        {title}
        <span className="text-xs text-[var(--text-tertiary)]">
          ({resources.length})
        </span>
      </h3>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {resources.map((resource, i) => (
          <ResourceCard
            key={`${resource.type}-${i}`}
            resource={resource}
            copiedId={copiedId}
            onCopy={onCopy}
          />
        ))}
      </div>
    </div>
  );
}

const RESOURCE_ICONS: Record<
  string,
  React.ComponentType<{ className?: string }>
> = {
  ecs_cluster: Container,
  ecs_service: Container,
  task_definition: Container,
  alb: Network,
  nlb: Network,
  target_group: Network,
  listener: Network,
  ecr: HardDrive,
  s3: HardDrive,
  s3_bucket: HardDrive,
  rds: Database,
  rds_instance: Database,
  dynamodb_table: Database,
  security_group: Shield,
  logs: Layers,
  log_group: Layers,
  cloudwatch_alarm: Layers,
  api_gateway: Globe,
  iam_role: Shield,
  ec2_instance: Server,
};

function ResourceCard({
  resource,
  copiedId,
  onCopy,
}: {
  resource: ResourceEntry;
  copiedId: string | null;
  onCopy: (text: string, id: string) => void;
}) {
  const typeLabel = resource.type.replace(/_/g, " ").toUpperCase();
  const ResourceIcon = RESOURCE_ICONS[resource.type] || Box;
  const identifier =
    resource.id ||
    resource.arn ||
    resource.uri ||
    resource.dns_name ||
    resource.name ||
    "";
  const shortId =
    identifier.length > 50 ? "..." + identifier.slice(-45) : identifier;
  const cardId = `${resource.type}-${resource.name || identifier}`;

  return (
    <Card padding="none" hover className="overflow-hidden">
      <div className="p-3">
        <div className="flex items-start justify-between gap-2">
          <div className="flex items-start gap-2.5 min-w-0">
            <div className="rounded-md bg-[var(--background-tertiary)] p-1.5 mt-0.5">
              <ResourceIcon className="h-3.5 w-3.5 text-[var(--text-secondary)]" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <p className="text-xs font-medium text-[var(--text-primary)] truncate">
                  {resource.name || typeLabel}
                </p>
                <Badge variant="neutral" className="text-[9px] shrink-0">
                  {typeLabel}
                </Badge>
              </div>
              {identifier && identifier !== resource.name && (
                <div className="flex items-center gap-1 mt-1">
                  <p
                    className="text-[10px] font-mono text-[var(--text-tertiary)] truncate"
                    title={identifier}
                  >
                    {shortId}
                  </p>
                  <button
                    onClick={() => onCopy(identifier, cardId)}
                    className="text-[var(--text-tertiary)] hover:text-[var(--text-secondary)] transition-colors shrink-0"
                    title="Copy"
                  >
                    {copiedId === cardId ? (
                      <Check className="h-3 w-3 text-emerald-400" />
                    ) : (
                      <Copy className="h-3 w-3" />
                    )}
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </Card>
  );
}

ApplicationResourcesTab.displayName = "ApplicationResourcesTab";
