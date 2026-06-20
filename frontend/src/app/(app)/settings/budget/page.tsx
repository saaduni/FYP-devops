'use client';

import { useState, useEffect } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { DollarSign, Check, AlertCircle } from 'lucide-react';
import { cn } from '@/lib/utils';
import { getBudget, updateBudget, getCostThreshold, updateCostThreshold } from '@/lib/actions/settings';

export default function BudgetSettingsPage() {
  const [budgetLimit, setBudgetLimit] = useState<string>('');
  const [costThreshold, setCostThreshold] = useState<number>(100);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [success, setSuccess] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetchSettings = async () => {
      try {
        const [budgetResult, costResult] = await Promise.all([
          getBudget(),
          getCostThreshold(),
        ]);

        if (budgetResult.success && budgetResult.data) {
          setBudgetLimit(budgetResult.data.monthly_budget_limit ? String(budgetResult.data.monthly_budget_limit) : '');
        }

        if (costResult.success && costResult.data) {
          setCostThreshold(costResult.data.cost_threshold_alert);
        }

        if (!budgetResult.success && budgetResult.error) {
          setError(budgetResult.error);
        }
      } catch (err) {
        console.error('Error fetching settings:', err);
        setError('Failed to load settings');
      } finally {
        setLoading(false);
      }
    };

    fetchSettings();
  }, []);

  const handleSave = async () => {
    setSaving(true);
    setError(null);
    setSuccess(null);

    const budgetValue = budgetLimit === '' ? null : parseFloat(budgetLimit);
    if (budgetValue !== null && (isNaN(budgetValue) || budgetValue < 0)) {
      setError('Budget limit must be a positive number');
      setSaving(false);
      return;
    }

    try {
      const [budgetResult, costResult] = await Promise.all([
        updateBudget(budgetValue),
        updateCostThreshold(costThreshold),
      ]);

      if (budgetResult.success && costResult.success) {
        setSuccess('Saved');
        setTimeout(() => setSuccess(null), 3000);
      } else {
        setError(budgetResult.error || costResult.error || 'Failed to save');
      }
    } catch (err) {
      console.error('Error saving settings:', err);
      setError('Failed to save');
    } finally {
      setSaving(false);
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
    <div className="max-w-lg">
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <DollarSign className="h-5 w-5" />
            Budget
          </CardTitle>
          <CardDescription>
            Set spending limits for your deployments
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-6">
          {/* Monthly Budget Limit */}
          <div className="space-y-2">
            <label className="text-sm font-medium text-[var(--text-primary)]">
              Monthly Budget Limit
            </label>
            <p className="text-xs text-[var(--text-secondary)]">
              Max you want to spend per month. Leave empty for no limit.
            </p>
            <div className="relative">
              <span className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--text-secondary)]">$</span>
              <input
                type="number"
                min="0"
                step="1"
                value={budgetLimit}
                onChange={(e) => setBudgetLimit(e.target.value)}
                placeholder="No limit"
                className={cn(
                  "w-full pl-8 pr-4 py-2 rounded-lg border",
                  "bg-[var(--background-secondary)] border-[var(--border-default)]",
                  "text-[var(--text-primary)] placeholder:text-[var(--text-tertiary)]",
                  "focus:outline-none focus:ring-2 focus:ring-[var(--accent-blue)]",
                  "transition-all"
                )}
              />
            </div>
          </div>

          {/* Cost Alert Threshold */}
          <div className="space-y-2">
            <label className="text-sm font-medium text-[var(--text-primary)]">
              Cost Alert Threshold
            </label>
            <p className="text-xs text-[var(--text-secondary)]">
              Deployments costing more than this will ask for your approval.
            </p>
            <div className="relative">
              <span className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--text-secondary)]">$</span>
              <input
                type="number"
                min="0"
                step="1"
                value={costThreshold}
                onChange={(e) => setCostThreshold(parseFloat(e.target.value) || 0)}
                className={cn(
                  "w-full pl-8 pr-4 py-2 rounded-lg border",
                  "bg-[var(--background-secondary)] border-[var(--border-default)]",
                  "text-[var(--text-primary)] placeholder:text-[var(--text-tertiary)]",
                  "focus:outline-none focus:ring-2 focus:ring-[var(--accent-blue)]",
                  "transition-all"
                )}
              />
            </div>
          </div>

          {/* Save */}
          <div className="flex items-center gap-3 pt-2">
            <button
              onClick={handleSave}
              disabled={saving}
              className={cn(
                "px-4 py-2 rounded-lg font-medium transition-all",
                "bg-[var(--accent-blue)] text-white",
                "hover:opacity-90",
                "disabled:opacity-50 disabled:cursor-not-allowed"
              )}
            >
              {saving ? 'Saving...' : 'Save'}
            </button>

            {!!success && (
              <div className="flex items-center gap-2 text-sm text-[var(--status-success)]">
                <Check className="h-4 w-4" />
                {success}
              </div>
            )}

            {error && (
              <div className="flex items-center gap-2 text-sm text-[var(--status-error)]">
                <AlertCircle className="h-4 w-4" />
                {error}
              </div>
            )}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
