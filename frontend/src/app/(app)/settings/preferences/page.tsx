'use client';

import { useState, useEffect } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Brain, Check, AlertCircle, Globe, Cpu } from 'lucide-react';
import { cn } from '@/lib/utils';
import {
  getTechnicalLevel,
  updateTechnicalLevel,
  getRegion,
  updateRegion,
  getAIModel,
  updateAIModel,
} from '@/lib/actions/settings';

type TechnicalLevel = 'technical' | 'non_technical';

const AWS_REGIONS = [
  { value: 'us-east-1', label: 'US East (N. Virginia)' },
  { value: 'us-east-2', label: 'US East (Ohio)' },
  { value: 'us-west-1', label: 'US West (N. California)' },
  { value: 'us-west-2', label: 'US West (Oregon)' },
  { value: 'eu-west-1', label: 'Europe (Ireland)' },
  { value: 'eu-west-2', label: 'Europe (London)' },
  { value: 'eu-central-1', label: 'Europe (Frankfurt)' },
  { value: 'ap-southeast-1', label: 'Asia Pacific (Singapore)' },
  { value: 'ap-southeast-2', label: 'Asia Pacific (Sydney)' },
  { value: 'ap-northeast-1', label: 'Asia Pacific (Tokyo)' },
  { value: 'ap-south-1', label: 'Asia Pacific (Mumbai)' },
  { value: 'sa-east-1', label: 'South America (São Paulo)' },
];

/**
 * Preferences Settings Page
 * Allows users to configure AI recommendation preferences, region, and AI model
 */
export default function PreferencesSettingsPage() {
  const [technicalLevel, setTechnicalLevel] = useState<TechnicalLevel>('non_technical');
  const [defaultRegion, setDefaultRegion] = useState('us-east-1');
  const [regionAutoDetect, setRegionAutoDetect] = useState(true);
  const [preferredAiModel, setPreferredAiModel] = useState('anthropic/claude-3.5-sonnet');
  const [availableModels, setAvailableModels] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Fetch current settings on mount
  useEffect(() => {
    const fetchSettings = async () => {
      try {
        const [techResult, regionResult, aiResult] = await Promise.all([
          getTechnicalLevel(),
          getRegion(),
          getAIModel(),
        ]);

        if (techResult.success && techResult.data) {
          setTechnicalLevel(techResult.data.technical_level as TechnicalLevel);
        }
        if (regionResult.success && regionResult.data) {
          setDefaultRegion(regionResult.data.default_region);
          setRegionAutoDetect(regionResult.data.region_auto_detect);
        }
        if (aiResult.success && aiResult.data) {
          setPreferredAiModel(aiResult.data.preferred_ai_model);
          setAvailableModels(aiResult.data.available_models);
        }
        if (!techResult.success) setError(techResult.error || 'Failed to load settings');
      } catch (err) {
        console.error('Error fetching settings:', err);
        setError('Failed to load settings');
      } finally {
        setLoading(false);
      }
    };

    fetchSettings();
  }, []);

  // Handle technical level toggle change
  const handleToggle = async (value: TechnicalLevel) => {
    setSaving('technical');
    setError(null);
    setSuccess(null);

    try {
      const result = await updateTechnicalLevel(value);

      if (result.success) {
        setTechnicalLevel(value);
        setSuccess('Technical level updated');
        setTimeout(() => setSuccess(null), 3000);
      } else {
        setError(result.error || 'Failed to update technical level');
      }
    } catch (err) {
      console.error('Error updating technical level:', err);
      setError('Failed to update technical level');
    } finally {
      setSaving(null);
    }
  };

  // Handle region save
  const handleRegionSave = async () => {
    setSaving('region');
    setError(null);
    setSuccess(null);

    try {
      const result = await updateRegion(defaultRegion, regionAutoDetect);

      if (result.success) {
        setSuccess('Region settings updated');
        setTimeout(() => setSuccess(null), 3000);
      } else {
        setError(result.error || 'Failed to update region');
      }
    } catch (err) {
      console.error('Error updating region:', err);
      setError('Failed to update region');
    } finally {
      setSaving(null);
    }
  };

  // Handle AI model save
  const handleAIModelSave = async () => {
    setSaving('ai-model');
    setError(null);
    setSuccess(null);

    try {
      const result = await updateAIModel(preferredAiModel);

      if (result.success) {
        setSuccess('AI model updated');
        setTimeout(() => setSuccess(null), 3000);
      } else {
        setError(result.error || 'Failed to update AI model');
      }
    } catch (err) {
      console.error('Error updating AI model:', err);
      setError('Failed to update AI model');
    } finally {
      setSaving(null);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center py-12">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-[var(--text-primary)]" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Brain className="h-5 w-5" />
            AI Recommendation Mode
          </CardTitle>
          <CardDescription>
            Choose how you want to receive deployment recommendations from our AI
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            {/* Simple Mode */}
            <button
              onClick={() => handleToggle('non_technical')}
              disabled={!!saving}
              className={cn(
                'relative flex flex-col items-start gap-3 rounded-lg border-2 p-4 text-left transition-all',
                'hover:border-[var(--border-hover)] hover:bg-[var(--background-hover)]',
                technicalLevel === 'non_technical'
                  ? 'border-[var(--accent-blue)] bg-[var(--accent-blue)]/5'
                  : 'border-[var(--border-default)] bg-[var(--background-secondary)]',
                !!saving && 'opacity-50 cursor-not-allowed'
              )}
            >
              {technicalLevel === 'non_technical' && (
                <div className="absolute top-3 right-3">
                  <div className="flex h-5 w-5 items-center justify-center rounded-full bg-[var(--accent-blue)]">
                    <Check className="h-3 w-3 text-white" />
                  </div>
                </div>
              )}
              
              <div className="space-y-1">
                <h3 className="font-semibold text-[var(--text-primary)]">
                  Simple Mode
                </h3>
                <p className="text-sm text-[var(--text-secondary)]">
                  Perfect for beginners and non-technical users
                </p>
              </div>

              <ul className="space-y-1.5 text-xs text-[var(--text-tertiary)]">
                <li className="flex items-start gap-2">
                  <span className="text-[var(--accent-green)] mt-0.5">✓</span>
                  <span>Easy-to-understand recommendations</span>
                </li>
                <li className="flex items-start gap-2">
                  <span className="text-[var(--accent-green)] mt-0.5">✓</span>
                  <span>Guided questions to help you decide</span>
                </li>
                <li className="flex items-start gap-2">
                  <span className="text-[var(--accent-green)] mt-0.5">✓</span>
                  <span>Simple cost estimates</span>
                </li>
                <li className="flex items-start gap-2">
                  <span className="text-[var(--accent-green)] mt-0.5">✓</span>
                  <span>No technical jargon</span>
                </li>
              </ul>
            </button>

            {/* Technical Mode */}
            <button
              onClick={() => handleToggle('technical')}
              disabled={!!saving}
              className={cn(
                'relative flex flex-col items-start gap-3 rounded-lg border-2 p-4 text-left transition-all',
                'hover:border-[var(--border-hover)] hover:bg-[var(--background-hover)]',
                technicalLevel === 'technical'
                  ? 'border-[var(--accent-blue)] bg-[var(--accent-blue)]/5'
                  : 'border-[var(--border-default)] bg-[var(--background-secondary)]',
                !!saving && 'opacity-50 cursor-not-allowed'
              )}
            >
              {technicalLevel === 'technical' && (
                <div className="absolute top-3 right-3">
                  <div className="flex h-5 w-5 items-center justify-center rounded-full bg-[var(--accent-blue)]">
                    <Check className="h-3 w-3 text-white" />
                  </div>
                </div>
              )}
              
              <div className="space-y-1">
                <h3 className="font-semibold text-[var(--text-primary)]">
                  Technical Mode
                </h3>
                <p className="text-sm text-[var(--text-secondary)]">
                  For developers and DevOps engineers
                </p>
              </div>

              <ul className="space-y-1.5 text-xs text-[var(--text-tertiary)]">
                <li className="flex items-start gap-2">
                  <span className="text-[var(--accent-green)] mt-0.5">✓</span>
                  <span>Detailed cost breakdowns</span>
                </li>
                <li className="flex items-start gap-2">
                  <span className="text-[var(--accent-green)] mt-0.5">✓</span>
                  <span>Alternative deployment options</span>
                </li>
                <li className="flex items-start gap-2">
                  <span className="text-[var(--accent-green)] mt-0.5">✓</span>
                  <span>Technical analysis and trade-offs</span>
                </li>
                <li className="flex items-start gap-2">
                  <span className="text-[var(--accent-green)] mt-0.5">✓</span>
                  <span>Performance metrics and optimization tips</span>
                </li>
              </ul>
            </button>
          </div>

          {error && (
            <div className="flex items-center gap-2 text-sm text-[var(--status-error)]">
              <AlertCircle className="h-4 w-4" />
              {error}
            </div>
          )}

          {!!success && (
            <div className="flex items-center gap-2 text-sm text-[var(--status-success)]">
              <Check className="h-4 w-4" />
              {success}
            </div>
          )}

          <div className="rounded-lg bg-[var(--background-tertiary)] p-4 text-sm text-[var(--text-secondary)]">
            <p className="font-medium text-[var(--text-primary)] mb-2">
              What does this affect?
            </p>
            <ul className="space-y-1 text-xs">
              <li>• How the AI explains deployment recommendations</li>
              <li>• The level of detail in cost estimates</li>
              <li>• Whether you see technical alternatives</li>
              <li>• The complexity of questions asked during analysis</li>
            </ul>
          </div>
        </CardContent>
      </Card>

      {/* Region Settings */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Globe className="h-5 w-5" />
            Default AWS Region
          </CardTitle>
          <CardDescription>
            Choose your preferred AWS region for deployments
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex items-center gap-3">
            <input
              type="checkbox"
              id="auto-detect"
              checked={regionAutoDetect}
              onChange={(e) => setRegionAutoDetect(e.target.checked)}
              className="h-4 w-4 rounded border-[var(--border-default)]"
            />
            <label htmlFor="auto-detect" className="text-sm text-[var(--text-primary)] cursor-pointer">
              Auto-detect best region based on my location
            </label>
          </div>

          {!regionAutoDetect && (
            <div className="space-y-2">
              <label className="text-sm font-medium text-[var(--text-primary)]">
                Select Region
              </label>
              <select
                value={defaultRegion}
                onChange={(e) => setDefaultRegion(e.target.value)}
                className={cn(
                  "w-full px-3 py-2 rounded-lg border",
                  "bg-[var(--background-secondary)] border-[var(--border-default)]",
                  "text-[var(--text-primary)]",
                  "focus:outline-none focus:ring-2 focus:ring-[var(--accent-blue)]"
                )}
              >
                {AWS_REGIONS.map((region) => (
                  <option key={region.value} value={region.value}>
                    {region.label}
                  </option>
                ))}
              </select>
            </div>
          )}

          <div className="flex items-center gap-3 pt-2">
            <button
              onClick={handleRegionSave}
              disabled={saving === 'region'}
              className={cn(
                "px-4 py-2 rounded-lg font-medium transition-all",
                "bg-[var(--accent-blue)] text-white",
                "hover:opacity-90",
                "disabled:opacity-50 disabled:cursor-not-allowed"
              )}
            >
              {saving === 'region' ? 'Saving...' : 'Save Region'}
            </button>
          </div>
        </CardContent>
      </Card>

      {/* AI Model Settings */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Cpu className="h-5 w-5" />
            Preferred AI Model
          </CardTitle>
          <CardDescription>
            Select the AI model used for deployment analysis and recommendations
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-2">
            <label className="text-sm font-medium text-[var(--text-primary)]">
              AI Model
            </label>
            <select
              value={preferredAiModel}
              onChange={(e) => setPreferredAiModel(e.target.value)}
              className={cn(
                "w-full px-3 py-2 rounded-lg border",
                "bg-[var(--background-secondary)] border-[var(--border-default)]",
                "text-[var(--text-primary)]",
                "focus:outline-none focus:ring-2 focus:ring-[var(--accent-blue)]"
              )}
            >
              {availableModels.map((model) => (
                <option key={model} value={model}>
                  {model}
                </option>
              ))}
            </select>
            <p className="text-xs text-[var(--text-tertiary)]">
              Models are configured by the platform admin via environment variables.
            </p>
          </div>

          <div className="flex items-center gap-3 pt-2">
            <button
              onClick={handleAIModelSave}
              disabled={saving === 'ai-model'}
              className={cn(
                "px-4 py-2 rounded-lg font-medium transition-all",
                "bg-[var(--accent-blue)] text-white",
                "hover:opacity-90",
                "disabled:opacity-50 disabled:cursor-not-allowed"
              )}
            >
              {saving === 'ai-model' ? 'Saving...' : 'Save AI Model'}
            </button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
