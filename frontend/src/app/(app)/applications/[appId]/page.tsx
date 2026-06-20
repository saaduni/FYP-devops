import { notFound } from "next/navigation";
import Link from "next/link";
import { PageContainer } from "@/components/layout/PageContainer";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { getApplication } from "@/lib/data/applications";
import { getApplicationDeployments } from "@/lib/data/deployments";
import { resolveDeploymentDisplay } from "@/lib/data";
import { DeploymentResumeBanner } from "@/components/deployments";
import { ApplicationDeploymentsTab } from "@/components/applications/detail/ApplicationDeploymentsTab";
import { ApplicationMonitoringTab } from "@/components/applications/detail/ApplicationMonitoringTab";
import { ApplicationResourcesTab } from "@/components/applications/detail/ApplicationResourcesTab";
import { ApplicationSettingsTab } from "@/components/applications/detail/ApplicationSettingsTab";
import { ApplicationEnvVarsTab } from "@/components/applications/detail/ApplicationEnvVarsTab";
import { ApplicationLiveLogs } from "@/components/applications/detail/ApplicationLiveLogs";
import { FullstackComponentsSection } from "@/components/applications/detail/FullstackComponentsSection";
import { ApplicationRealtimeBridge } from "@/components/applications/detail/ApplicationRealtimeBridge";
import {
  ArrowLeft,
  Rocket,
  Github,
  FileArchive,
  Clock,
  ExternalLink,
  Globe,
  RotateCw,
  Layers,
  Activity,
  Server,
  Terminal,
  Settings,
  Key,
} from "lucide-react";

interface ApplicationDetailPageProps {
  params: Promise<{ appId: string }>;
  searchParams?: Promise<{ tab?: string }>;
}

/**
 * Application Detail Page - Server Component
 * Displays application info with tabs for Deployments, Monitoring, Resources, Logs, Env Vars, Settings
 */
export default async function ApplicationDetailPage({
  params,
  searchParams,
}: ApplicationDetailPageProps) {
  const { appId } = await params;
  const resolvedSearchParams = searchParams ? await searchParams : undefined;
  const requestedTab = resolvedSearchParams?.tab;
  const defaultTab = [
    "deployments",
    "monitoring",
    "resources",
    "logs",
    "env-vars",
    "settings",
  ].includes(requestedTab || "")
    ? requestedTab
    : "deployments";

  let application;
  let deployments;

  try {
    [application, deployments] = await Promise.all([
      getApplication(appId),
      getApplicationDeployments(appId, 20).catch(() => []),
    ]);
  } catch (error) {
    // Only render the 404 page when the backend genuinely says the
    // application doesn't exist. Network/timeout failures used to also fall
    // through here, which made transient backend slowness look like a
    // permanent 404 to the user.
    const message = error instanceof Error ? error.message : "";
    if (message === "Application not found") {
      notFound();
    }
    throw error;
  }

  const lastUpdated = getRelativeTime(application.updatedAt);

  // Canonical truth from the B1 summary. Everything below drives off of
  // this object instead of re-deriving per-component — no more "active"
  // vs "deploying" vs "applying" status drift between header, tabs, and
  // list rows.
  const display = resolveDeploymentDisplay(application);
  const deployedUrl = display.productionUrl ?? undefined;
  const isDeployed = !!deployedUrl;

  return (
    <PageContainer>
      <ApplicationRealtimeBridge appId={application.appId} />
      <div className="space-y-6">
        {/* Back Link */}
        <Link
          href="/applications"
          className="inline-flex items-center gap-1 text-sm text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition-colors"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Applications
        </Link>

        {/* Header */}
        <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-4">
          <div className="flex items-start gap-4">
            {/* Source Icon */}
            <div className="w-12 h-12 rounded-lg bg-[var(--background-tertiary)] flex items-center justify-center flex-shrink-0">
              {application.sourceType === "github" ? (
                <Github className="h-6 w-6 text-[var(--text-secondary)]" />
              ) : (
                <FileArchive className="h-6 w-6 text-[var(--text-secondary)]" />
              )}
            </div>

            <div>
              <div className="flex items-center gap-3 flex-wrap">
                <h1 className="text-2xl font-semibold text-foreground">
                  {application.name}
                </h1>
                <Badge variant="neutral">{application.techStack}</Badge>
                {!display.isEmpty && (
                  <Badge
                    variant={display.badge.variant}
                    dot={display.badge.live}
                  >
                    {display.label}
                  </Badge>
                )}
                {display.hasFailureBadge && !display.hasActiveDeployment && (
                  <Badge variant="error">Last run failed</Badge>
                )}
              </div>
              {application.description && (
                <p className="text-foreground-secondary mt-1 max-w-2xl">
                  {application.description}
                </p>
              )}
              {/* Quick Stats */}
              <div className="flex items-center gap-4 mt-3 text-sm text-[var(--text-tertiary)]">
                {application.sourceType === "github" &&
                  application.sourceRepo && (
                    <a
                      href={`https://github.com/${application.sourceRepo.owner}/${application.sourceRepo.repo}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="flex items-center gap-1 hover:text-[var(--accent-blue)] transition-colors"
                    >
                      <Github className="h-3.5 w-3.5" />
                      {application.sourceRepo.owner}/
                      {application.sourceRepo.repo}
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                {deployedUrl && (
                  <a
                    href={deployedUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="flex items-center gap-1 hover:text-emerald-400 transition-colors"
                  >
                    <Globe className="h-3.5 w-3.5" />
                    {deployedUrl.replace(/^https?:\/\//, "").slice(0, 40)}
                    <ExternalLink className="h-3 w-3" />
                  </a>
                )}
                <span className="flex items-center gap-1">
                  <Clock className="h-4 w-4" />
                  Updated {lastUpdated}
                </span>
              </div>
            </div>
          </div>

          {/* Actions */}
          <div className="flex items-center gap-2">
            <Link href={`/applications/${application.appId}/deploy`}>
              <Button>
                {isDeployed ? (
                  <>
                    <RotateCw className="h-4 w-4" />
                    Redeploy
                  </>
                ) : (
                  <>
                    <Rocket className="h-4 w-4" />
                    Deploy
                  </>
                )}
              </Button>
            </Link>
          </div>
        </div>

        {/* Mid-deploy resume / failure-recovery banner. Surfaces only when
            there's an active run to resume or a fresh failure to investigate,
            so the user never loses their place after navigating away. */}
        <DeploymentResumeBanner display={display} appName={application.name} />

        {/* Fullstack drill-in: renders nothing for single-component apps.
            For fullstack apps this shows one row per component (frontend,
            backend) with status + URL + a link into that component's
            own detail page. Sits above the tabs so users can jump into a
            component without scrolling through deployments first. */}
        <FullstackComponentsSection application={application} />

        {/* Tabs */}
        <Tabs defaultValue={defaultTab} className="w-full">
          <TabsList className="w-full justify-start">
            <TabsTrigger value="deployments">
              <Layers className="h-3.5 w-3.5 mr-1.5" />
              Deployments
            </TabsTrigger>
            <TabsTrigger value="monitoring">
              <Activity className="h-3.5 w-3.5 mr-1.5" />
              Monitoring
            </TabsTrigger>
            <TabsTrigger value="resources">
              <Server className="h-3.5 w-3.5 mr-1.5" />
              Resources
            </TabsTrigger>
            <TabsTrigger value="logs">
              <Terminal className="h-3.5 w-3.5 mr-1.5" />
              Logs
            </TabsTrigger>
            <TabsTrigger value="env-vars">
              <Key className="h-3.5 w-3.5 mr-1.5" />
              Env Vars
            </TabsTrigger>
            <TabsTrigger value="settings">
              <Settings className="h-3.5 w-3.5 mr-1.5" />
              Settings
            </TabsTrigger>
          </TabsList>

          <TabsContent value="deployments">
            <ApplicationDeploymentsTab
              application={application}
              deployments={deployments}
            />
          </TabsContent>

          <TabsContent value="monitoring">
            <ApplicationMonitoringTab
              appId={application.appId}
              display={display}
            />
          </TabsContent>

          <TabsContent value="resources">
            <ApplicationResourcesTab appId={application.appId} />
          </TabsContent>

          <TabsContent value="logs">
            <ApplicationLiveLogs appId={application.appId} />
          </TabsContent>

          <TabsContent value="env-vars">
            <ApplicationEnvVarsTab application={application} />
          </TabsContent>

          <TabsContent value="settings">
            <ApplicationSettingsTab application={application} />
          </TabsContent>
        </Tabs>
      </div>
    </PageContainer>
  );
}

function getRelativeTime(dateString: string): string {
  const date = new Date(dateString);
  const now = new Date();
  const diffMs = now.getTime() - date.getTime();
  const diffMins = Math.floor(diffMs / 60000);
  const diffHours = Math.floor(diffMins / 60);
  const diffDays = Math.floor(diffHours / 24);

  if (diffMins < 1) return "just now";
  if (diffMins < 60) return `${diffMins}m ago`;
  if (diffHours < 24) return `${diffHours}h ago`;
  if (diffDays < 7) return `${diffDays}d ago`;
  return date.toLocaleDateString();
}
