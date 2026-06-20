'use client';

import * as React from 'react';
import { useRouter } from 'next/navigation';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { createApplication, createApplicationWithZip } from '@/lib/actions/applications';
import { BasicInfoStep } from './wizard/BasicInfoStep';
import { SourceConfigStep } from './wizard/SourceConfigStep';
import { EnvironmentsStep } from './wizard/EnvironmentsStep';
import { ReviewStep } from './wizard/ReviewStep';
import type { CreateApplicationData, CreateEnvironmentData, SourceType } from '@/types';
import { Check, ChevronLeft, ChevronRight } from 'lucide-react';

export interface WizardData {
  // Basic Info
  name: string;
  description: string;
  techStack: string;
  // Source Config
  sourceType: SourceType;
  repoOwner: string;
  repoName: string;
  repoBranch: string;
  zipFile: File | null;
  // Environments
  environments: CreateEnvironmentData[];
}

const INITIAL_DATA: WizardData = {
  name: '',
  description: '',
  techStack: '',
  sourceType: 'github',
  repoOwner: '',
  repoName: '',
  repoBranch: 'main',
  zipFile: null,
  environments: [
    {
      name: 'Production',
      region: 'us-east-1',
      desiredResources: { vcpu: 2, memoryGb: 4, minReplicas: 2, maxReplicas: 4 },
    },
  ],
};

const STEPS = [
  { id: 'basic', title: 'Basic Info', description: 'Name and tech stack' },
  { id: 'source', title: 'Source', description: 'Code repository or upload' },
  { id: 'environments', title: 'Resources', description: 'Production settings' },
  { id: 'review', title: 'Review', description: 'Confirm and create' },
];

/**
 * Multi-step application creation wizard
 * Client Component for wizard state management
 * Requirements: 4.3
 */
export function ApplicationWizard() {
  const router = useRouter();
  const [currentStep, setCurrentStep] = React.useState(0);
  const [data, setData] = React.useState<WizardData>(INITIAL_DATA);
  const [errors, setErrors] = React.useState<Record<string, string>>({});
  const [isSubmitting, setIsSubmitting] = React.useState(false);
  const [submitError, setSubmitError] = React.useState<string | null>(null);

  const updateData = (updates: Partial<WizardData>) => {
    setData((prev) => ({ ...prev, ...updates }));
    // Clear related errors when data changes
    const errorKeys = Object.keys(updates);
    setErrors((prev) => {
      const newErrors = { ...prev };
      errorKeys.forEach((key) => delete newErrors[key]);
      return newErrors;
    });
  };

  const validateStep = (step: number): boolean => {
    const newErrors: Record<string, string> = {};

    switch (step) {
      case 0: // Basic Info
        if (!data.name.trim()) {
          newErrors.name = 'Application name is required';
        } else if (data.name.length < 3) {
          newErrors.name = 'Name must be at least 3 characters';
        }
        if (!data.techStack.trim()) {
          newErrors.techStack = 'Tech stack is required';
        }
        break;

      case 1: // Source Config
        if (data.sourceType === 'github') {
          if (!data.repoOwner.trim()) {
            newErrors.repoOwner = 'Repository owner is required';
          }
          if (!data.repoName.trim()) {
            newErrors.repoName = 'Repository name is required';
          }
        } else if (data.sourceType === 'zip') {
          if (!data.zipFile) {
            newErrors.zipFile = 'Please upload a ZIP file';
          }
        }
        break;

      case 2: // Environments
        if (data.environments.length === 0) {
          newErrors.environments = 'At least one environment is required';
        }
        data.environments.forEach((env, index) => {
          if (!env.name.trim()) {
            newErrors[`env_${index}_name`] = 'Environment name is required';
          }
          if (!env.region) {
            newErrors[`env_${index}_region`] = 'Region is required';
          }
        });
        break;
    }

    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const handleNext = () => {
    if (validateStep(currentStep)) {
      setCurrentStep((prev) => Math.min(prev + 1, STEPS.length - 1));
    }
  };

  const handleBack = () => {
    setCurrentStep((prev) => Math.max(prev - 1, 0));
  };

  const handleSubmit = async () => {
    if (!validateStep(currentStep)) return;

    setIsSubmitting(true);
    setSubmitError(null);

    try {
      // Handle ZIP upload separately - uses different endpoint
      if (data.sourceType === 'zip' && data.zipFile) {
        const formData = new FormData();
        formData.set('zipFile', data.zipFile);
        formData.set('name', data.name);
        formData.set('description', data.description);
        formData.set('techStack', data.techStack);
        formData.set('environments', JSON.stringify(data.environments));

        const result = await createApplicationWithZip(formData);

        if (!result.success) {
          setSubmitError(result.error || 'Failed to create application');
        }
        // On success, the server action will redirect
        return;
      }

      // Handle GitHub repository (existing flow)
      const formData = new FormData();
      formData.set('name', data.name);
      formData.set('description', data.description);
      formData.set('sourceType', data.sourceType);
      formData.set('techStack', data.techStack);

      if (data.sourceType === 'github') {
        formData.set('repoOwner', data.repoOwner);
        formData.set('repoName', data.repoName);
        formData.set('repoBranch', data.repoBranch);
      }

      formData.set('environments', JSON.stringify(data.environments));

      const result = await createApplication(formData);

      if (!result.success) {
        setSubmitError(result.error || 'Failed to create application');
      }
      // On success, the server action will redirect
    } catch (error) {
      // Redirect errors are thrown, so we need to rethrow them
      if (error instanceof Error && error.message === 'NEXT_REDIRECT') {
        throw error;
      }
      setSubmitError('An unexpected error occurred');
    } finally {
      setIsSubmitting(false);
    }
  };

  const renderStep = () => {
    switch (currentStep) {
      case 0:
        return (
          <BasicInfoStep
            data={data}
            errors={errors}
            onUpdate={updateData}
          />
        );
      case 1:
        return (
          <SourceConfigStep
            data={data}
            errors={errors}
            onUpdate={updateData}
          />
        );
      case 2:
        return (
          <EnvironmentsStep
            data={data}
            errors={errors}
            onUpdate={updateData}
          />
        );
      case 3:
        return <ReviewStep data={data} />;
      default:
        return null;
    }
  };

  return (
    <div className="space-y-6">
      {/* Progress Steps */}
      <nav aria-label="Progress">
        <ol className="flex items-center">
          {STEPS.map((step, index) => (
            <li
              key={step.id}
              className={`relative ${index !== STEPS.length - 1 ? 'flex-1' : ''}`}
            >
              <div className="flex items-center">
                <button
                  type="button"
                  onClick={() => index < currentStep && setCurrentStep(index)}
                  disabled={index > currentStep}
                  className={`
                    relative flex h-10 w-10 items-center justify-center rounded-full border-2 transition-colors
                    ${
                      index < currentStep
                        ? 'border-[var(--status-success)] bg-[var(--status-success)] text-white cursor-pointer'
                        : index === currentStep
                        ? 'border-[var(--accent-blue)] bg-[var(--accent-blue)] text-white'
                        : 'border-[var(--border-default)] bg-[var(--background-secondary)] text-[var(--text-tertiary)]'
                    }
                  `}
                  aria-current={index === currentStep ? 'step' : undefined}
                >
                  {index < currentStep ? (
                    <Check className="h-5 w-5" />
                  ) : (
                    <span className="text-sm font-medium">{index + 1}</span>
                  )}
                </button>
                {index !== STEPS.length - 1 && (
                  <div
                    className={`
                      h-0.5 flex-1 mx-2
                      ${index < currentStep ? 'bg-[var(--status-success)]' : 'bg-[var(--border-default)]'}
                    `}
                  />
                )}
              </div>
              <div className="mt-2 hidden sm:block">
                <p
                  className={`text-xs font-medium ${
                    index <= currentStep
                      ? 'text-[var(--text-primary)]'
                      : 'text-[var(--text-tertiary)]'
                  }`}
                >
                  {step.title}
                </p>
                <p className="text-xs text-[var(--text-tertiary)]">
                  {step.description}
                </p>
              </div>
            </li>
          ))}
        </ol>
      </nav>

      {/* Step Content */}
      <Card padding="lg">
        {renderStep()}

        {/* Error Message */}
        {submitError && (
          <div className="mt-4 p-3 rounded-md bg-[var(--status-error)]/10 border border-[var(--status-error)]/20">
            <p className="text-sm text-[var(--status-error)]">{submitError}</p>
          </div>
        )}
      </Card>

      {/* Navigation Buttons */}
      <div className="flex items-center justify-between">
        <Button
          variant="ghost"
          onClick={handleBack}
          disabled={currentStep === 0}
        >
          <ChevronLeft className="h-4 w-4" />
          Back
        </Button>

        <div className="flex items-center gap-2">
          <Button
            variant="secondary"
            onClick={() => router.push('/applications')}
          >
            Cancel
          </Button>

          {currentStep < STEPS.length - 1 ? (
            <Button onClick={handleNext}>
              Next
              <ChevronRight className="h-4 w-4" />
            </Button>
          ) : (
            <Button onClick={handleSubmit} loading={isSubmitting}>
              Create Application
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}

ApplicationWizard.displayName = 'ApplicationWizard';
