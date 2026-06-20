'use client';

import * as React from 'react';
import { Input } from '@/components/ui/input';
import type { WizardData } from '../ApplicationWizard';

interface BasicInfoStepProps {
  data: WizardData;
  errors: Record<string, string>;
  onUpdate: (updates: Partial<WizardData>) => void;
}

const TECH_STACKS = [
  'Node.js',
  'Python',
  'Java',
  'Go',
  'Ruby',
  'PHP',
  '.NET',
  'Rust',
  'Next.js',
  'React',
  'Vue.js',
  'Angular',
  'Django',
  'FastAPI',
  'Spring Boot',
  'Express.js',
  'Other',
];

/**
 * Basic Info step for application wizard
 * Collects name, description, and tech stack
 * Requirements: 4.3
 */
export function BasicInfoStep({ data, errors, onUpdate }: BasicInfoStepProps) {
  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-[var(--text-primary)] mb-1">
          Basic Information
        </h2>
        <p className="text-sm text-[var(--text-secondary)]">
          Provide basic details about your application
        </p>
      </div>

      <div className="space-y-4">
        {/* Application Name */}
        <Input
          label="Application Name"
          placeholder="my-awesome-app"
          value={data.name}
          onChange={(e) => onUpdate({ name: e.target.value })}
          error={errors.name}
          required
        />

        {/* Description */}
        <div className="flex flex-col gap-1.5">
          <label
            htmlFor="description"
            className="text-sm font-medium text-[var(--text-secondary)]"
          >
            Description
            <span className="text-[var(--text-tertiary)] ml-1">(optional)</span>
          </label>
          <textarea
            id="description"
            placeholder="A brief description of your application..."
            value={data.description}
            onChange={(e) => onUpdate({ description: e.target.value })}
            rows={3}
            className="flex w-full rounded-md border border-[var(--border-default)] bg-[var(--background-secondary)] px-3 py-2 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-tertiary)] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-blue)] focus-visible:ring-offset-2 focus-visible:ring-offset-[var(--background-primary)] resize-none"
          />
        </div>

        {/* Tech Stack */}
        <div className="flex flex-col gap-1.5">
          <label
            htmlFor="techStack"
            className="text-sm font-medium text-[var(--text-secondary)]"
          >
            Tech Stack
          </label>
          <select
            id="techStack"
            value={data.techStack}
            onChange={(e) => onUpdate({ techStack: e.target.value })}
            className={`
              flex h-10 w-full rounded-md border bg-[var(--background-secondary)] px-3 py-2 text-sm text-[var(--text-primary)] transition-colors
              focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-blue)] focus-visible:ring-offset-2 focus-visible:ring-offset-[var(--background-primary)]
              ${errors.techStack ? 'border-[var(--status-error)]' : 'border-[var(--border-default)]'}
            `}
            aria-invalid={errors.techStack ? 'true' : 'false'}
          >
            <option value="">Select a tech stack...</option>
            {TECH_STACKS.map((stack) => (
              <option key={stack} value={stack}>
                {stack}
              </option>
            ))}
          </select>
          {errors.techStack && (
            <p className="text-sm text-[var(--status-error)]" role="alert">
              {errors.techStack}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}

BasicInfoStep.displayName = 'BasicInfoStep';
