'use client';

import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';

interface EnvVar {
  key: string;
  value: string;
  is_secret: boolean;
  value_is_masked?: boolean;
}

interface EnvVarsManagerProps {
  appId: string;
}

export default function EnvVarsManager({ appId }: EnvVarsManagerProps) {
  const router = useRouter();
  const [variables, setVariables] = useState<EnvVar[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [redeploying, setRedeploying] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [secretsError, setSecretsError] = useState<string | null>(null);

  useEffect(() => {
    fetchEnvVars();
  }, [appId]);

  const fetchEnvVars = async () => {
    try {
      const response = await fetch(`/api/applications/${appId}/env-vars`, {
        credentials: 'include',
        headers: {
          'Content-Type': 'application/json',
        },
      });

      if (!response.ok) {
        throw new Error('Failed to fetch environment variables');
      }

      const data = await response.json();
      setVariables(data.variables || []);
      
      // Show warning if secrets couldn't be loaded
      if (data.secrets_error) {
        setSecretsError(data.secrets_error);
      } else {
        setSecretsError(null);
      }
      
      console.log('✓ Loaded environment variables:', data.variables?.length || 0);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load environment variables');
      console.error('✗ Failed to load environment variables:', err);
    } finally {
      setLoading(false);
    }
  };

  const addVariable = () => {
    setVariables([...variables, { key: '', value: '', is_secret: false }]);
  };

  const updateVariable = (index: number, field: keyof EnvVar, value: any) => {
    const updated = [...variables];
    updated[index] = {
      ...updated[index],
      [field]: value,
      ...(['value', 'is_secret'].includes(field) ? { value_is_masked: false } : {}),
    };
    setVariables(updated);
  };

  const removeVariable = (index: number) => {
    setVariables(variables.filter((_, i) => i !== index));
  };

  const saveVariables = async (options?: { showAlert?: boolean }) => {
    const showAlert = options?.showAlert ?? true;
    // Validate variables before saving
    const invalidVars = variables.filter(v => !v.key.trim());
    if (invalidVars.length > 0) {
      setError('All variables must have a key');
      return false;
    }
    
    // Filter out empty variables
    const validVariables = variables.filter(v => v.key.trim() && v.value.trim());
    
    if (validVariables.length === 0) {
      setError('Add at least one variable with both key and value');
      return false;
    }
    
    setSaving(true);
    setError(null);

    try {
      const response = await fetch(`/api/applications/${appId}/env-vars`, {
        method: 'PUT',
        credentials: 'include',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          variables: validVariables.map((variable) => ({
            key: variable.key.trim(),
            value: variable.value,
            is_secret: variable.is_secret,
            preserve_existing: Boolean(variable.is_secret && variable.value_is_masked),
          })),
        }),
      });

      if (!response.ok) {
        const data = await response.json();
        throw new Error(data.detail || 'Failed to save environment variables');
      }

      if (showAlert) {
        alert('Environment variables saved successfully!');
      }
      
      // CRITICAL FIX: Refresh variables after save to show masked secrets
      await fetchEnvVars();
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save');
      return false;
    } finally {
      setSaving(false);
    }
  };

  const redeployWithEnvVars = async (options?: { skipConfirm?: boolean }) => {
    const skipConfirm = options?.skipConfirm ?? false;
    if (!skipConfirm && !confirm('This will redeploy your application with the updated environment variables. Continue?')) {
      return;
    }

    setRedeploying(true);
    setError(null);

    try {
      const response = await fetch(`/api/applications/${appId}/redeploy-with-env`, {
        method: 'POST',
        credentials: 'include',
        headers: {
          'Content-Type': 'application/json',
        },
      });

      if (!response.ok) {
        const data = await response.json();
        throw new Error(data.detail || 'Failed to trigger redeployment');
      }

      const data = await response.json();
      alert('Redeployment started!');
      router.push(`/deployments`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to redeploy');
    } finally {
      setRedeploying(false);
    }
  };

  const handleSaveAndRedeploy = async () => {
    const saved = await saveVariables({ showAlert: false });
    if (!saved) {
      return;
    }

    await redeployWithEnvVars({ skipConfirm: true });
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center p-8">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600"></div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-gray-900 dark:text-white">
            Environment Variables
          </h2>
          <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
            Configure environment variables for your application
          </p>
        </div>
        <button
          onClick={addVariable}
          className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors"
        >
          + Add Variable
        </button>
      </div>

      {error && (
        <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg p-4">
          <p className="text-sm text-red-800 dark:text-red-200">{error}</p>
        </div>
      )}

      {secretsError && (
        <div className="bg-yellow-50 dark:bg-yellow-900/20 border border-yellow-200 dark:border-yellow-800 rounded-lg p-4">
          <p className="text-sm text-yellow-800 dark:text-yellow-200">
            <strong>Warning:</strong> Some secrets couldn't be loaded: {secretsError}
            <br />
            Non-secret variables are still shown below.
          </p>
        </div>
      )}

      <div className="bg-white dark:bg-gray-800 rounded-lg shadow">
        {variables.length === 0 ? (
          <div className="p-12 text-center">
            <svg
              className="mx-auto h-12 w-12 text-gray-400"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"
              />
            </svg>
            <h3 className="mt-2 text-sm font-medium text-gray-900 dark:text-white">
              No environment variables
            </h3>
            <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
              Get started by adding your first environment variable
            </p>
            <button
              onClick={addVariable}
              className="mt-4 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors"
            >
              Add Variable
            </button>
          </div>
        ) : (
          <div className="divide-y divide-gray-200 dark:divide-gray-700">
            {variables.map((variable, index) => (
              <div key={index} className="p-4 flex items-center gap-4">
                <input
                  type="text"
                  placeholder="KEY"
                  value={variable.key}
                  onChange={(e) => updateVariable(index, 'key', e.target.value)}
                  className="flex-1 px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white placeholder-gray-400 focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                />
                <input
                  type={variable.is_secret ? 'password' : 'text'}
                  placeholder="value"
                  value={variable.value}
                  onChange={(e) => updateVariable(index, 'value', e.target.value)}
                  className="flex-[2] px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white placeholder-gray-400 focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                />
                <label className="flex items-center gap-2 text-sm text-gray-700 dark:text-gray-300">
                  <input
                    type="checkbox"
                    checked={variable.is_secret}
                    onChange={(e) => updateVariable(index, 'is_secret', e.target.checked)}
                    className="rounded border-gray-300 text-blue-600 focus:ring-blue-500"
                  />
                  Secret
                </label>
                <button
                  onClick={() => removeVariable(index)}
                  className="p-2 text-red-600 hover:bg-red-50 dark:hover:bg-red-900/20 rounded-lg transition-colors"
                  title="Remove variable"
                >
                  <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {variables.length > 0 && (
        <div className="flex items-center justify-between">
          <div className="bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded-lg p-4 flex-1 mr-4">
            <p className="text-sm text-blue-800 dark:text-blue-200">
              <strong>Note:</strong> Changes are saved but not applied until you redeploy.
              Click "Save & Redeploy" to apply changes immediately.
            </p>
          </div>
          <div className="flex gap-3">
            <button
              onClick={() => void saveVariables()}
              disabled={saving}
              className="px-6 py-2 bg-gray-600 text-white rounded-lg hover:bg-gray-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
            >
              {saving ? 'Saving...' : 'Save Changes'}
            </button>
            <button
              onClick={handleSaveAndRedeploy}
              disabled={redeploying}
              className="px-6 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
            >
              {redeploying ? 'Redeploying...' : 'Save & Redeploy'}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
