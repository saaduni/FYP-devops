'use client';

import * as React from 'react';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { wsManager } from '@/lib/websocket';
import { adaptDeploymentLogsResponse } from '@/lib/data/adapters';
import type {
  CanonicalDeploymentLogEntry,
  DeploymentStatus,
} from '@/types';
import {
  Search,
  Download,
  ArrowDown,
  ArrowUp,
  Filter,
  Wifi,
  WifiOff,
  Loader2,
  X,
  RadioTower,
} from 'lucide-react';

export interface LogViewerProps {
  deploymentId: string;
  /**
   * Seed logs rendered immediately on mount. Accepts either the canonical
   * entry shape (preferred) or the legacy `string[]` form for backward
   * compatibility with older pages. Strings are parsed heuristically.
   */
  initialLogs?: string[] | CanonicalDeploymentLogEntry[];
  /**
   * When true, the viewer will stream via WebSocket and, if that drops,
   * fall back automatically to REST polling every 3 seconds so a single
   * disconnected socket can never stall the log view.
   */
  streaming?: boolean;
  onSearch?: (query: string) => void;
  onDownload?: () => void;
}

type LogLevel = 'all' | 'info' | 'warn' | 'error' | 'debug';

interface ParsedLog {
  timestamp?: string;
  level: LogLevel;
  message: string;
  raw: string;
}

/**
 * Parse a log line to extract timestamp, level, and message
 */
function parseLogLine(line: string): ParsedLog {
  // Try to match common log formats
  // Format: [2024-01-15T10:30:00Z] [INFO] Message
  // Format: 2024-01-15 10:30:00 INFO Message
  // Format: INFO: Message
  
  const timestampRegex = /^\[?(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?)\]?\s*/;
  const levelRegex = /\[?(INFO|WARN|WARNING|ERROR|DEBUG|TRACE)\]?:?\s*/i;
  
  let timestamp: string | undefined;
  let level: LogLevel = 'info';
  let message = line;
  
  // Extract timestamp
  const timestampMatch = line.match(timestampRegex);
  if (timestampMatch) {
    timestamp = timestampMatch[1];
    message = message.slice(timestampMatch[0].length);
  }
  
  // Extract level
  const levelMatch = message.match(levelRegex);
  if (levelMatch) {
    const levelStr = levelMatch[1].toUpperCase();
    if (levelStr === 'WARN' || levelStr === 'WARNING') {
      level = 'warn';
    } else if (levelStr === 'ERROR') {
      level = 'error';
    } else if (levelStr === 'DEBUG' || levelStr === 'TRACE') {
      level = 'debug';
    } else {
      level = 'info';
    }
    message = message.slice(levelMatch[0].length);
  }
  
  // Check for error indicators in message
  if (level === 'info') {
    const lowerMessage = message.toLowerCase();
    if (lowerMessage.includes('error') || lowerMessage.includes('failed') || lowerMessage.includes('exception')) {
      level = 'error';
    } else if (lowerMessage.includes('warn') || lowerMessage.includes('warning')) {
      level = 'warn';
    }
  }
  
  return { timestamp, level, message: message.trim(), raw: line };
}

/**
 * Get color class for log level
 */
function getLevelColor(level: LogLevel): string {
  switch (level) {
    case 'error':
      return 'text-[var(--status-error)]';
    case 'warn':
      return 'text-[var(--status-warning)]';
    case 'debug':
      return 'text-[var(--text-tertiary)]';
    case 'info':
    default:
      return 'text-[var(--text-primary)]';
  }
}

/**
 * Normalize the two accepted `initialLogs` shapes into the string[] form
 * the viewer renders internally. Canonical entries are flattened to the
 * same `[ISO] [LEVEL] message` layout as the legacy shape so the rest of
 * the component stays unchanged.
 */
function seedFromInitial(
  initial: LogViewerProps['initialLogs'],
): string[] {
  if (!initial || initial.length === 0) return [];
  if (typeof initial[0] === 'string') return initial as string[];
  return (initial as CanonicalDeploymentLogEntry[]).map((entry) => {
    const ts = entry.timestamp || '';
    const lvl = (entry.level || 'info').toUpperCase();
    const stage = entry.stage ? ` [${entry.stage}]` : '';
    return `[${ts}] [${lvl}]${stage} ${entry.message}`;
  });
}

/**
 * Real-time log viewer with WebSocket streaming + REST polling fallback.
 *
 * Streaming strategy:
 *   1. Prefer WebSocket when available.
 *   2. If the socket disconnects (or never connects within ~4s), fall
 *      back to polling ``GET /deployments/:id/logs`` every 3s. The fallback
 *      is silent from the user's perspective — the header just flips from
 *      "Live (WS)" to "Live (polling)".
 *   3. If WS later reconnects, polling is stopped automatically.
 *
 * De-duplication is performed by hashing (timestamp-ish prefix + message)
 * so reconnects don't replay lines the user already saw.
 */
export function LogViewer({
  deploymentId,
  initialLogs = [],
  streaming = true,
}: LogViewerProps) {
  const [logs, setLogs] = React.useState<string[]>(() =>
    seedFromInitial(initialLogs),
  );
  const [searchQuery, setSearchQuery] = React.useState('');
  const [levelFilter, setLevelFilter] = React.useState<LogLevel>('all');
  const [autoScroll, setAutoScroll] = React.useState(true);
  const [isConnected, setIsConnected] = React.useState(false);
  const [isConnecting, setIsConnecting] = React.useState(false);
  const [isPolling, setIsPolling] = React.useState(false);

  const logContainerRef = React.useRef<HTMLDivElement>(null);
  const connectionKeyRef = React.useRef<string | null>(null);
  const seenRef = React.useRef<Set<string>>(new Set());

  // Seed the de-dup set from initial logs so the first poll doesn't
  // re-append every line we already rendered.
  React.useEffect(() => {
    for (const line of logs) seenRef.current.add(line);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const appendLines = React.useCallback((incoming: string[]) => {
    if (incoming.length === 0) return;
    setLogs((prev) => {
      const next: string[] = [];
      for (const line of incoming) {
        if (!seenRef.current.has(line)) {
          seenRef.current.add(line);
          next.push(line);
        }
      }
      return next.length ? [...prev, ...next] : prev;
    });
  }, []);

  const fetchLogsViaRest = React.useCallback(async () => {
    try {
      const res = await fetch(`/api/deployments/${deploymentId}/logs?limit=200`, {
        cache: 'no-store',
      });
      if (!res.ok) return;
      const canonical = adaptDeploymentLogsResponse(
        await res.json(),
        deploymentId,
      );
      const lines = canonical.logs.map((e) => {
        const ts = e.timestamp || '';
        const lvl = (e.level || 'info').toUpperCase();
        const stage = e.stage ? ` [${e.stage}]` : '';
        return `[${ts}] [${lvl}]${stage} ${e.message}`;
      });
      appendLines(lines);
    } catch {
      /* silent — REST poll is best-effort */
    }
  }, [deploymentId, appendLines]);

  // Connect to WebSocket for streaming logs; fall back to REST polling
  // whenever the socket is not connected.
  React.useEffect(() => {
    if (!streaming) return;

    const token = document.cookie
      .split('; ')
      .find((row) => row.startsWith('auth_token='))
      ?.split('=')[1];

    if (!token) {
      console.warn('No auth token found for log streaming');
      setIsPolling(true);
      return;
    }

    setIsConnecting(true);

    connectionKeyRef.current = wsManager.connectDeployment(
      deploymentId,
      token,
      {
        onStatus: (status: DeploymentStatus, progress: number, step: string) => {
          appendLines([`[STATUS] ${status} - ${progress}% - ${step}`]);
        },
        onLog: (message: string) => {
          appendLines([message]);
        },
        onConnect: () => {
          setIsConnected(true);
          setIsConnecting(false);
          setIsPolling(false);
        },
        onDisconnect: () => {
          setIsConnected(false);
          // WS is gone — kick REST polling so logs never go dark.
          setIsPolling(true);
        },
        onError: (error) => {
          console.error('WebSocket error, falling back to REST polling:', error);
          setIsConnecting(false);
          setIsPolling(true);
        },
      },
    );

    // Belt-and-suspenders: if WS hasn't connected within 4s, start
    // polling anyway. The websocket can keep trying; once it connects
    // the `onConnect` handler will stop polling.
    const hardFallback = setTimeout(() => {
      setIsPolling((p) => (isConnected ? p : true));
    }, 4000);

    return () => {
      clearTimeout(hardFallback);
      if (connectionKeyRef.current) {
        wsManager.disconnect(connectionKeyRef.current);
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [deploymentId, streaming]);

  // REST polling loop. Runs only while the socket is disconnected.
  React.useEffect(() => {
    if (!streaming || !isPolling || isConnected) return;
    // Immediate fetch so the user doesn't have to wait 3s.
    fetchLogsViaRest();
    const id = setInterval(fetchLogsViaRest, 3000);
    return () => clearInterval(id);
  }, [streaming, isPolling, isConnected, fetchLogsViaRest]);

  // Auto-scroll to bottom when new logs arrive
  React.useEffect(() => {
    if (autoScroll && logContainerRef.current) {
      logContainerRef.current.scrollTop = logContainerRef.current.scrollHeight;
    }
  }, [logs, autoScroll]);

  // Even when WebSocket is connected, keep a light REST sync running so
  // server-written Firestore logs show up without requiring a hard refresh.
  React.useEffect(() => {
    if (!streaming) return;
    fetchLogsViaRest();
    const id = setInterval(fetchLogsViaRest, 3000);
    return () => clearInterval(id);
  }, [streaming, fetchLogsViaRest]);

  // Parse and filter logs
  const filteredLogs = React.useMemo(() => {
    return logs
      .map(parseLogLine)
      .filter(log => {
        // Level filter
        if (levelFilter !== 'all' && log.level !== levelFilter) {
          return false;
        }
        
        // Search filter
        if (searchQuery) {
          const query = searchQuery.toLowerCase();
          return log.raw.toLowerCase().includes(query);
        }
        
        return true;
      });
  }, [logs, searchQuery, levelFilter]);

  // Handle download
  const handleDownload = () => {
    const content = logs.join('\n');
    const blob = new Blob([content], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `deployment-${deploymentId}-logs.txt`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  // Handle scroll to detect manual scrolling
  const handleScroll = () => {
    if (!logContainerRef.current) return;
    
    const { scrollTop, scrollHeight, clientHeight } = logContainerRef.current;
    const isAtBottom = scrollHeight - scrollTop - clientHeight < 50;
    
    if (!isAtBottom && autoScroll) {
      setAutoScroll(false);
    }
  };

  return (
    <div className="flex flex-col h-full rounded-lg border border-[var(--border-default)] bg-[var(--background-primary)] overflow-hidden">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center gap-3 p-3 border-b border-[var(--border-default)] bg-[var(--background-secondary)]">
        {/* Search */}
        <div className="relative flex-1 min-w-[200px] max-w-xs">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[var(--text-tertiary)]" />
          <Input
            placeholder="Search logs..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="pl-9 h-9"
          />
          {searchQuery && (
            <button
              onClick={() => setSearchQuery('')}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-[var(--text-tertiary)] hover:text-[var(--text-secondary)]"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>

        {/* Level Filter */}
        <div className="flex items-center gap-2">
          <Filter className="h-4 w-4 text-[var(--text-tertiary)]" />
          <select
            value={levelFilter}
            onChange={(e) => setLevelFilter(e.target.value as LogLevel)}
            className="h-9 px-3 rounded-md border border-[var(--border-default)] bg-[var(--background-primary)] text-sm text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-blue)]"
            aria-label="Filter by log level"
          >
            <option value="all">All Levels</option>
            <option value="info">Info</option>
            <option value="warn">Warning</option>
            <option value="error">Error</option>
            <option value="debug">Debug</option>
          </select>
        </div>

        {/* Auto-scroll Toggle */}
        <Button
          variant={autoScroll ? 'secondary' : 'ghost'}
          size="sm"
          onClick={() => setAutoScroll(!autoScroll)}
          aria-label={autoScroll ? 'Disable auto-scroll' : 'Enable auto-scroll'}
          aria-pressed={autoScroll}
        >
          {autoScroll ? (
            <ArrowDown className="h-4 w-4" />
          ) : (
            <ArrowUp className="h-4 w-4" />
          )}
          Auto-scroll
        </Button>

        {/* Download */}
        <Button
          variant="ghost"
          size="sm"
          onClick={handleDownload}
          aria-label="Download logs"
        >
          <Download className="h-4 w-4" />
          Download
        </Button>

        {/* Connection Status — never shows a dead "Disconnected" indicator
            alone: when WS drops, we fall back to REST polling and tell the
            user that instead, so the log view is never silently stuck. */}
        <div className="flex items-center gap-2 ml-auto">
          {isConnecting && !isPolling ? (
            <span className="flex items-center gap-1.5 text-xs text-[var(--text-tertiary)]">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              Connecting...
            </span>
          ) : isConnected ? (
            <span className="flex items-center gap-1.5 text-xs text-[var(--status-success)]">
              <Wifi className="h-3.5 w-3.5" />
              Live
            </span>
          ) : isPolling && streaming ? (
            <span
              className="flex items-center gap-1.5 text-xs text-[var(--status-warning)]"
              title="WebSocket unavailable — polling /logs every 3s"
            >
              <RadioTower className="h-3.5 w-3.5" />
              Polling
            </span>
          ) : streaming ? (
            <span className="flex items-center gap-1.5 text-xs text-[var(--text-tertiary)]">
              <WifiOff className="h-3.5 w-3.5" />
              Disconnected
            </span>
          ) : null}
        </div>
      </div>

      {/* Log Content */}
      <div
        ref={logContainerRef}
        onScroll={handleScroll}
        className="flex-1 overflow-auto p-4 font-mono text-sm"
      >
        {filteredLogs.length === 0 ? (
          <div className="flex items-center justify-center h-full text-[var(--text-tertiary)]">
            {logs.length === 0 ? 'No logs available' : 'No logs match the current filters'}
          </div>
        ) : (
          <div className="space-y-0.5">
            {filteredLogs.map((log, index) => (
              <div
                key={index}
                className={cn(
                  "py-0.5 px-2 rounded hover:bg-[var(--background-hover)]",
                  getLevelColor(log.level)
                )}
              >
                {log.timestamp && (
                  <span className="text-[var(--text-tertiary)] mr-2">
                    {log.timestamp}
                  </span>
                )}
                {log.level !== 'info' && (
                  <span className={cn(
                    "font-medium mr-2",
                    log.level === 'error' && "text-[var(--status-error)]",
                    log.level === 'warn' && "text-[var(--status-warning)]",
                    log.level === 'debug' && "text-[var(--text-tertiary)]"
                  )}>
                    [{log.level.toUpperCase()}]
                  </span>
                )}
                <span>{log.message}</span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Footer with stats */}
      <div className="flex items-center justify-between px-4 py-2 border-t border-[var(--border-default)] bg-[var(--background-secondary)] text-xs text-[var(--text-tertiary)]">
        <span>
          {filteredLogs.length} of {logs.length} log entries
          {searchQuery && ` matching "${searchQuery}"`}
        </span>
        {!autoScroll && (
          <button
            onClick={() => {
              setAutoScroll(true);
              if (logContainerRef.current) {
                logContainerRef.current.scrollTop = logContainerRef.current.scrollHeight;
              }
            }}
            className="text-[var(--accent-blue)] hover:underline"
          >
            Jump to bottom
          </button>
        )}
      </div>
    </div>
  );
}

LogViewer.displayName = 'LogViewer';
