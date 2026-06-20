'use client';

import * as React from 'react';
import { Card } from '@/components/ui/card';
import {
  Terminal, Loader2, RefreshCw, Pause, Play, Search,
  AlertTriangle, XCircle, Info, Bug, ChevronDown
} from 'lucide-react';

interface LogEntry {
  timestamp: string;
  timestampMs: number;
  level: 'info' | 'warn' | 'error' | 'debug';
  message: string;
  stream: string;
}

interface ApplicationLiveLogsProps {
  appId: string;
}

const LOG_LEVEL_CONFIG = {
  error: {
    color: 'text-red-400',
    bg: 'bg-red-500/8',
    border: 'border-red-500/20',
    icon: XCircle,
    label: 'ERR',
  },
  warn: {
    color: 'text-amber-400',
    bg: 'bg-amber-500/8',
    border: 'border-amber-500/20',
    icon: AlertTriangle,
    label: 'WRN',
  },
  info: {
    color: 'text-blue-400',
    bg: 'bg-transparent',
    border: 'border-transparent',
    icon: Info,
    label: 'INF',
  },
  debug: {
    color: 'text-gray-500',
    bg: 'bg-transparent',
    border: 'border-transparent',
    icon: Bug,
    label: 'DBG',
  },
};

/**
 * Live logs viewer for deployed applications.
 * Polls CloudWatch Logs every 5 seconds and displays them in a terminal-style UI.
 */
export function ApplicationLiveLogs({ appId }: ApplicationLiveLogsProps) {
  const [logs, setLogs] = React.useState<LogEntry[]>([]);
  const [isLive, setIsLive] = React.useState(true);
  const [isLoading, setIsLoading] = React.useState(false);
  const [isInitialLoad, setIsInitialLoad] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [logGroup, setLogGroup] = React.useState<string | null>(null);
  const [searchQuery, setSearchQuery] = React.useState('');
  const [levelFilter, setLevelFilter] = React.useState<string>('all');
  const [showFilters, setShowFilters] = React.useState(false);
  const [streamCount, setStreamCount] = React.useState(0);
  const [autoScroll, setAutoScroll] = React.useState(true);
  const [timeRange, setTimeRange] = React.useState<'15m' | '1h' | '6h' | '24h' | '7d' | 'custom'>('15m');
  const [customStart, setCustomStart] = React.useState('');
  const [customEnd, setCustomEnd] = React.useState('');
  
  const logsEndRef = React.useRef<HTMLDivElement>(null);
  const scrollContainerRef = React.useRef<HTMLDivElement>(null);
  const nextTokenRef = React.useRef<string | null>(null);

  const getWindowStart = React.useCallback(() => {
    const now = Date.now();
    switch (timeRange) {
      case '1h':
        return now - 60 * 60 * 1000;
      case '6h':
        return now - 6 * 60 * 60 * 1000;
      case '24h':
        return now - 24 * 60 * 60 * 1000;
      case '7d':
        return now - 7 * 24 * 60 * 60 * 1000;
      case 'custom':
        return customStart ? new Date(customStart).getTime() : now - 60 * 60 * 1000;
      case '15m':
      default:
        return now - 15 * 60 * 1000;
    }
  }, [customStart, timeRange]);

  const getWindowEnd = React.useCallback(() => {
    if (timeRange === 'custom' && customEnd) {
      return new Date(customEnd).getTime();
    }
    return Date.now();
  }, [customEnd, timeRange]);

  const fetchLogs = React.useCallback(async (reset = false) => {
    try {
      if (reset) setIsLoading(true);

      const params = new URLSearchParams();
      params.append('limit', reset ? '200' : '100');
      params.append('start_time', String(getWindowStart()));
      params.append('end_time', String(getWindowEnd()));
      if (!reset && nextTokenRef.current) {
        params.append('next_token', nextTokenRef.current);
      }

      const res = await fetch(
        `/api/applications/${appId}/logs-v2?${params}`,
        {
          cache: 'no-store',
        }
      );

      if (res.ok) {
        const data = await res.json();
        nextTokenRef.current = data.nextToken ?? null;
        
        if (data.message && (!data.logs || data.logs.length === 0)) {
          setError(data.message);
        } else {
          setError(null);
        }
        
        if (data.logGroup) setLogGroup(data.logGroup);
        if (data.streamCount !== undefined) setStreamCount(data.streamCount);
        
        if (data.logs && data.logs.length > 0) {
          if (reset) {
            setLogs(data.logs);
          } else {
            setLogs(prev => {
              const existing = new Set(prev.map(l => `${l.timestampMs}:${l.message}`));
              const newLogs = data.logs.filter(
                (l: LogEntry) => !existing.has(`${l.timestampMs}:${l.message}`)
              );
              if (newLogs.length === 0) return prev;
              const merged = [...prev, ...newLogs].sort(
                (a: LogEntry, b: LogEntry) => a.timestampMs - b.timestampMs
              );
              return merged.slice(-500);
            });
          }
        } else if (reset) {
          setLogs([]);
        }
      } else {
        const data = await res.json().catch(() => ({}));
        throw new Error(data?.detail || data?.message || 'Failed to fetch logs');
      }
    } catch (err: any) {
      console.error('Failed to fetch logs:', err);
      setError(err.message || String(err));
    } finally {
      setIsLoading(false);
      setIsInitialLoad(false);
    }
  }, [appId, getWindowEnd, getWindowStart]);

  // Initial fetch + polling
  React.useEffect(() => {
    nextTokenRef.current = null;
    fetchLogs(true);
    
    // We only want to poll if the user is 1. explicitly "live", and 2. actually looking at this page visually.
    if (!isLive) return;
    
    let isVisible = true;
    let interval: NodeJS.Timeout | null = null;
    
    // Setup observer to toggle polling on visibility
    const observer = new IntersectionObserver((entries) => {
      isVisible = entries[0].isIntersecting;
      
      if (isVisible) {
        if (!interval) interval = setInterval(() => fetchLogs(false), 4000);
      } else {
        if (interval) {
          clearInterval(interval);
          interval = null;
        }
      }
    });

    if (scrollContainerRef.current) {
      observer.observe(scrollContainerRef.current);
    }

    return () => {
      observer.disconnect();
      if (interval) clearInterval(interval);
    };
  }, [fetchLogs, isLive, timeRange, customStart, customEnd]);

  // Auto-scroll to bottom
  React.useEffect(() => {
    if (autoScroll && logsEndRef.current) {
      logsEndRef.current.scrollIntoView({ behavior: 'smooth' });
    }
  }, [logs, autoScroll]);

  // Detect manual scroll
  const handleScroll = React.useCallback(() => {
    const container = scrollContainerRef.current;
    if (!container) return;
    const isAtBottom = container.scrollHeight - container.scrollTop - container.clientHeight < 50;
    setAutoScroll(isAtBottom);
  }, []);

  // Filter logs
  const filteredLogs = React.useMemo(() => {
    return logs.filter(log => {
      if (levelFilter !== 'all' && log.level !== levelFilter) return false;
      if (searchQuery) {
        const q = searchQuery.toLowerCase();
        return log.message.toLowerCase().includes(q) || log.stream.toLowerCase().includes(q);
      }
      return true;
    });
  }, [logs, levelFilter, searchQuery]);

  const levelCounts = React.useMemo(() => {
    const counts = { error: 0, warn: 0, info: 0, debug: 0 };
    logs.forEach(l => { counts[l.level]++; });
    return counts;
  }, [logs]);

  const formatTimestamp = (ts: string) => {
    try {
      const d = new Date(ts);
      return d.toLocaleTimeString('en-US', { hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' });
    } catch {
      return ts;
    }
  };

  return (
    <Card padding="none" className="overflow-hidden">
      {/* Header */}
      <div className="px-4 py-3 border-b border-[var(--border-default)] bg-[var(--background-secondary)]">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="flex items-center gap-1.5">
              <Terminal className="h-4 w-4 text-emerald-400" />
              <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                Live Logs
              </h3>
            </div>
            {isLive && (
              <span className="flex items-center gap-1">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                <span className="text-[10px] text-emerald-400 font-medium">LIVE</span>
              </span>
            )}
            {logGroup && (
              <span className="text-[10px] text-[var(--text-tertiary)] font-mono hidden sm:inline">
                {logGroup}
              </span>
            )}
          </div>
          
          <div className="flex items-center gap-1.5">
            {/* Level filter chips */}
            {levelCounts.error > 0 && (
              <button
                onClick={() => setLevelFilter(levelFilter === 'error' ? 'all' : 'error')}
                className={`px-1.5 py-0.5 rounded text-[10px] font-mono transition-colors ${
                  levelFilter === 'error'
                    ? 'bg-red-500/20 text-red-400 border border-red-500/30'
                    : 'text-red-400/60 hover:text-red-400'
                }`}
              >
                {levelCounts.error} ERR
              </button>
            )}
            {levelCounts.warn > 0 && (
              <button
                onClick={() => setLevelFilter(levelFilter === 'warn' ? 'all' : 'warn')}
                className={`px-1.5 py-0.5 rounded text-[10px] font-mono transition-colors ${
                  levelFilter === 'warn'
                    ? 'bg-amber-500/20 text-amber-400 border border-amber-500/30'
                    : 'text-amber-400/60 hover:text-amber-400'
                }`}
              >
                {levelCounts.warn} WRN
              </button>
            )}

            <div className="w-px h-4 bg-[var(--border-default)] mx-1" />

            {/* Filter toggle */}
            <button
              onClick={() => setShowFilters(!showFilters)}
              className={`p-1.5 rounded-md transition-colors ${
                showFilters ? 'bg-[var(--background-hover)] text-[var(--text-primary)]' : 'text-[var(--text-tertiary)] hover:text-[var(--text-secondary)]'
              }`}
              title="Search & Filter"
            >
              <Search className="h-3.5 w-3.5" />
            </button>

            {/* Live toggle */}
            <button
              onClick={() => setIsLive(!isLive)}
              className={`p-1.5 rounded-md transition-colors ${
                isLive ? 'text-emerald-400 hover:text-emerald-300' : 'text-[var(--text-tertiary)] hover:text-[var(--text-secondary)]'
              }`}
              title={isLive ? 'Pause auto-refresh' : 'Resume auto-refresh'}
            >
              {isLive ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
            </button>

            {/* Refresh */}
            <button
              onClick={() => fetchLogs(true)}
              disabled={isLoading}
              className="p-1.5 rounded-md text-[var(--text-tertiary)] hover:text-[var(--text-secondary)] transition-colors disabled:opacity-50"
              title="Refresh"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${isLoading ? 'animate-spin' : ''}`} />
            </button>
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-2">
          <select
            value={timeRange}
            onChange={e => setTimeRange(e.target.value as '15m' | '1h' | '6h' | '24h' | '7d' | 'custom')}
            className="px-2 py-1.5 text-xs bg-[var(--background-primary)] border border-[var(--border-default)] rounded-md text-[var(--text-primary)] focus:outline-none"
          >
            <option value="15m">Last 15m</option>
            <option value="1h">Last 1h</option>
            <option value="6h">Last 6h</option>
            <option value="24h">Last 24h</option>
            <option value="7d">Last 7d</option>
            <option value="custom">Custom</option>
          </select>

          {timeRange === 'custom' && (
            <>
              <input
                type="datetime-local"
                value={customStart}
                onChange={(e) => setCustomStart(e.target.value)}
                className="px-2 py-1.5 text-xs bg-[var(--background-primary)] border border-[var(--border-default)] rounded-md text-[var(--text-primary)] focus:outline-none"
              />
              <input
                type="datetime-local"
                value={customEnd}
                onChange={(e) => setCustomEnd(e.target.value)}
                className="px-2 py-1.5 text-xs bg-[var(--background-primary)] border border-[var(--border-default)] rounded-md text-[var(--text-primary)] focus:outline-none"
              />
            </>
          )}
        </div>

        {/* Search bar */}
        {showFilters && (
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <div className="relative flex-1">
              <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-3 w-3 text-[var(--text-tertiary)]" />
              <input
                type="text"
                placeholder="Search logs..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-full pl-7 pr-3 py-1.5 text-xs bg-[var(--background-primary)] border border-[var(--border-default)] rounded-md text-[var(--text-primary)] placeholder:text-[var(--text-tertiary)] focus:outline-none focus:border-[var(--accent-blue)]"
              />
            </div>
            <select
              value={levelFilter}
              onChange={e => setLevelFilter(e.target.value)}
              className="px-2 py-1.5 text-xs bg-[var(--background-primary)] border border-[var(--border-default)] rounded-md text-[var(--text-primary)] focus:outline-none"
            >
              <option value="all">All Levels</option>
              <option value="error">Errors</option>
              <option value="warn">Warnings</option>
              <option value="info">Info</option>
              <option value="debug">Debug</option>
            </select>
          </div>
        )}
      </div>

      {/* Log content */}
      <div
        ref={scrollContainerRef}
        onScroll={handleScroll}
        className="bg-[#0d1117] max-h-[520px] min-h-[200px] overflow-y-auto overflow-x-hidden"
      >
        {isInitialLoad ? (
          <div className="flex items-center justify-center py-16">
            <Loader2 className="h-5 w-5 animate-spin text-[var(--text-tertiary)] mr-2" />
            <span className="text-sm text-[var(--text-tertiary)]">Loading logs...</span>
          </div>
        ) : error && filteredLogs.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-16 px-4">
            <Terminal className="h-8 w-8 text-[var(--text-tertiary)] mb-3 opacity-50" />
            <p className="text-sm text-[var(--text-tertiary)] text-center">{error}</p>
            <button
              onClick={() => fetchLogs(true)}
              className="mt-3 text-xs text-[var(--accent-blue)] hover:underline"
            >
              Retry
            </button>
          </div>
        ) : filteredLogs.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-16">
            <Terminal className="h-8 w-8 text-[var(--text-tertiary)] mb-3 opacity-50" />
            <p className="text-sm text-[var(--text-tertiary)]">
              {searchQuery ? 'No matching logs found' : 'Waiting for logs...'}
            </p>
            {isLive && !searchQuery && (
              <p className="text-xs text-[var(--text-tertiary)] mt-1">Incremental refresh every 4s</p>
            )}
          </div>
        ) : (
          <div className="p-1">
            {filteredLogs.map((log, i) => {
              const config = LOG_LEVEL_CONFIG[log.level];
              return (
                <div
                  key={`${log.timestampMs}-${i}`}
                  className={`flex items-start gap-0 px-2 py-[3px] font-mono text-[11px] leading-[18px] hover:bg-white/[0.03] rounded-sm ${
                    log.level === 'error' ? 'bg-red-500/[0.04]' : ''
                  }`}
                >
                  {/* Line number */}
                  <span className="text-gray-600 select-none w-8 text-right shrink-0 mr-2">
                    {i + 1}
                  </span>
                  
                  {/* Timestamp */}
                  <span className="text-gray-500 shrink-0 mr-2">
                    {formatTimestamp(log.timestamp)}
                  </span>
                  
                  {/* Level badge */}
                  <span className={`${config.color} shrink-0 mr-2 w-7 text-center font-semibold`}>
                    {config.label}
                  </span>
                  
                  {/* Stream */}
                  <span className="text-purple-400/60 shrink-0 mr-2 w-[90px] truncate" title={log.stream}>
                    {log.stream}
                  </span>
                  
                  {/* Message */}
                  <span className={`${log.level === 'error' ? 'text-red-300' : log.level === 'warn' ? 'text-amber-200' : 'text-gray-300'} break-all whitespace-pre-wrap`}>
                    {log.message}
                  </span>
                </div>
              );
            })}
            <div ref={logsEndRef} />
          </div>
        )}
      </div>

      {/* Footer */}
      <div className="px-4 py-2 border-t border-white/[0.06] bg-[#0d1117] flex items-center justify-between">
        <div className="flex items-center gap-3">
          <span className="text-[10px] text-gray-500">
            {filteredLogs.length} {filteredLogs.length === 1 ? 'event' : 'events'}
            {filteredLogs.length !== logs.length && ` (${logs.length} total)`}
          </span>
          {streamCount > 0 && (
            <span className="text-[10px] text-gray-600">
              {streamCount} {streamCount === 1 ? 'stream' : 'streams'}
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          {!autoScroll && (
            <button
              onClick={() => {
                setAutoScroll(true);
                logsEndRef.current?.scrollIntoView({ behavior: 'smooth' });
              }}
              className="flex items-center gap-1 px-2 py-1 rounded text-[10px] bg-blue-500/10 text-blue-400 hover:bg-blue-500/20 transition-colors"
            >
              <ChevronDown className="h-3 w-3" />
              Scroll to bottom
            </button>
          )}
          {isLive && (
            <span className="text-[10px] text-gray-600">
              Live cursor refresh every 4s
            </span>
          )}
        </div>
      </div>
    </Card>
  );
}

ApplicationLiveLogs.displayName = 'ApplicationLiveLogs';
