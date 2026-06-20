"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Card } from "@/components/ui/card";
import { Badge, type BadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { Application, Deployment, DeploymentStatus } from "@/types";
import { adaptDeploymentLogsResponse } from "@/lib/data/adapters";
import { useApplicationEvents, type ApplicationEventMessage } from "@/hooks";
import {
  CheckCircle,
  XCircle,
  Loader2,
  Clock,
  RotateCcw,
  Filter,
  GitBranch,
  GitCommit,
  ExternalLink,
  ChevronDown,
  ChevronRight,
  Terminal,
  AlertTriangle,
  Rocket,
  Play,
} from "lucide-react";

interface ApplicationDeploymentsTabProps {
  application: Application;
  deployments: Deployment[];
}

function isActiveStatus(status: DeploymentStatus): boolean {
  return [
    "pending",
    "applying",
    "in_progress",
    "deploying",
    "building",
    "starting",
    "redeploying_env",
    "stabilizing",
    "pending_approval",
  ].includes(status);
}

function isSuccessStatus(status: DeploymentStatus): boolean {
  return ["succeeded", "completed"].includes(status);
}

function isPausedStatus(status: DeploymentStatus): boolean {
  return status === "pending_approval";
}

/**
 * Enhanced Deployments tab with real-time updates, commit-based naming,
 * live logs per deployment, green highlight for running deployment,
 * and rollback support.
 */
export function ApplicationDeploymentsTab({
  application,
  deployments: initialDeployments,
}: ApplicationDeploymentsTabProps) {
  const router = useRouter();
  const [statusFilter, setStatusFilter] = React.useState<
    DeploymentStatus | "all"
  >("all");
  const [deployments, setDeployments] =
    React.useState<Deployment[]>(initialDeployments);
  const [expandedLogs, setExpandedLogs] = React.useState<string | null>(null);
  const [deploymentLogs, setDeploymentLogs] = React.useState<
    Record<string, string[]>
  >({});
  const [logsLoading, setLogsLoading] = React.useState<Record<string, boolean>>(
    {},
  );
  const fetchDeployments = React.useCallback(async () => {
    try {
      const res = await fetch(
        `/api/applications/${application.appId}/deployments?limit=20`,
        {
          cache: "no-store",
        },
      );
      if (res.ok) {
        const data = await res.json();
        const list = Array.isArray(data?.deployments) ? data.deployments : [];
        setDeployments(list);
      }
    } catch {
      /* ignore polling errors */
    }
  }, [application.appId]);

  const deploymentsList = deployments;

  // Find the currently running deployment (latest succeeded with a URL)
  const runningDeploymentId = React.useMemo(() => {
    const running = deploymentsList.find((d) => isActiveStatus(d.status));
    return running?.deploymentId || running?.deployment_id || null;
  }, [deploymentsList]);

  // Background reconciliation fallback. The app websocket updates the list
  // immediately; this slower poll just heals missed events or reconnect gaps.
  React.useEffect(() => {
    fetchDeployments();
    const interval = setInterval(fetchDeployments, 15000);
    return () => clearInterval(interval);
  }, [fetchDeployments]);

  const handleApplicationEvent = React.useCallback(
    (event: ApplicationEventMessage) => {
      const deploymentId = event.deployment_id;
      if (!event?.type) return;

      if (event.type === "app_deployment_started") {
        void fetchDeployments();
        return;
      }

      if (event.type === "app_deployment_completed") {
        void fetchDeployments();
        return;
      }

      if (event.type !== "app_status_update" || !deploymentId) {
        return;
      }

      let found = false;
      setDeployments((prev) =>
        prev.map((deployment) => {
          const depId = deployment.deploymentId || deployment.deployment_id;
          if (depId !== deploymentId) return deployment;
          found = true;
          return {
            ...deployment,
            status: (event.status as DeploymentStatus) || deployment.status,
            progress:
              typeof event.progress === "number"
                ? event.progress
                : deployment.progress,
            currentStep: event.current_step || deployment.currentStep,
          };
        }),
      );

      if (!found) {
        void fetchDeployments();
      }
    },
    [fetchDeployments],
  );

  useApplicationEvents({
    appId: application.appId,
    onEvent: handleApplicationEvent,
  });

  // Auto-expand logs for active deployments
  React.useEffect(() => {
    const active = deploymentsList.find((d) => isActiveStatus(d.status));
    if (active) {
      const id = active.deploymentId || active.deployment_id;
      if (id && expandedLogs !== id) {
        setExpandedLogs(id);
      }
    }
  }, [deploymentsList, expandedLogs]);

  // Fetch logs when a deployment is expanded
  React.useEffect(() => {
    if (!expandedLogs) return;

    const fetchLogs = async () => {
      try {
        setLogsLoading((prev) => ({ ...prev, [expandedLogs]: true }));
        const res = await fetch(
          `/api/deployments/${expandedLogs}/logs?limit=200`,
          {
            cache: "no-store",
          },
        );
        if (res.ok) {
          const canonical = adaptDeploymentLogsResponse(
            await res.json(),
            expandedLogs,
          );
          const lines = canonical.logs.map((entry) => {
            const timestamp = entry.timestamp || "";
            const level = (entry.level || "info").toUpperCase();
            const stage = entry.stage ? ` [${entry.stage}]` : "";
            return `[${timestamp}] [${level}]${stage} ${entry.message}`;
          });
          setDeploymentLogs((prev) => ({ ...prev, [expandedLogs]: lines }));
        }
      } catch {
        /* ignore */
      } finally {
        setLogsLoading((prev) => ({ ...prev, [expandedLogs]: false }));
      }
    };

    fetchLogs();

    // Poll logs for active deployment
    const deployment = deployments.find(
      (d) => (d.deploymentId || d.deployment_id) === expandedLogs,
    );
    if (deployment && isActiveStatus(deployment.status)) {
      const interval = setInterval(fetchLogs, 3000);
      return () => clearInterval(interval);
    }
  }, [expandedLogs, deployments]);

  const handleRollback = async (deploymentId: string) => {
    if (!confirm("Are you sure you want to rollback this deployment?")) return;
    try {
      await fetch(`/api/deployments/${deploymentId}/rollback`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
    } catch {
      /* ignore */
    }
  };

  const filteredDeployments = React.useMemo(() => {
    return deployments.filter(
      (d) => statusFilter === "all" || d.status === statusFilter,
    );
  }, [deployments, statusFilter]);

  const toggleLogs = (deploymentId: string) => {
    setExpandedLogs((prev) => (prev === deploymentId ? null : deploymentId));
  };

  return (
    <>
    <div className="space-y-4">
      {/* Filters */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-2">
          <Filter className="h-4 w-4 text-[var(--text-tertiary)]" />
          <select
            value={statusFilter}
            onChange={(e) =>
              setStatusFilter(e.target.value as DeploymentStatus | "all")
            }
            className="h-9 px-3 rounded-md border border-[var(--border-default)] bg-[var(--background-secondary)] text-sm text-[var(--text-primary)]"
            aria-label="Filter by status"
          >
            <option value="all">All Statuses</option>
            <option value="succeeded">Succeeded</option>
            <option value="failed">Failed</option>
            <option value="pending_approval">Awaiting Approval</option>
            <option value="partial">Partial</option>
            <option value="applying">In Progress</option>
            <option value="redeploying_env">Redeploying Env</option>
            <option value="building">Building</option>
            <option value="pending">Pending</option>
          </select>
          <span className="text-sm text-[var(--text-tertiary)]">
            {filteredDeployments.length} deployment
            {filteredDeployments.length !== 1 ? "s" : ""}
          </span>
        </div>
        <Link href={`/applications/${application.appId}/deploy`}>
          <Button size="sm">
            <Rocket className="h-3.5 w-3.5" />
            New Deployment
          </Button>
        </Link>
      </div>

      {/* Deployments List */}
      {filteredDeployments.length === 0 ? (
        <Card padding="lg">
          <div className="text-center py-8">
            <Clock className="h-8 w-8 text-[var(--text-tertiary)] mx-auto mb-3" />
            <p className="text-sm text-[var(--text-secondary)]">
              {deployments.length === 0
                ? "No deployments yet. Start your first deployment!"
                : "No deployments match the current filters"}
            </p>
          </div>
        </Card>
      ) : (
        <div className="space-y-3">
          {filteredDeployments.map((deployment) => {
            const depId =
              deployment.deploymentId || deployment.deployment_id || "";
            const isRunning = depId === runningDeploymentId;
            const isExpanded = expandedLogs === depId;
            const logs = deploymentLogs[depId] || [];
            const isLogLoading = logsLoading[depId] || false;

            return (
              <DeploymentCard
                key={depId}
                deployment={deployment}
                isRunning={isRunning}
                isExpanded={isExpanded}
                logs={logs}
                isLogLoading={isLogLoading}
                onOpen={() => router.push(`/deployments/${depId}`)}
                onToggleLogs={() => toggleLogs(depId)}
                onRollback={() => handleRollback(depId)}
              />
            );
          })}
        </div>
      )}
    </div>
    </>
  );
}

interface DeploymentCardProps {
  deployment: Deployment;
  isRunning: boolean;
  isExpanded: boolean;
  logs: string[];
  isLogLoading: boolean;
  onOpen: () => void;
  onToggleLogs: () => void;
  onRollback: () => void;
}

function DeploymentCard({
  deployment,
  isRunning,
  isExpanded,
  logs,
  isLogLoading,
  onOpen,
  onToggleLogs,
  onRollback,
}: DeploymentCardProps) {
  const statusVariant = getDeploymentStatusVariant(deployment.status);
  const isActive = isActiveStatus(deployment.status);
  const isSuccess = isSuccessStatus(deployment.status);
  const isFailed = deployment.status === "failed";
  const isPartial = deployment.status === "partial";
  const isPaused = isPausedStatus(deployment.status);
  const isRolledBack = deployment.status === "rolled_back";
  const commitSha = deployment.commitSha || deployment.commit_sha || "";
  const logsEndRef = React.useRef<HTMLDivElement>(null);

  // Auto-scroll logs
  React.useEffect(() => {
    if (isExpanded && logsEndRef.current) {
      logsEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [logs.length, isExpanded]);

  return (
    <div
      role="button"
      tabIndex={0}
      onClick={onOpen}
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          onOpen();
        }
      }}
      className={`rounded-xl border transition-all duration-200 ${
        isRunning
          ? "border-emerald-500/60 bg-emerald-500/[0.03] shadow-[0_0_15px_rgba(16,185,129,0.08)]"
          : isFailed
            ? "border-red-500/30 bg-red-500/[0.02]"
            : "border-[var(--border-default)] bg-[var(--background-secondary)]"
      } cursor-pointer`}
    >
      {/* Main Row */}
      <div className="flex items-center justify-between p-4">
        <div className="flex items-center gap-4 min-w-0 flex-1">
          <DeploymentStatusIcon
            status={deployment.status}
            className="h-5 w-5 flex-shrink-0"
          />
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2 flex-wrap">
              <p className="text-sm font-medium text-[var(--text-primary)] truncate max-w-xs">
                {getDeploymentName(deployment)}
              </p>
              {deployment.version && (
                <Badge variant="neutral" className="text-[10px]">
                  v{deployment.version}
                </Badge>
              )}
              <Badge variant={statusVariant} dot={isActive}>
                {deployment.status}
              </Badge>
              {isRunning && (
                <Badge
                  variant="success"
                  className="text-[10px] font-semibold uppercase tracking-wider animate-pulse"
                >
                  Live
                </Badge>
              )}
              {isRolledBack && (
                <Badge variant="warning" className="text-[10px]">
                  Rolled Back
                </Badge>
              )}
            </div>
            <div className="flex items-center gap-3 text-xs text-[var(--text-tertiary)] mt-1 flex-wrap">
              {deployment.branch && (
                <span className="flex items-center gap-1">
                  <GitBranch className="h-3 w-3" />
                  {deployment.branch}
                </span>
              )}
              {commitSha && (
                <span className="flex items-center gap-1 font-mono">
                  <GitCommit className="h-3 w-3" />
                  {commitSha.slice(0, 7)}
                </span>
              )}
              {deployment.trigger && (
                <span className="capitalize">
                  {deployment.trigger.replace(/_/g, " ")}
                </span>
              )}
              {deployment.deployment_type && (
                <span>{deployment.deployment_type.replace(/_/g, " ")}</span>
              )}
              <span>•</span>
              <span>{deployment.awsRegion || "us-east-1"}</span>
              <span>•</span>
              <span>
                {getRelativeTime(
                  deployment.startTime || deployment.created_at || "",
                )}
              </span>
              {deployment.endTime && (
                <>
                  <span>•</span>
                  <span>
                    {getDuration(deployment.startTime, deployment.endTime)}
                  </span>
                </>
              )}
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2 ml-4 flex-shrink-0">
          {isSuccess && deployment.url && (
            <a
              href={deployment.url}
              target="_blank"
              rel="noopener noreferrer"
              onClick={(event) => event.stopPropagation()}
              className="text-[var(--text-tertiary)] hover:text-emerald-400 transition-colors"
              title="Open deployed URL"
            >
              <ExternalLink className="h-4 w-4" />
            </a>
          )}
          {isFailed && (
            <Button
              variant="secondary"
              size="sm"
              className="text-xs text-red-400"
              onClick={(event) => {
                event.stopPropagation();
                onRollback();
              }}
            >
              <RotateCcw className="h-3 w-3" />
              Rollback
            </Button>
          )}
          <Button
            variant="ghost"
            size="sm"
            className="text-xs"
            onClick={(event) => {
              event.stopPropagation();
              onToggleLogs();
            }}
            title={isExpanded ? "Hide logs" : "Show logs"}
          >
            <Terminal className="h-3 w-3" />
            Logs
            {isExpanded ? (
              <ChevronDown className="h-3 w-3" />
            ) : (
              <ChevronRight className="h-3 w-3" />
            )}
          </Button>
          <Button
            asChild
            variant="ghost"
            size="sm"
            className="text-xs"
            onClick={(event) => event.stopPropagation()}
          >
            <Link
              href={`/deployments/${deployment.deploymentId || deployment.deployment_id}`}
            >
              Open
            </Link>
          </Button>
        </div>
      </div>

      {/* Progress Bar for Active Deployments */}
      {isActive && deployment.progress !== undefined && (
        <div className="px-4 pb-3">
          <div className="h-1.5 bg-[var(--background-tertiary)] rounded-full overflow-hidden">
            <div
              className="h-full bg-gradient-to-r from-[var(--accent-blue)] to-[var(--accent-purple)] transition-all duration-500"
              style={{ width: `${deployment.progress}%` }}
            />
          </div>
          <p className="text-xs text-[var(--text-tertiary)] mt-1">
            {deployment.progress}% complete
            {deployment.currentStep && ` - ${deployment.currentStep}`}
          </p>
        </div>
      )}

      {/* Approval Required Banner */}
      {isPaused && (
        <div className="px-4 pb-3">
          <div className="p-3 rounded-lg bg-[var(--status-warning-bg)] border border-[var(--status-warning)]/30">
            <div className="flex items-start gap-2">
              <AlertTriangle className="h-4 w-4 text-[var(--status-warning)] mt-0.5 flex-shrink-0" />
              <div className="flex-1">
                <p className="text-xs font-semibold text-[var(--text-primary)] mb-1">
                  Approval Required
                </p>
                <p className="text-xs text-[var(--text-secondary)]">
                  {deployment.approval_reason || "Cost threshold exceeded"}
                </p>
                {deployment.cost_estimate?.total_cost != null && (
                  <p className="text-xs text-[var(--status-warning)] mt-1">
                    Estimated cost: $
                    {deployment.cost_estimate.total_cost.toFixed(2)}/mo
                  </p>
                )}
                <div className="flex gap-2 mt-2">
                  <Button
                    size="sm"
                    className="text-xs bg-[var(--accent-purple)] hover:bg-[var(--accent-purple)]/90 text-white"
                    onClick={async (event) => {
                      event.stopPropagation();
                      try {
                        const depId =
                          deployment.deploymentId || deployment.deployment_id;
                        await fetch(`/api/deployments/${depId}/approve`, {
                          method: "POST",
                          headers: { "Content-Type": "application/json" },
                          body: JSON.stringify({ approved: true }),
                        });
                      } catch {
                        /* ignore */
                      }
                    }}
                  >
                    <Play className="h-3 w-3" /> Approve & Deploy
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    className="text-xs text-red-400"
                    onClick={async (event) => {
                      event.stopPropagation();
                      try {
                        const depId =
                          deployment.deploymentId || deployment.deployment_id;
                        await fetch(`/api/deployments/${depId}/reject`, {
                          method: "POST",
                          headers: { "Content-Type": "application/json" },
                          body: JSON.stringify({ approved: false }),
                        });
                      } catch {
                        /* ignore */
                      }
                    }}
                  >
                    <XCircle className="h-3 w-3" /> Reject
                  </Button>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Error Details for Failed Deployments */}
      {isFailed && deployment.errorDetails && (
        <div className="px-4 pb-3">
          <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/20">
            <div className="flex items-start gap-2">
              <AlertTriangle className="h-4 w-4 text-red-400 mt-0.5 flex-shrink-0" />
              <div>
                <p className="text-xs font-medium text-red-400 mb-1">
                  Deployment Failed
                </p>
                <p className="text-xs text-red-300/80">
                  {deployment.errorDetails}
                </p>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Partial Deployment Warning */}
      {isPartial && (
        <div className="px-4 pb-3">
          <div className="p-3 rounded-lg bg-[var(--status-warning-bg)] border border-[var(--status-warning)]/30">
            <div className="flex items-start gap-2">
              <AlertTriangle className="h-4 w-4 text-[var(--status-warning)] mt-0.5 flex-shrink-0" />
              <div>
                <p className="text-xs font-semibold text-[var(--text-primary)] mb-1">
                  Partial Deployment
                </p>
                <p className="text-xs text-[var(--text-secondary)]">
                  Some components deployed successfully, others failed.
                </p>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Expandable Live Logs */}
      {isExpanded && (
        <div className="border-t border-[var(--border-default)]">
          <div className="bg-[#0d1117] rounded-b-xl overflow-hidden">
            {/* Logs Header */}
            <div className="px-3 py-2 border-b border-white/[0.06] flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Terminal className="h-3.5 w-3.5 text-emerald-400" />
                <span className="text-xs font-medium text-gray-400">
                  Deployment Logs
                </span>
                {isActive && (
                  <span className="flex items-center gap-1">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                    <span className="text-[10px] text-emerald-400 font-medium">
                      LIVE
                    </span>
                  </span>
                )}
              </div>
              <span className="text-[10px] text-gray-600">
                {logs.length} lines
              </span>
            </div>

            {/* Logs Content */}
            <div className="max-h-[300px] overflow-y-auto p-2 font-mono text-[11px] leading-[18px]">
              {isLogLoading && logs.length === 0 ? (
                <div className="flex items-center justify-center py-8">
                  <Loader2 className="h-4 w-4 animate-spin text-gray-500 mr-2" />
                  <span className="text-gray-500">Loading logs...</span>
                </div>
              ) : logs.length === 0 ? (
                <div className="flex items-center justify-center py-8">
                  <span className="text-gray-600">No logs available yet</span>
                </div>
              ) : (
                logs.map((log, i) => {
                  const level = getLogLevel(log);
                  return (
                    <div
                      key={i}
                      className={`flex gap-0 px-1 py-[2px] rounded-sm ${
                        level === "error"
                          ? "bg-red-500/[0.06]"
                          : level === "warn"
                            ? "bg-amber-500/[0.04]"
                            : ""
                      }`}
                    >
                      <span className="text-gray-600 select-none w-7 text-right shrink-0 mr-2">
                        {i + 1}
                      </span>
                      <span
                        className={`break-all whitespace-pre-wrap ${
                          level === "error"
                            ? "text-red-300"
                            : level === "warn"
                              ? "text-amber-200"
                              : level === "aws"
                                ? "text-cyan-300"
                                : "text-gray-300"
                        }`}
                      >
                        {log}
                      </span>
                    </div>
                  );
                })
              )}
              <div ref={logsEndRef} />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

/**
 * Get deployment name from commit message.
 * Falls back to trigger type or generic label.
 */
function getDeploymentName(deployment: Deployment): string {
  const commitMsg = deployment.commitMessage || deployment.commit_message;
  if (commitMsg && commitMsg.trim()) {
    // Truncate long commit messages
    const msg = commitMsg.trim();
    return msg.length > 80 ? msg.slice(0, 77) + "..." : msg;
  }

  // Fallback based on trigger
  switch (deployment.trigger) {
    case "webhook":
      return "Auto Deploy (Push)";
    case "env_vars_update":
      return "Environment Variables Update";
    case "auto_rollback":
      return "Automatic Rollback";
    default:
      return "Manual Deployment";
  }
}

function getLogLevel(log: string): string {
  if (log.includes("[ERROR]") || log.includes("[ERR]")) return "error";
  if (log.includes("[WARN]") || log.includes("[WRN]")) return "warn";
  if (log.includes("[AWS]")) return "aws";
  return "info";
}

function getDeploymentStatusVariant(status: DeploymentStatus): BadgeVariant {
  switch (status) {
    case "succeeded":
    case "completed":
      return "success";
    case "applying":
    case "pending":
    case "building":
    case "deploying":
    case "in_progress":
    case "starting":
    case "redeploying_env":
    case "stabilizing":
      return "info";
    case "pending_approval":
      return "warning";
    case "failed":
      return "error";
    case "partial":
      return "warning";
    case "rolled_back":
    case "rolling_back":
      return "warning";
    default:
      return "neutral";
  }
}

function DeploymentStatusIcon({
  status,
  className,
}: {
  status: DeploymentStatus;
  className?: string;
}) {
  const colorClass = getStatusIconColor(status);
  const combinedClassName = `${className || ""} ${colorClass}`.trim();

  switch (status) {
    case "succeeded":
    case "completed":
      return <CheckCircle className={combinedClassName} />;
    case "applying":
    case "pending":
    case "building":
    case "deploying":
    case "in_progress":
    case "starting":
    case "redeploying_env":
    case "stabilizing":
      return <Loader2 className={combinedClassName} />;
    case "pending_approval":
      return <AlertTriangle className={combinedClassName} />;
    case "failed":
      return <XCircle className={combinedClassName} />;
    case "partial":
      return <AlertTriangle className={combinedClassName} />;
    case "rolled_back":
    case "rolling_back":
      return <RotateCcw className={combinedClassName} />;
    default:
      return <Clock className={combinedClassName} />;
  }
}

function getStatusIconColor(status: DeploymentStatus): string {
  switch (status) {
    case "succeeded":
    case "completed":
      return "text-emerald-400";
    case "applying":
    case "pending":
    case "building":
    case "deploying":
    case "in_progress":
    case "starting":
    case "redeploying_env":
    case "stabilizing":
      return "text-blue-400 animate-spin";
    case "pending_approval":
      return "text-amber-400";
    case "failed":
      return "text-red-400";
    case "partial":
      return "text-amber-400";
    case "rolled_back":
    case "rolling_back":
      return "text-amber-400";
    default:
      return "text-[var(--text-tertiary)]";
  }
}

function getRelativeTime(dateString: string): string {
  if (!dateString) return "";
  const date = new Date(dateString);
  if (isNaN(date.getTime())) return "";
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

function getDuration(startTime: string, endTime: string): string {
  if (!startTime || !endTime) return "";
  const start = new Date(startTime);
  const end = new Date(endTime);
  if (isNaN(start.getTime()) || isNaN(end.getTime())) return "";
  const diffMs = end.getTime() - start.getTime();
  const diffSecs = Math.floor(diffMs / 1000);
  const diffMins = Math.floor(diffSecs / 60);

  if (diffSecs < 60) return `${diffSecs}s`;
  if (diffMins < 60) return `${diffMins}m ${diffSecs % 60}s`;
  return `${Math.floor(diffMins / 60)}h ${diffMins % 60}m`;
}

ApplicationDeploymentsTab.displayName = "ApplicationDeploymentsTab";
