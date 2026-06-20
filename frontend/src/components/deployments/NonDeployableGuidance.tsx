'use client';

import React from 'react';
import { AlertCircle, Smartphone, Gamepad2, Monitor, Package } from 'lucide-react';
import { Card } from '@/components/ui';

interface NonDeployableGuidanceProps {
  message: string;
  reason?: string;
}

/**
 * NonDeployableGuidance Component
 * 
 * Shows guidance for applications that cannot be deployed to AWS.
 * Used for mobile apps, games, desktop apps, and libraries.
 */
export function NonDeployableGuidance({ message, reason }: NonDeployableGuidanceProps) {
  const getIcon = () => {
    switch (reason) {
      case 'mobile_app':
        return <Smartphone className="h-12 w-12 text-accent-blue" />;
      case 'game':
        return <Gamepad2 className="h-12 w-12 text-accent-purple" />;
      case 'desktop_app':
        return <Monitor className="h-12 w-12 text-accent-green" />;
      case 'library':
        return <Package className="h-12 w-12 text-accent-orange" />;
      default:
        return <AlertCircle className="h-12 w-12 text-foreground-secondary" />;
    }
  };

  const getTitle = () => {
    switch (reason) {
      case 'mobile_app':
        return 'Mobile Application Detected';
      case 'game':
        return 'Game Project Detected';
      case 'desktop_app':
        return 'Desktop Application Detected';
      case 'library':
        return 'Library/Package Detected';
      default:
        return 'Cannot Deploy This Application';
    }
  };

  return (
    <div className="flex items-center justify-center min-h-[400px] p-6">
      <Card padding="lg" className="max-w-2xl w-full">
        <div className="flex flex-col items-center text-center space-y-6">
          {/* Icon */}
          <div className="flex items-center justify-center w-20 h-20 rounded-full bg-background-tertiary">
            {getIcon()}
          </div>

          {/* Title */}
          <div>
            <h2 className="text-2xl font-semibold text-foreground mb-2">
              {getTitle()}
            </h2>
            <p className="text-sm text-foreground-secondary">
              This type of application cannot be deployed to AWS infrastructure
            </p>
          </div>

          {/* Message Content */}
          <div className="w-full text-left space-y-4">
            <div 
              className="prose prose-sm max-w-none text-foreground-secondary"
              dangerouslySetInnerHTML={{ __html: formatMessage(message) }}
            />
          </div>

          {/* Help Section */}
          <div className="w-full pt-4 border-t border-border-default">
            <p className="text-sm text-foreground-secondary text-center">
              Need help with something else? Contact support or check our documentation.
            </p>
          </div>
        </div>
      </Card>
    </div>
  );
}

/**
 * Format the guidance message with proper HTML
 */
function formatMessage(message: string): string {
  // Convert markdown-style formatting to HTML
  let formatted = message
    // Bold text
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
    // Bullet points
    .replace(/^- (.*?)$/gm, '<li>$1</li>')
    // Paragraphs
    .split('\n\n')
    .map(para => {
      if (para.includes('<li>')) {
        return `<ul class="list-disc list-inside space-y-1 ml-4">${para}</ul>`;
      }
      return `<p class="mb-3">${para}</p>`;
    })
    .join('');

  return formatted;
}
