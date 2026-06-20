'use client';

import * as React from 'react';
import { Button } from '@/components/ui/button';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Rocket, Settings, ArrowRight, CheckCircle2, Globe, Server, X } from 'lucide-react';
import type { PolicyResult } from '@/types/deployment';

interface FullStackDeployDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  policy: PolicyResult | null;
  onDeployFullstack: (componentIds: string[]) => void;
  onDeployIndividual: () => void;
  loading?: boolean;
}

export function FullStackDeployDialog({
  open,
  onOpenChange,
  policy,
  onDeployFullstack,
  onDeployIndividual,
  loading = false,
}: FullStackDeployDialogProps) {
  if (!policy || !open) return null;

  const isNonTechnical = policy.decision === 'auto_fullstack';
  const allComponentIds = policy.components.map(c => c.id);

  const frontendComp = policy.components.find(c => c.type === 'frontend');
  const backendComp = policy.components.find(c => c.type === 'backend');

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50" onClick={() => onOpenChange(false)}>
      <Card className="w-full max-w-lg mx-4" onClick={e => e.stopPropagation()}>
        <CardHeader>
          <div className="flex items-center justify-between">
            <CardTitle className="flex items-center gap-2">
              <Rocket className="h-5 w-5 text-blue-500" />
              {isNonTechnical ? 'Ready to Deploy!' : 'Choose Deployment Mode'}
            </CardTitle>
            <Button variant="ghost" size="sm" onClick={() => onOpenChange(false)} aria-label="Close">
              <X className="h-4 w-4" />
            </Button>
          </div>
          <CardDescription>
            {policy.friendlyMessage || 'Your application is ready to deploy.'}
          </CardDescription>
        </CardHeader>
        <CardContent>
        {/* Component Preview */}
        <div className="space-y-3 py-2">
          <div className="text-sm font-medium text-muted-foreground">Detected Components</div>
          <div className="grid gap-2">
            {frontendComp && (
              <ComponentPreview
                icon={<Globe className="h-4 w-4 text-blue-500" />}
                name="Frontend"
                path={frontendComp.path}
                framework={frontendComp.framework}
              />
            )}
            {backendComp && (
              <ComponentPreview
                icon={<Server className="h-4 w-4 text-green-500" />}
                name="Backend"
                path={backendComp.path}
                framework={backendComp.framework}
              />
            )}
          </div>
        </div>

        {/* Auto-linking info */}
        {policy.repo_mode === 'fullstack_coupled' && (
          <div className="rounded-lg border border-blue-200 bg-blue-50 p-3 dark:border-blue-800 dark:bg-blue-950">
            <div className="flex items-start gap-2">
              <CheckCircle2 className="h-4 w-4 text-blue-600 mt-0.5 shrink-0" />
              <div className="text-sm text-blue-800 dark:text-blue-200">
                <span className="font-medium">Auto-configuration enabled:</span> Your frontend will
                automatically connect to your backend API, and CORS will be configured for you.
              </div>
            </div>
          </div>
        )}

        {/* Actions */}
        <div className="space-y-2 pt-2">
          {isNonTechnical ? (
            <>
              <Button
                className="w-full justify-between"
                size="lg"
                onClick={() => onDeployFullstack(allComponentIds)}
                disabled={loading}
              >
                <span className="flex items-center gap-2">
                  <Rocket className="h-4 w-4" />
                  Deploy Together
                </span>
                <ArrowRight className="h-4 w-4" />
              </Button>
              <Button
                variant="ghost"
                className="w-full justify-between text-muted-foreground"
                onClick={onDeployIndividual}
                disabled={loading}
              >
                <span className="flex items-center gap-2">
                  <Settings className="h-4 w-4" />
                  I'd Like More Control
                </span>
                <ArrowRight className="h-4 w-4" />
              </Button>
            </>
          ) : (
            <>
              {policy.options.map(option => (
                <Button
                  key={option.mode}
                  variant={option.isRecommended ? 'primary' : 'secondary'}
                  className="w-full justify-start text-left"
                  size="lg"
                  onClick={() => {
                    if (option.mode === 'fullstack_bundle') {
                      onDeployFullstack(option.componentIds.length > 0 ? option.componentIds : allComponentIds);
                    } else {
                      onDeployIndividual();
                    }
                  }}
                  disabled={loading}
                >
                  <div className="flex flex-col items-start gap-0.5">
                    <span className="flex items-center gap-2 font-medium">
                      {option.mode === 'fullstack_bundle' && <Rocket className="h-4 w-4" />}
                      {option.mode === 'component' && <Settings className="h-4 w-4" />}
                      {option.mode === 'single' && <Rocket className="h-4 w-4" />}
                      {option.label}
                      {option.isRecommended && (
                        <span className="rounded-full bg-blue-100 px-2 py-0.5 text-xs text-blue-700 dark:bg-blue-900 dark:text-blue-300">
                          Recommended
                        </span>
                      )}
                    </span>
                    <span className="text-xs font-normal text-muted-foreground">
                      {option.description}
                    </span>
                  </div>
                </Button>
              ))}
            </>
          )}
        </div>
      </CardContent>
    </Card>
    </div>
  );
}

function ComponentPreview({
  icon,
  name,
  path,
  framework,
}: {
  icon: React.ReactNode;
  name: string;
  path: string;
  framework: string;
}) {
  return (
    <div className="flex items-center gap-3 rounded-md border p-3">
      {icon}
      <div className="flex-1">
        <div className="text-sm font-medium">{name}</div>
        <div className="text-xs text-muted-foreground">
          {path} · {framework}
        </div>
      </div>
    </div>
  );
}
