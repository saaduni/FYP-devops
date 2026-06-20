'use client';

import * as React from 'react';
import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';
import { 
  Search, 
  Download, 
  ArrowDown, 
  X,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Info,
  ExternalLink,
  Copy,
  Check,
  DollarSign
} from 'lucide-react';
import { ApprovalActionButtons } from '../ApprovalActionButtons';

export type DeploymentPhase = 'configure' | 'deploying' | 'completed' | 'failed';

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

interface DeploymentLogsPanelProps {
  progress: DeploymentProgress;
  phase: DeploymentPhase;
  onViewApplication?: () => void;
  onRetry?: () => void;
  /**
   * Surfaces an inline approve/reject card above the live logs while the
   * deployment is paused at the cost-approval gate. Cleared by the parent
   * when the next WebSocket status update retires the gate.
   */
  approval?: {
    deploymentId: string;
    message: string;
    onResolved?: () => void;
  };
}

/**
 * Deployment logs panel shown during and after deployment
 */
export function DeploymentLogsPanel({
  progress,
  phase,
  onViewApplication,
  onRetry,
  approval,
}: DeploymentLogsPanelProps) {
  const [searchQuery, setSearchQuery] = React.useState('');
  const [autoScroll, setAutoScroll] = React.useState(true);
  const [copied, setCopied] = React.useState(false);
  const logContainerRef = React.useRef<HTMLDivElement>(null);

  // Auto-scroll to bottom when new logs arrive
  React.useEffect(() => {
    if (autoScroll && logContainerRef.current) {
      logContainerRef.current.scrollTop = logContainerRef.current.scrollHeight;
    }
  }, [progress?.logs, autoScroll]);

  // Filter logs based on search
  const filteredLogs = React.useMemo(() => {
    const logs = progress?.logs || [];
    if (!searchQuery) return logs;
    const query = searchQuery.toLowerCase();
    return logs.filter((log) =>
      log.message.toLowerCase().includes(query)
    );
  }, [progress?.logs, searchQuery]);

  // Handle scroll to detect manual scrolling
  const handleScroll = () => {
    if (!logContainerRef.current) return;
    const { scrollTop, scrollHeight, clientHeight } = logContainerRef.current;
    const isAtBottom = scrollHeight - scrollTop - clientHeight < 50;
    if (!isAtBottom && autoScroll) {
      setAutoScroll(false);
    }
  };

  // Download logs
  const handleDownload = () => {
    const logs = progress?.logs || [];
    const content = logs
      .map((log) => `${log.timestamp} [${log.level.toUpperCase()}] ${log.message}`)
      .join('\n');
    const blob = new Blob([content], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `deployment-logs-${new Date().toISOString()}.txt`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  // Copy logs to clipboard
  const handleCopy = async () => {
    const logs = progress?.logs || [];
    const content = logs
      .map((log) => `${log.timestamp} [${log.level.toUpperCase()}] ${log.message}`)
      .join('\n');
    await navigator.clipboard.writeText(content);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="flex flex-col h-full">
      {/* Header with tabs */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-border-default bg-background-secondary">
        <div className="flex items-center gap-4">
          <h3 className="text-sm font-medium text-foreground">
            Deploy Logs
          </h3>
          {phase === 'deploying' && (
            <span className="flex items-center gap-1.5 text-xs text-accent-blue">
              <span className="w-2 h-2 rounded-full bg-accent-blue animate-pulse" />
              Live
            </span>
          )}
        </div>

        {/* Status Badge */}
        <StatusBadge phase={phase} />
      </div>

      {/* Search and Actions Bar */}
      <div className="flex items-center gap-3 px-4 py-2 border-b border-border-default bg-background-tertiary">
        <div className="relative flex-1 max-w-xs">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-foreground-tertiary" />
          <input
            type="text"
            placeholder="Search logs..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full h-8 pl-9 pr-8 rounded-md border border-border-default bg-background-secondary text-sm text-foreground placeholder:text-foreground-tertiary focus:outline-none focus:ring-1 focus:ring-accent-blue"
          />
          {searchQuery && (
            <button
              onClick={() => setSearchQuery('')}
              className="absolute right-2 top-1/2 -translate-y-1/2 text-foreground-tertiary hover:text-foreground-secondary"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>

        <div className="flex items-center gap-1">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              setAutoScroll(true);
              if (logContainerRef.current) {
                logContainerRef.current.scrollTop = logContainerRef.current.scrollHeight;
              }
            }}
            className={cn(
              'h-8',
              autoScroll && 'bg-background-hover'
            )}
          >
            <ArrowDown className="h-4 w-4" />
          </Button>
          <Button variant="ghost" size="sm" onClick={handleCopy} className="h-8">
            {copied ? <Check className="h-4 w-4" /> : <Copy className="h-4 w-4" />}
          </Button>
          <Button variant="ghost" size="sm" onClick={handleDownload} className="h-8">
            <Download className="h-4 w-4" />
          </Button>
        </div>
      </div>

      {/* Approval Gate Card — sits between the toolbar and the log
          stream so the user can act without scrolling. Only visible while
          a `pending_approval` WS message is current. Themed with
          status-warning tokens to match the rest of the application. */}
      {approval && (
        <div className="px-4 py-3 border-b border-[var(--status-warning)]/30 bg-[var(--status-warning-bg)]">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <div className="flex items-start gap-3 flex-1 min-w-0">
              <div className="h-8 w-8 rounded-full bg-[var(--status-warning)]/15 flex items-center justify-center flex-shrink-0">
                <DollarSign className="h-4 w-4 text-[var(--status-warning)]" />
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-sm font-semibold text-[var(--text-primary)]">
                  Approval required to continue
                </p>
                <p className="text-xs text-[var(--text-secondary)] mt-0.5">
                  {approval.message ||
                    'Estimated cost exceeds your threshold. Approve to resume the pipeline, or reject to cancel this deployment.'}
                </p>
              </div>
            </div>
            <ApprovalActionButtons
              deploymentId={approval.deploymentId}
              size="sm"
              refreshOnSuccess={false}
              onApproved={approval.onResolved}
              onRejected={approval.onResolved}
              className="sm:flex-shrink-0"
            />
          </div>
        </div>
      )}

      {/* Logs Container */}
      <div
        ref={logContainerRef}
        onScroll={handleScroll}
        className="flex-1 overflow-auto p-4 font-mono text-xs bg-background-primary"
      >
        {filteredLogs.length === 0 ? (
          <div className="flex items-center justify-center h-full text-foreground-tertiary">
            {(progress?.logs?.length || 0) === 0 ? 'Waiting for logs...' : 'No logs match your search'}
          </div>
        ) : (
          <div className="space-y-0.5">
            {filteredLogs.map((log, index) => (
              <LogLine key={index} log={log} />
            ))}
          </div>
        )}
      </div>

      {/* Footer with stats and actions */}
      <div className="flex items-center justify-between px-4 py-3 border-t border-border-default bg-background-secondary">
        <span className="text-xs text-foreground-tertiary">
          {filteredLogs.length} of {progress?.logs?.length || 0} log entries
        </span>

        {/* Completion Actions */}
        {phase === 'completed' && (
          <div className="flex items-center gap-3">
            <span className="text-xs text-status-success flex items-center gap-1.5">
              <CheckCircle2 className="h-3.5 w-3.5" />
              Redirecting to application...
            </span>
            <Button variant="secondary" size="sm" onClick={onViewApplication}>
              View Now
              <ExternalLink className="h-3.5 w-3.5 ml-1" />
            </Button>
          </div>
        )}

        {phase === 'failed' && (
          <div className="flex items-center gap-2">
            <Button variant="secondary" size="sm" onClick={onRetry}>
              Retry Deployment
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}

function formatLogTimestamp(raw: string): string {
  if (!raw) return '--:--:--';
  const d = new Date(raw);
  if (isNaN(d.getTime())) return raw.slice(0, 8);
  const hh = String(d.getHours()).padStart(2, '0');
  const mm = String(d.getMinutes()).padStart(2, '0');
  const ss = String(d.getSeconds()).padStart(2, '0');
  return `${hh}:${mm}:${ss}`;
}

function LogLine({ log }: { log: DeploymentLogEntry }) {
  const getLevelIcon = () => {
    switch (log.level) {
      case 'error':
        return <XCircle className="h-3.5 w-3.5 text-[var(--status-error)]" />;
      case 'warn':
        return <AlertTriangle className="h-3.5 w-3.5 text-[var(--status-warning)]" />;
      case 'success':
        return <CheckCircle2 className="h-3.5 w-3.5 text-[var(--status-success)]" />;
      default:
        return <Info className="h-3.5 w-3.5 text-[var(--text-tertiary)]" />;
    }
  };

  const getLevelColor = () => {
    switch (log.level) {
      case 'error':
        return 'text-[var(--status-error)]';
      case 'warn':
        return 'text-[var(--status-warning)]';
      case 'success':
        return 'text-[var(--status-success)]';
      default:
        return 'text-[var(--text-primary)]';
    }
  };

  return (
    <div className="flex items-start gap-3 py-1 px-2 rounded hover:bg-[var(--background-hover)] group leading-5">
      <span className="text-[var(--text-tertiary)] flex-shrink-0 select-none tabular-nums font-mono">
        {formatLogTimestamp(log.timestamp)}
      </span>
      <span className="flex-shrink-0 mt-0.5">{getLevelIcon()}</span>
      <span className={cn('flex-1 break-words whitespace-pre-wrap', getLevelColor())}>{log.message}</span>
    </div>
  );
}

function StatusBadge({ phase }: { phase: DeploymentPhase }) {
  switch (phase) {
    case 'deploying':
      return (
        <span className="flex items-center gap-1.5 px-2 py-1 rounded-full bg-accent-blue/10 text-xs text-accent-blue">
          <span className="w-1.5 h-1.5 rounded-full bg-accent-blue animate-pulse" />
          Deploying
        </span>
      );
    case 'completed':
      return (
        <span className="flex items-center gap-1.5 px-2 py-1 rounded-full bg-status-success/10 text-xs text-status-success">
          <CheckCircle2 className="h-3.5 w-3.5" />
          Completed
        </span>
      );
    case 'failed':
      return (
        <span className="flex items-center gap-1.5 px-2 py-1 rounded-full bg-status-error/10 text-xs text-status-error">
          <XCircle className="h-3.5 w-3.5" />
          Failed
        </span>
      );
    default:
      return null;
  }
}
