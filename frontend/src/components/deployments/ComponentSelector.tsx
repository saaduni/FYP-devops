'use client';

import React from 'react';
import { Folder, Code, Server, Globe, Database, ArrowRight } from 'lucide-react';
import { Card, Button } from '@/components/ui';

interface DeployableComponent {
  id: string;
  name: string;
  framework: string;
  path: string;
  buildCommand?: string;
  startCommand?: string;
  port?: number;
  hasApi?: boolean;
  hasDatabase?: boolean;
  type?: string;
}

interface ComponentSelectorProps {
  components: DeployableComponent[];
  onSelectComponent: (componentId: string) => void;
}

/**
 * ComponentSelector Component
 *
 * Shows clickable cards for each deployable component in a monorepo.
 * Each component is deployed independently.
 */
export function ComponentSelector({ components, onSelectComponent }: ComponentSelectorProps) {

  const getComponentIcon = (component: DeployableComponent) => {
    const framework = component.framework.toLowerCase();

    if (framework.includes('react') || framework.includes('next') || framework.includes('vue')) {
      return <Globe className="h-6 w-6" />;
    }
    if (framework.includes('express') || framework.includes('fastapi') || framework.includes('django')) {
      return <Server className="h-6 w-6" />;
    }
    if (framework.includes('database') || component.hasDatabase) {
      return <Database className="h-6 w-6" />;
    }
    return <Code className="h-6 w-6" />;
  };

  const getComponentColor = (component: DeployableComponent) => {
    const framework = component.framework.toLowerCase();

    if (framework.includes('react') || framework.includes('next') || framework.includes('vue')) {
      return 'text-accent-blue bg-accent-blue/10';
    }
    if (framework.includes('express') || framework.includes('fastapi') || framework.includes('django')) {
      return 'text-accent-green bg-accent-green/10';
    }
    if (framework.includes('database') || component.hasDatabase) {
      return 'text-accent-purple bg-accent-purple/10';
    }
    return 'text-accent-orange bg-accent-orange/10';
  };

  return (
    <div className="space-y-6 p-6">
      {/* Header */}
      <div className="text-center space-y-2">
        <h2 className="text-2xl font-semibold text-foreground">
          Select Component to Deploy
        </h2>
        <p className="text-sm text-foreground-secondary max-w-2xl mx-auto">
          Choose which component you'd like to deploy to AWS. Each component is deployed independently.
        </p>
      </div>

      {/* Component Cards */}
      <div className="grid gap-4 max-w-6xl mx-auto grid-cols-1 md:grid-cols-2 lg:grid-cols-3">
        {/* Individual Component Cards */}
        {components.map((component) => (
          <Card
            key={component.id}
            padding="lg"
            className="cursor-pointer hover:border-accent-blue hover:shadow-lg transition-all duration-200 group"
            onClick={() => onSelectComponent(component.id)}
          >
            <div className="space-y-4">
              {/* Icon and Name */}
              <div className="flex items-start justify-between">
                <div className="flex items-center gap-3">
                  <div className={`p-3 rounded-lg ${getComponentColor(component)}`}>
                    {getComponentIcon(component)}
                  </div>
                  <div>
                    <h3 className="font-semibold text-foreground group-hover:text-accent-blue transition-colors">
                      {component.name}
                    </h3>
                    <p className="text-xs text-foreground-tertiary">
                      {component.framework}
                    </p>
                  </div>
                </div>
                <ArrowRight className="h-5 w-5 text-foreground-tertiary group-hover:text-accent-blue group-hover:translate-x-1 transition-all" />
              </div>

              {/* Path */}
              <div className="flex items-center gap-2 text-xs text-foreground-secondary">
                <Folder className="h-4 w-4" />
                <code className="bg-background-tertiary px-2 py-1 rounded">
                  {component.path}
                </code>
              </div>

              {/* Features */}
              <div className="flex flex-wrap gap-2">
                {component.hasApi && (
                  <span className="text-xs px-2 py-1 rounded-full bg-accent-green/10 text-accent-green">
                    API
                  </span>
                )}
                {component.hasDatabase && (
                  <span className="text-xs px-2 py-1 rounded-full bg-accent-purple/10 text-accent-purple">
                    Database
                  </span>
                )}
                {component.port && (
                  <span className="text-xs px-2 py-1 rounded-full bg-background-tertiary text-foreground-secondary">
                    Port {component.port}
                  </span>
                )}
              </div>

              {/* Build Info */}
              {component.buildCommand && (
                <div className="pt-3 border-t border-border-default space-y-1">
                  <div className="text-xs text-foreground-tertiary">
                    Build: <code className="text-foreground-secondary">{component.buildCommand}</code>
                  </div>
                  {component.startCommand && (
                    <div className="text-xs text-foreground-tertiary">
                      Start: <code className="text-foreground-secondary">{component.startCommand}</code>
                    </div>
                  )}
                </div>
              )}
            </div>
          </Card>
        ))}
      </div>

      {/* Help Text */}
      <div className="text-center">
        <p className="text-sm text-foreground-secondary">
          Click on a component card to proceed with deployment configuration
        </p>
      </div>
    </div>
  );
}
