"use client";

import * as React from "react";
import Link from "next/link";
import {
  CheckCircle,
  XCircle,
  Loader2,
  Rocket,
  X,
  ExternalLink,
} from "lucide-react";
import { useApplicationEvents, type ApplicationEventMessage } from "@/hooks";
import { toast } from "@/components/toast";

interface DeploymentStatusBannerProps {
  appId: string;
  /** deployment_id returned by the redeploy API call */
  deploymentId: string;
  /** human-readable label shown in the banner */
  label?: string;
  onDismiss: () => void;
}

type BannerStatus =
  | "pending"
  | "in_progress"
  | "succeeded"
  | "completed"
  | "failed"
  | "redeploying_env";

function isTerminal(status: BannerStatus) {
  return (
    status === "succeeded" ||
    status === "completed" ||
    status === "failed"
  );
}

function isSuccess(status: BannerStatus) {
  return status === "succeeded" || status === "completed";
}

/**
 * Bottom-right fixed banner that subscribes to real-time WebSocket events
 * for a specific deployment and shows live progress details.
 * Colored in premium solid purple with no progress bars.
 */
export function DeploymentStatusBanner({
  appId,
  deploymentId,
  label = "Redeployment",
  onDismiss,
}: DeploymentStatusBannerProps) {
  const [status, setStatus] = React.useState<BannerStatus>("pending");
  const [currentStep, setCurrentStep] = React.useState<string>(
    "Queued — waiting to start…"
  );
  const [autoDismissed, setAutoDismissed] = React.useState(false);
  const toastFiredRef = React.useRef(false);

  // Trigger toast notification on completion and auto-dismiss after 8 seconds
  React.useEffect(() => {
    if (isTerminal(status) && !toastFiredRef.current) {
      toastFiredRef.current = true;
      const ok = isSuccess(status);
      if (ok) {
        toast.success(`Deployment Completed!`, {
          description: `The application deployment succeeded.`,
        });
      } else {
        toast.error(`Deployment Failed`, {
          description: `The application deployment failed. View details for logs.`,
        });
      }

      const t = setTimeout(() => {
        setAutoDismissed(true);
        onDismiss();
      }, 8000);
      return () => clearTimeout(t);
    }
  }, [status, onDismiss]);

  const handleApplicationEvent = React.useCallback(
    (event: ApplicationEventMessage) => {
      if (!event?.type) return;

      const isForThisDeployment =
        event.deployment_id === deploymentId ||
        (event.type === "app_deployment_started" &&
          event.deployment_id === deploymentId);

      if (!isForThisDeployment) return;

      if (
        event.type === "app_status_update" ||
        event.type === "app_deployment_started" ||
        event.type === "app_deployment_completed"
      ) {
        if (event.status) {
          setStatus(event.status as BannerStatus);
        }
        if (event.current_step) {
          setCurrentStep(event.current_step);
        }

        // Deployment started
        if (event.type === "app_deployment_started") {
          setStatus("in_progress");
          setCurrentStep(event.current_step || "Deployment started…");
        }
        // Deployment completed
        if (event.type === "app_deployment_completed") {
          setStatus(event.status === "failed" ? "failed" : "succeeded");
          if (event.current_step) {
            setCurrentStep(event.current_step);
          }
        }
      }
    },
    [deploymentId]
  );

  useApplicationEvents({
    appId,
    onEvent: handleApplicationEvent,
  });

  if (autoDismissed) return null;

  const done = isTerminal(status);
  const ok = isSuccess(status);

  return (
    <div
      className="fixed bottom-5 right-5 z-[9999] w-80 rounded-xl border border-purple-400/40 bg-[#7c3aed] text-white shadow-2xl transition-all duration-300 p-4 space-y-3"
      style={{ backdropFilter: "blur(8px)" }}
    >
      {/* Header */}
      <div className="flex items-start gap-3">
        {/* Status Icon */}
        <div className="flex-shrink-0 mt-0.5">
          {done ? (
            ok ? (
              <CheckCircle className="h-5 w-5 text-emerald-300" />
            ) : (
              <XCircle className="h-5 w-5 text-red-300" />
            )
          ) : (
            <Loader2 className="h-5 w-5 text-purple-200 animate-spin" />
          )}
        </div>

        {/* Title & Details */}
        <div className="flex-1 min-w-0">
          <p className="text-sm font-semibold text-white truncate flex items-center gap-1.5">
            <Rocket className="h-4 w-4 text-purple-200" />
            {label}
          </p>
          <p className="text-xs text-purple-100 mt-1 line-clamp-3 leading-relaxed">
            {done
              ? ok
                ? "Deployment succeeded ✓"
                : "Deployment failed"
              : currentStep}
          </p>
        </div>

        {/* Close Button */}
        <button
          onClick={onDismiss}
          className="p-1 rounded text-purple-200 hover:text-white transition-colors flex-shrink-0"
          title="Dismiss"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Footer Details */}
      <div className="flex items-center justify-between border-t border-purple-400/30 pt-2 text-xs">
        <span className="inline-flex items-center gap-1 text-[10px] font-medium uppercase tracking-wider bg-white/10 px-2 py-0.5 rounded-full text-white">
          {!done && (
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
          )}
          {status.replace(/_/g, " ")}
        </span>

        <Link
          href={`/deployments/${deploymentId}`}
          className="inline-flex items-center gap-1 text-xs text-white hover:underline transition-colors"
        >
          View details
          <ExternalLink className="h-3.5 w-3.5" />
        </Link>
      </div>

      {done && (
        <p className="text-[10px] text-purple-200 text-center pt-1">
          This banner will dismiss automatically
        </p>
      )}
    </div>
  );
}

export default DeploymentStatusBanner;
