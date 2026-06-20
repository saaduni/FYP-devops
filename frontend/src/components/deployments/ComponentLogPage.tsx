'use client';

import * as React from 'react';
import { Button } from '@/components/ui/button';
import { Tabs, TabsList, TabsTrigger, TabsContent } from '@/components/ui/tabs';
import { Badge } from '@/components/ui/badge';
import { ArrowLeft, Globe, Server, FileText } from 'lucide-react';
import type { DeploymentLog, ComponentInfo } from '@/types/deployment';

interface ComponentLogPageProps {
  deploymentId: string;
  components: ComponentInfo[];
  logs: DeploymentLog[];
  loading?: boolean;
  onBack?: () => void;
  onFilterComponent?: (componentId: string | null) => void;
  onFilterStage?: (stage: string | null) => void;
}

const TAG_COLORS: Record<string, string> = {
  NPM: 'bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200',
  DOCKER: 'bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-200',
  BUILD: 'bg-yellow-100 text-yellow-800 dark:bg-yellow-900 dark:text-yellow-200',
  DEPLOY: 'bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200',
  HEALTH: 'bg-purple-100 text-purple-800 dark:bg-purple-900 dark:text-purple-200',
  ENV: 'bg-orange-100 text-orange-800 dark:bg-orange-900 dark:text-orange-200',
  RUN: 'bg-cyan-100 text-cyan-800 dark:bg-cyan-900 dark:text-cyan-200',
};

export function ComponentLogPage({
  deploymentId,
  components,
  logs,
  loading = false,
  onBack,
  onFilterComponent,
  onFilterStage,
}: ComponentLogPageProps) {
  const [activeTab, setActiveTab] = React.useState<string>('all');

  const frontendComp = components.find(c => c.type === 'frontend');
  const backendComp = components.find(c => c.type === 'backend');

  const filteredLogs = React.useMemo(() => {
    if (activeTab === 'all') return logs;
    if (activeTab === 'frontend') return logs.filter(l => l.component_id === frontendComp?.id);
    if (activeTab === 'backend') return logs.filter(l => l.component_id === backendComp?.id);
    return logs;
  }, [logs, activeTab, frontendComp, backendComp]);

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="flex items-center gap-3 border-b px-4 py-3">
        {onBack && (
          <Button variant="ghost" size="sm" onClick={onBack}>
            <ArrowLeft className="h-4 w-4" />
          </Button>
        )}
        <div className="flex-1">
          <h2 className="text-sm font-semibold">Deployment Logs</h2>
          <p className="text-xs text-muted-foreground">{deploymentId}</p>
        </div>
        <div className="flex items-center gap-2">
          {frontendComp && (
            <Badge variant="neutral" className="gap-1">
              <Globe className="h-3 w-3 text-blue-500" />
              Frontend
            </Badge>
          )}
          {backendComp && (
            <Badge variant="neutral" className="gap-1">
              <Server className="h-3 w-3 text-green-500" />
              Backend
            </Badge>
          )}
        </div>
      </div>

      {/* Log tabs */}
      <Tabs value={activeTab} onValueChange={setActiveTab} className="flex-1 flex flex-col">
        <div className="border-b px-4">
          <TabsList className="h-9">
            <TabsTrigger value="all" className="text-xs">
              <FileText className="mr-1 h-3 w-3" />
              All
            </TabsTrigger>
            {frontendComp && (
              <TabsTrigger value="frontend" className="text-xs">
                <Globe className="mr-1 h-3 w-3" />
                Frontend
              </TabsTrigger>
            )}
            {backendComp && (
              <TabsTrigger value="backend" className="text-xs">
                <Server className="mr-1 h-3 w-3" />
                Backend
              </TabsTrigger>
            )}
          </TabsList>
        </div>

        <TabsContent value={activeTab} className="flex-1 m-0">
          <div className="h-full overflow-y-auto">
            <div className="font-mono text-xs">
              {loading ? (
                <div className="flex items-center justify-center py-8 text-muted-foreground">
                  Loading logs...
                </div>
              ) : filteredLogs.length === 0 ? (
                <div className="flex items-center justify-center py-8 text-muted-foreground">
                  No logs available
                </div>
              ) : (
                filteredLogs.map((log, idx) => (
                  <div
                    key={log.id || idx}
                    className="flex items-start gap-2 border-b border-border/50 px-4 py-1.5 hover:bg-muted/50"
                  >
                    {/* Timestamp */}
                    <span className="shrink-0 text-muted-foreground w-[80px]">
                      {log.timestamp
                        ? new Date(log.timestamp).toLocaleTimeString('en-US', {
                            hour12: false,
                            hour: '2-digit',
                            minute: '2-digit',
                            second: '2-digit',
                          })
                        : '--:--:--'}
                    </span>

                    {/* Component badge */}
                    <span className="shrink-0 w-[70px]">
                      <Badge
                        variant="neutral"
                        className={`text-[10px] px-1 py-0 ${
                          log.component_id === frontendComp?.id
                            ? 'border-blue-300 text-blue-600'
                            : log.component_id === backendComp?.id
                            ? 'border-green-300 text-green-600'
                            : ''
                        }`}
                      >
                        {log.component_id === frontendComp?.id
                          ? 'FE'
                          : log.component_id === backendComp?.id
                          ? 'BE'
                          : log.component_id?.substring(0, 4)}
                      </Badge>
                    </span>

                    {/* Tag */}
                    {log.tag && (
                      <span className="shrink-0">
                        <span
                          className={`inline-block rounded px-1 py-0.5 text-[10px] font-medium ${
                            TAG_COLORS[log.tag] || 'bg-gray-100 text-gray-800'
                          }`}
                        >
                          [{log.tag}]
                        </span>
                      </span>
                    )}

                    {/* Stage */}
                    <span className="shrink-0 text-muted-foreground w-[60px]">
                      {log.stage}
                    </span>

                    {/* Message */}
                    <span className="flex-1 break-all">{log.message}</span>
                  </div>
                ))
              )}
            </div>
          </div>
        </TabsContent>
      </Tabs>
    </div>
  );
}
