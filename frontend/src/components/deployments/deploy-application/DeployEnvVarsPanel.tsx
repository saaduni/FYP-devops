'use client';

import * as React from 'react';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import {
  Variable,
  Plus,
  Trash2,
  Lock,
  ChevronDown,
  ChevronUp,
  Upload,
  Save,
  Loader2,
  CheckCircle,
  AlertCircle,
  Server,
  Monitor,
  AlertTriangle,
} from 'lucide-react';


interface SuggestedEnvVar {
  key: string;
  required: boolean;
  description: string;
}

export interface ComponentInfo {
  id: string;
  name: string;
  framework: string;
  path: string;
  database?: string;
  suggestedEnvVars?: SuggestedEnvVar[];
}

interface EnvVar {
  key: string;
  value: string;
  is_secret: boolean;
}

interface ComponentEnvVars {
  [componentId: string]: EnvVar[];
}

interface DeployEnvVarsPanelProps {
  appId: string;
  components?: ComponentInfo[];
  onEnvVarsSaved?: () => void;
  onSaveRef?: React.MutableRefObject<(() => Promise<boolean>) | null>;
}

/**
 * Per-component environment variables panel for the deploy page sidebar.
 * Shows sections for each component (frontend, backend) with AI-suggested
 * required env vars. Users fill in values before deploying so the app
 * starts successfully.
 */
export function DeployEnvVarsPanel({ appId, components = [], onEnvVarsSaved, onSaveRef }: DeployEnvVarsPanelProps) {
  const [isExpanded, setIsExpanded] = React.useState(true);
  const [componentEnvVars, setComponentEnvVars] = React.useState<ComponentEnvVars>({});
  const [isLoading, setIsLoading] = React.useState(false);
  const [isSaving, setIsSaving] = React.useState(false);
  const [showPaste, setShowPaste] = React.useState<string | null>(null);
  const [pasteContent, setPasteContent] = React.useState('');
  const [saveSuccess, setSaveSuccess] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const lastSavedSignatureRef = React.useRef('[]');
  const initializedForRef = React.useRef<string>('');
  const fetchedForRef = React.useRef<string>('');

  const buildValidVarsSignature = React.useCallback((varsByComponent: ComponentEnvVars) => {
    const validVars = Object.values(varsByComponent)
      .flat()
      .filter(v => v.key.trim() && v.value.trim())
      .map(v => ({
        key: v.key.trim(),
        value: v.value,
        is_secret: !!v.is_secret,
      }))
      .sort((a, b) => {
        if (a.key !== b.key) return a.key.localeCompare(b.key);
        if (a.value !== b.value) return a.value.localeCompare(b.value);
        return Number(a.is_secret) - Number(b.is_secret);
      });

    return JSON.stringify(validVars);
  }, []);

  // Initialize / re-initialize component sections whenever the component list changes.
  // Using a signature ref instead of a boolean so switching from [frontend,backend]
  // to [frontend] actually resets the panel to the new list.
  React.useEffect(() => {
    const currentIds = components.map(c => c.id).sort().join(',');
    if (components.length > 0 && currentIds !== initializedForRef.current) {
      initializedForRef.current = currentIds;

      const initial: ComponentEnvVars = {};
      for (const comp of components) {
        const vars: EnvVar[] = [];
        if (comp.suggestedEnvVars?.length) {
          for (const sug of comp.suggestedEnvVars) {
            if (sug.key === 'PORT' || sug.key === 'NODE_ENV') continue;
            vars.push({
              key: sug.key,
              value: '',
              is_secret: /secret|password|key|token|uri/i.test(sug.key),
            });
          }
        }
        initial[comp.id] = vars;
      }

      // Merge with any existing user-entered values for components that still exist,
      // and drop entries for components that are no longer present.
      setComponentEnvVars(prev => {
        const validIds = new Set(components.map(c => c.id));
        const next: ComponentEnvVars = {};
        for (const comp of components) {
          const newVars = initial[comp.id];
          const oldVars = prev[comp.id] || [];
          const oldKeys = new Set(oldVars.map(v => v.key));
          const merged = [...oldVars];
          for (const v of newVars) {
            if (!oldKeys.has(v.key)) {
              merged.push(v);
            }
          }
          next[comp.id] = merged;
        }
        // Also keep any user-added custom vars for still-valid components
        for (const id of Object.keys(prev)) {
          if (validIds.has(id) && !next[id]) {
            next[id] = prev[id];
          }
        }
        return next;
      });
    }
  }, [components]);

  // Fetch any previously saved env vars once per unique component list.
  React.useEffect(() => {
    const currentIds = components.map(c => c.id).sort().join(',');
    if (isExpanded && currentIds && currentIds !== fetchedForRef.current) {
      fetchedForRef.current = currentIds;
      (async () => {
        setIsLoading(true);
        try {
          const res = await fetch(`/api/applications/${appId}/env-vars`, {
            credentials: 'include',
          });
          if (res.ok) {
            const data = await res.json();
            const existing: EnvVar[] = data.variables || [];
            lastSavedSignatureRef.current = buildValidVarsSignature({
              default: existing,
            });
            if (existing.length > 0 && components.length > 0) {
              setComponentEnvVars(prev => {
                const updated: ComponentEnvVars = {};
                for (const id of Object.keys(prev)) {
                  updated[id] = [...prev[id]];
                }
                const backendComp = components.find(c =>
                  c.id === 'backend' || c.framework?.toLowerCase().includes('express') ||
                  c.framework?.toLowerCase().includes('django') ||
                  c.framework?.toLowerCase().includes('flask') ||
                  c.framework?.toLowerCase().includes('fastapi')
                );
                const targetComp = backendComp || components[0];
                if (targetComp) {
                  const existingKeys = new Set((updated[targetComp.id] || []).map(v => v.key));
                  const merged = [...(updated[targetComp.id] || [])];
                  for (const v of existing) {
                    if (!existingKeys.has(v.key)) {
                      merged.push(v);
                      existingKeys.add(v.key);
                    } else {
                      const idx = merged.findIndex(m => m.key === v.key);
                      if (idx >= 0 && !merged[idx].value && v.value) {
                        merged[idx] = { ...merged[idx], value: v.value };
                      }
                    }
                  }
                  updated[targetComp.id] = merged;
                }
                return updated;
              });
            }
          }
        } catch {}
        setIsLoading(false);
      })();
    }
  }, [appId, buildValidVarsSignature, components, isExpanded]);

  const addVariable = (componentId: string) => {
    setComponentEnvVars(prev => ({
      ...prev,
      [componentId]: [...(prev[componentId] || []), { key: '', value: '', is_secret: false }],
    }));
  };

  const removeVariable = (componentId: string, index: number) => {
    setComponentEnvVars(prev => ({
      ...prev,
      [componentId]: (prev[componentId] || []).filter((_, i) => i !== index),
    }));
  };

  const updateVariable = (componentId: string, index: number, field: keyof EnvVar, value: string | boolean) => {
    setComponentEnvVars(prev => {
      const updated = { ...prev };
      const vars = [...(updated[componentId] || [])];
      vars[index] = { ...vars[index], [field]: value };
      updated[componentId] = vars;
      return updated;
    });
  };

  const parseEnvFile = (content: string): EnvVar[] => {
    const lines = content.split('\n');
    const vars: EnvVar[] = [];
    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed || trimmed.startsWith('#')) continue;
      const eqIdx = trimmed.indexOf('=');
      if (eqIdx === -1) continue;
      const key = trimmed.slice(0, eqIdx).trim();
      let val = trimmed.slice(eqIdx + 1).trim();
      if ((val.startsWith('"') && val.endsWith('"')) || (val.startsWith("'") && val.endsWith("'"))) {
        val = val.slice(1, -1);
      }
      if (key) {
        const isSecret = /secret|password|key|token/i.test(key);
        vars.push({ key, value: val, is_secret: isSecret });
      }
    }
    return vars;
  };

  const handleImport = (componentId: string) => {
    const parsed = parseEnvFile(pasteContent);
    if (parsed.length === 0) {
      setError('No valid KEY=VALUE pairs found');
      return;
    }
    setComponentEnvVars(prev => {
      const merged = [...(prev[componentId] || [])];
      for (const newVar of parsed) {
        const idx = merged.findIndex(v => v.key === newVar.key);
        if (idx >= 0) merged[idx] = newVar;
        else merged.push(newVar);
      }
      return { ...prev, [componentId]: merged };
    });
    setShowPaste(null);
    setPasteContent('');
  };

  const handleSave = async (): Promise<boolean> => {
    const currentSignature = buildValidVarsSignature(componentEnvVars);
    if (currentSignature === lastSavedSignatureRef.current) return true;

    const allVars: EnvVar[] = [];
    for (const compId of Object.keys(componentEnvVars)) {
      allVars.push(...componentEnvVars[compId]);
    }

    // Nothing to save — still a success
    if (allVars.length === 0) return true;

    const emptyKeys = allVars.some(v => !v.key.trim());
    if (emptyKeys) {
      setError('All variables must have a key');
      return false;
    }

    // Warn about required vars that are still empty (skip confirm when auto-saving)
    const missingRequired: string[] = [];
    for (const comp of components) {
      const compVars = componentEnvVars[comp.id] || [];
      for (const sug of comp.suggestedEnvVars || []) {
        if (sug.required) {
          const found = compVars.find(v => v.key === sug.key);
          if (!found || !found.value.trim()) {
            missingRequired.push(`${sug.key} (${comp.name})`);
          }
        }
      }
    }

    if (missingRequired.length > 0) {
      const proceed = window.confirm(
        `⚠ Required env vars missing:\n\n${missingRequired.join('\n')}\n\nThe app may fail to start without these. Deploy anyway?`
      );
      if (!proceed) return false;
    }

    setIsSaving(true);
    setError(null);
    try {
      const validVars = allVars.filter(v => v.key.trim() && v.value.trim());
      const res = await fetch(`/api/applications/${appId}/env-vars`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({
          variables: validVars.map(v => ({
            key: v.key.trim(),
            value: v.value,
            is_secret: v.is_secret,
          })),
        }),
      });
      if (!res.ok) throw new Error('Failed to save');
      lastSavedSignatureRef.current = currentSignature;
      setSaveSuccess(true);
      setTimeout(() => setSaveSuccess(false), 3000);
      onEnvVarsSaved?.();
      setIsSaving(false);
      return true;
    } catch (err: any) {
      setError(err.message);
      setIsSaving(false);
      return false;
    }
  };

  // Expose save function via ref so parent can auto-save before deploy
  React.useEffect(() => {
    if (onSaveRef) {
      onSaveRef.current = handleSave as () => Promise<boolean>;
    }
    return () => {
      if (onSaveRef) onSaveRef.current = null;
    };
  }, [buildValidVarsSignature, componentEnvVars, components]);

  const totalVars = Object.values(componentEnvVars).reduce((sum, vars) => sum + vars.length, 0);
  const hasRequiredEmpty = components.some(comp => {
    const compVars = componentEnvVars[comp.id] || [];
    return (comp.suggestedEnvVars || []).some(sug =>
      sug.required && (!compVars.find(v => v.key === sug.key)?.value?.trim())
    );
  });

  const getComponentIcon = (comp: ComponentInfo) => {
    const fw = comp.framework?.toLowerCase() || '';
    if (fw.includes('react') || fw.includes('vue') || fw.includes('angular') || fw.includes('next')) {
      return <Monitor className="h-3.5 w-3.5 text-[var(--accent-blue)]" />;
    }
    return <Server className="h-3.5 w-3.5 text-[var(--accent-green)]" />;
  };

  const getComponentLabel = (comp: ComponentInfo) => {
    return comp.name || comp.id.charAt(0).toUpperCase() + comp.id.slice(1);
  };

  return (
    <Card padding="none" className="overflow-hidden">
      {/* Header */}
      <button
        onClick={() => setIsExpanded(!isExpanded)}
        className="w-full flex items-center justify-between px-4 py-3 bg-[var(--background-secondary)] hover:bg-[var(--background-hover)] transition-colors"
      >
        <div className="flex items-center gap-2">
          <Variable className="h-4 w-4 text-[var(--accent-purple)]" />
          <span className="text-sm font-medium text-[var(--text-primary)]">
            Environment Variables
          </span>
          {totalVars > 0 && (
            <Badge variant="neutral" className="text-[10px]">{totalVars}</Badge>
          )}
          {hasRequiredEmpty && (
            <AlertTriangle className="h-3.5 w-3.5 text-[var(--status-warning)]" />
          )}
        </div>
        {isExpanded ? (
          <ChevronUp className="h-4 w-4 text-[var(--text-tertiary)]" />
        ) : (
          <ChevronDown className="h-4 w-4 text-[var(--text-tertiary)]" />
        )}
      </button>

      {/* Expanded content */}
      {isExpanded && (
        <div className="px-4 py-3 space-y-4 border-t border-[var(--border-default)]">
          {isLoading ? (
            <div className="flex items-center gap-2 py-4 justify-center">
              <Loader2 className="h-4 w-4 animate-spin text-[var(--text-tertiary)]" />
              <span className="text-xs text-[var(--text-tertiary)]">Loading...</span>
            </div>
          ) : components.length === 0 ? (
            <SingleComponentSection
              component={{ id: 'default', name: 'Application', framework: '', path: '' }}
              envVars={componentEnvVars['default'] || []}
              onAddVar={() => addVariable('default')}
              onRemoveVar={(i) => removeVariable('default', i)}
              onUpdateVar={(i, f, v) => updateVariable('default', i, f, v)}
              showPaste={showPaste === 'default'}
              onTogglePaste={() => setShowPaste(showPaste === 'default' ? null : 'default')}
              pasteContent={pasteContent}
              onPasteChange={setPasteContent}
              onImport={() => handleImport('default')}
            />
          ) : (
            components.map(comp => (
              <div key={comp.id} className="space-y-2">
                {/* Component header */}
                <div className="flex items-center gap-2">
                  {getComponentIcon(comp)}
                  <span className="text-xs font-semibold text-[var(--text-primary)]">
                    {getComponentLabel(comp)}
                  </span>
                  <span className="text-[10px] text-[var(--text-tertiary)]">
                    {comp.framework}
                  </span>
                  {comp.database && comp.database !== 'none' && (
                    <Badge variant="neutral" className="text-[9px]">
                      {comp.database}
                    </Badge>
                  )}
                </div>

                {/* Required env var suggestions */}
                {comp.suggestedEnvVars?.filter(s => s.required).length ? (
                  <div className="rounded-md bg-[var(--background-tertiary)] border border-[var(--border-default)] p-2 space-y-1">
                    <p className="text-[10px] font-medium text-[var(--status-warning)] flex items-center gap-1">
                      <AlertTriangle className="h-3 w-3" /> Required for startup
                    </p>
                    {comp.suggestedEnvVars
                      .filter(s => s.required)
                      .map(sug => {
                        const existing = (componentEnvVars[comp.id] || []).find(v => v.key === sug.key);
                        const isFilled = existing?.value?.trim();
                        return (
                          <div key={sug.key} className="flex items-start gap-1.5">
                            <div className={`w-1.5 h-1.5 rounded-full mt-1 ${isFilled ? 'bg-emerald-400' : 'bg-red-400'}`} />
                            <div>
                              <span className="text-[10px] font-mono font-medium text-[var(--text-primary)]">
                                {sug.key}
                              </span>
                              <p className="text-[9px] text-[var(--text-tertiary)]">{sug.description}</p>
                            </div>
                          </div>
                        );
                      })}
                  </div>
                ) : null}

                {/* Env var inputs */}
                <SingleComponentSection
                  component={comp}
                  envVars={componentEnvVars[comp.id] || []}
                  onAddVar={() => addVariable(comp.id)}
                  onRemoveVar={(i) => removeVariable(comp.id, i)}
                  onUpdateVar={(i, f, v) => updateVariable(comp.id, i, f, v)}
                  showPaste={showPaste === comp.id}
                  onTogglePaste={() => setShowPaste(showPaste === comp.id ? null : comp.id)}
                  pasteContent={pasteContent}
                  onPasteChange={setPasteContent}
                  onImport={() => handleImport(comp.id)}
                />
              </div>
            ))
          )}

          {/* Error/Success */}
          {error && (
            <div className="flex items-center gap-1 text-[10px] text-red-400">
              <AlertCircle className="h-3 w-3" /> {error}
            </div>
          )}
          {saveSuccess && (
            <div className="flex items-center gap-1 text-[10px] text-emerald-400">
              <CheckCircle className="h-3 w-3" /> Saved — env vars will be injected on deploy
            </div>
          )}

          {/* Save button */}
          {totalVars > 0 && (
            <Button
              size="sm"
              variant="secondary"
              onClick={handleSave}
              loading={isSaving}
              className="w-full text-[10px]"
            >
              <Save className="h-3 w-3" /> Save All Variables
            </Button>
          )}
        </div>
      )}
    </Card>
  );
}

/* ── Sub-component for a single component's env var list ── */

interface SingleComponentSectionProps {
  component: ComponentInfo;
  envVars: EnvVar[];
  onAddVar: () => void;
  onRemoveVar: (index: number) => void;
  onUpdateVar: (index: number, field: keyof EnvVar, value: string | boolean) => void;
  showPaste: boolean;
  onTogglePaste: () => void;
  pasteContent: string;
  onPasteChange: (val: string) => void;
  onImport: () => void;
}

function SingleComponentSection({
  envVars,
  onAddVar,
  onRemoveVar,
  onUpdateVar,
  showPaste,
  onTogglePaste,
  pasteContent,
  onPasteChange,
  onImport,
}: SingleComponentSectionProps) {
  return (
    <div className="space-y-2">
      {/* Quick actions */}
      <div className="flex items-center gap-2">
        <button
          onClick={onAddVar}
          className="flex items-center gap-1 text-[10px] text-[var(--accent-blue)] hover:underline"
        >
          <Plus className="h-3 w-3" /> Add
        </button>
        <button
          onClick={onTogglePaste}
          className="flex items-center gap-1 text-[10px] text-[var(--accent-blue)] hover:underline"
        >
          <Upload className="h-3 w-3" /> Paste .env
        </button>
      </div>

      {/* Paste area */}
      {showPaste && (
        <div className="space-y-2">
          <textarea
            value={pasteContent}
            onChange={e => onPasteChange(e.target.value)}
            placeholder="VARIABLE=value"
            rows={4}
            className="w-full px-2 py-1.5 rounded border border-[var(--border-default)] bg-[var(--background-tertiary)] text-xs font-mono text-[var(--text-primary)] placeholder:text-[var(--text-tertiary)] focus:outline-none focus:ring-1 focus:ring-[var(--accent-blue)] resize-y"
          />
          <Button size="sm" onClick={onImport} disabled={!pasteContent.trim()} className="text-[10px] w-full">
            Import {pasteContent.trim() ? `(${pasteContent.split('\n').filter(l => l.includes('=')).length})` : ''}
          </Button>
        </div>
      )}

      {/* Variables list */}
      {envVars.length === 0 ? (
        <p className="text-[10px] text-[var(--text-tertiary)] text-center py-1">
          No variables configured
        </p>
      ) : (
        <div className="space-y-1.5 max-h-[200px] overflow-y-auto">
          {envVars.map((v, i) => (
            <div key={i} className="flex items-center gap-1.5">
              <input
                type="text"
                value={v.key}
                onChange={e => onUpdateVar(i, 'key', e.target.value.toUpperCase().replace(/[^A-Z0-9_]/g, ''))}
                placeholder="KEY"
                className="flex-1 px-1.5 py-1 rounded border border-[var(--border-default)] bg-[var(--background-tertiary)] text-[10px] font-mono text-[var(--text-primary)] min-w-0"
              />
              <input
                type={v.is_secret ? 'password' : 'text'}
                value={v.value}
                onChange={e => onUpdateVar(i, 'value', e.target.value)}
                placeholder="value"
                className="flex-1 px-1.5 py-1 rounded border border-[var(--border-default)] bg-[var(--background-tertiary)] text-[10px] font-mono text-[var(--text-primary)] min-w-0"
              />
              <button
                onClick={() => onUpdateVar(i, 'is_secret', !v.is_secret)}
                className={`p-1 rounded ${v.is_secret ? 'text-[var(--accent-purple)]' : 'text-[var(--text-tertiary)]'}`}
              >
                <Lock className="h-3 w-3" />
              </button>
              <button
                onClick={() => onRemoveVar(i)}
                className="p-1 rounded text-[var(--text-tertiary)] hover:text-red-400"
              >
                <Trash2 className="h-3 w-3" />
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

DeployEnvVarsPanel.displayName = 'DeployEnvVarsPanel';
