"use client";

import * as React from "react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import type { Application } from "@/types";
import { useApplicationEvents, type ApplicationEventMessage } from "@/hooks";
import { toast } from "@/components/toast";
import {
  Plus,
  Trash2,
  Save,
  Eye,
  EyeOff,
  Rocket,
  Loader2,
  Lock,
  Variable,
  AlertCircle,
  CheckCircle,
  Info,
  FileText,
  Upload,
} from "lucide-react";

interface EnvVar {
  key: string;
  value: string;
  is_secret: boolean;
  value_is_masked?: boolean;
}

interface ApplicationEnvVarsTabProps {
  application: Application;
}

/**
 * Environment Variables tab for application detail page.
 * Allows users to add/edit/remove env vars.
 * Saving shows a toast asking if the user wants to redeploy.
 * "Save & Redeploy" triggers an actual redeployment and shows a real-time
 * progress banner in the bottom-right corner.
 */
export function ApplicationEnvVarsTab({
  application,
}: ApplicationEnvVarsTabProps) {
  const [envVars, setEnvVars] = React.useState<EnvVar[]>([]);
  const [isLoading, setIsLoading] = React.useState(true);
  const [isSaving, setIsSaving] = React.useState(false);
  const [isDeploying, setIsDeploying] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [saveSuccess, setSaveSuccess] = React.useState(false);
  const [hasChanges, setHasChanges] = React.useState(false);
  const [visibleSecrets, setVisibleSecrets] = React.useState<Set<number>>(
    new Set(),
  );
  const originalVarsRef = React.useRef<string>("");
  const [showPasteModal, setShowPasteModal] = React.useState(false);
  const [pasteContent, setPasteContent] = React.useState("");

  const fetchEnvVars = React.useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const response = await fetch(
        `/api/applications/${application.appId}/env-vars`,
        { credentials: "include" },
      );
      if (!response.ok) {
        throw new Error("Failed to fetch environment variables");
      }
      const data = await response.json();
      const vars = data.variables || [];
      setEnvVars(vars);
      originalVarsRef.current = JSON.stringify(vars);
      setHasChanges(false);
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to load environment variables",
      );
    } finally {
      setIsLoading(false);
    }
  }, [application.appId]);

  React.useEffect(() => {
    fetchEnvVars();
  }, [fetchEnvVars]);

  const handleApplicationEvent = React.useCallback(
    (event: ApplicationEventMessage) => {
      if (!event?.type) return;
      if (event.type === "app_env_vars_updated") {
        void fetchEnvVars();
      }
    },
    [fetchEnvVars],
  );

  useApplicationEvents({
    appId: application.appId,
    onEvent: handleApplicationEvent,
  });

  // ── variable helpers ────────────────────────────────────────────────
  const addVariable = () => {
    setEnvVars((prev) => [...prev, { key: "", value: "", is_secret: false }]);
    setHasChanges(true);
  };

  const removeVariable = (index: number) => {
    setEnvVars((prev) => prev.filter((_, i) => i !== index));
    setHasChanges(true);
  };

  const updateVariable = (
    index: number,
    field: keyof EnvVar,
    value: string | boolean,
  ) => {
    setEnvVars((prev) => {
      const updated = [...prev];
      updated[index] = {
        ...updated[index],
        [field]: value,
        ...(["value", "is_secret"].includes(field) ? { value_is_masked: false } : {}),
      };
      return updated;
    });
    setHasChanges(true);
    setSaveSuccess(false);
  };

  const toggleSecret = (index: number) => {
    updateVariable(index, "is_secret", !envVars[index].is_secret);
  };

  const toggleVisibility = (index: number) => {
    setVisibleSecrets((prev) => {
      const next = new Set(prev);
      if (next.has(index)) {
        next.delete(index);
      } else {
        next.add(index);
      }
      return next;
    });
  };

  const parseEnvFile = (content: string): EnvVar[] => {
    const lines = content.split("\n");
    const vars: EnvVar[] = [];
    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed || trimmed.startsWith("#")) continue;
      const eqIdx = trimmed.indexOf("=");
      if (eqIdx === -1) continue;
      const key = trimmed.slice(0, eqIdx).trim();
      let value = trimmed.slice(eqIdx + 1).trim();
      if (
        (value.startsWith('"') && value.endsWith('"')) ||
        (value.startsWith("'") && value.endsWith("'"))
      ) {
        value = value.slice(1, -1);
      }
      if (key) {
        const isSecret = /secret|password|key|token/i.test(key);
        vars.push({ key, value, is_secret: isSecret });
      }
    }
    return vars;
  };

  const handleImportEnv = () => {
    const parsed = parseEnvFile(pasteContent);
    if (parsed.length === 0) {
      setError("No valid KEY=VALUE pairs found");
      return;
    }
    setEnvVars((prev) => {
      const merged = [...prev];
      for (const newVar of parsed) {
        const existingIdx = merged.findIndex((v) => v.key === newVar.key);
        if (existingIdx >= 0) {
          merged[existingIdx] = newVar;
        } else {
          merged.push(newVar);
        }
      }
      return merged;
    });
    setHasChanges(true);
    setShowPasteModal(false);
    setPasteContent("");
  };

  // ── validate + save (no redeploy) ───────────────────────────────────
  /**
   * Returns true on success. Throws / sets error on failure.
   */
  const saveVariables = React.useCallback(async (): Promise<boolean> => {
    const emptyKeys = envVars.some((v) => !v.key.trim());
    if (emptyKeys) {
      setError("All variables must have a key");
      return false;
    }
    const duplicates = envVars.filter(
      (v, i) => envVars.findIndex((v2) => v2.key === v.key) !== i,
    );
    if (duplicates.length > 0) {
      setError(`Duplicate key: ${duplicates[0].key}`);
      return false;
    }

    setIsSaving(true);
    setError(null);
    setSaveSuccess(false);

    try {
      const response = await fetch(
        `/api/applications/${application.appId}/env-vars`,
        {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          credentials: "include",
          body: JSON.stringify({
            variables: envVars.map((v) => ({
              key: v.key.trim(),
              value: v.value,
              is_secret: v.is_secret,
              preserve_existing: Boolean(v.is_secret && v.value_is_masked),
            })),
          }),
        },
      );

      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(
          data.detail?.errors?.join(", ") ||
            data.detail ||
            "Failed to save environment variables",
        );
      }

      setSaveSuccess(true);
      setHasChanges(false);
      originalVarsRef.current = JSON.stringify(envVars);
      setTimeout(() => setSaveSuccess(false), 4000);
      return true;
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to save");
      return false;
    } finally {
      setIsSaving(false);
    }
  }, [application.appId, envVars]);

  // ── Save (only) ─────────────────────────────────────────────────────
  const handleSave = async () => {
    const ok = await saveVariables();
    if (!ok) return;

    // Ask the user if they want to redeploy
    toast.success("Variables saved!", {
      description: "Redeploy to apply the new values to your running app.",
      duration: 10000,
      action: {
        label: "Redeploy now",
        onClick: () => void triggerRedeploy(),
      },
    });
  };

  // ── Trigger actual redeployment ─────────────────────────────────────
  const triggerRedeploy = async () => {
    setIsDeploying(true);
    setError(null);

    try {
      const response = await fetch(`/api/applications/${application.appId}/redeploy-with-env`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
      });

      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.detail || data.error || "Failed to trigger redeployment");
      }

      await response.json().catch(() => ({}));

      toast.success("Redeployment triggered!", {
        description: "Watch the banner below for live status updates.",
      });
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Failed to redeploy";
      setError(msg);
      toast.error("Redeployment failed", { description: msg });
    } finally {
      setIsDeploying(false);
    }
  };

  // ── Save & Redeploy ─────────────────────────────────────────────────
  const handleSaveAndDeploy = async () => {
    // If there are unsaved changes, save first
    if (hasChanges) {
      const saved = await saveVariables();
      if (!saved) {
        return;
      }
    }

    await triggerRedeploy();
  };

  if (isLoading) {
    return (
      <Card padding="lg">
        <div className="flex items-center justify-center py-12">
          <Loader2 className="h-6 w-6 animate-spin text-[var(--text-tertiary)]" />
          <span className="ml-2 text-sm text-[var(--text-secondary)]">
            Loading environment variables…
          </span>
        </div>
      </Card>
    );
  }

  return (
    <>
      <div className="space-y-4">
        {/* Header */}
        <Card padding="lg">
          <div className="flex items-center justify-between mb-1">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-lg bg-[var(--accent-purple)]/10 flex items-center justify-center">
                <Variable className="h-5 w-5 text-[var(--accent-purple)]" />
              </div>
              <div>
                <h3 className="text-sm font-medium text-[var(--text-primary)]">
                  Environment Variables
                </h3>
                <p className="text-xs text-[var(--text-tertiary)]">
                  {envVars.length} variable{envVars.length !== 1 ? "s" : ""}{" "}
                  configured
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2">
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setShowPasteModal(true)}
              >
                <Upload className="h-3.5 w-3.5" />
                Import .env
              </Button>
              <Button variant="secondary" size="sm" onClick={addVariable}>
                <Plus className="h-3.5 w-3.5" />
                Add Variable
              </Button>
            </div>
          </div>
        </Card>

        {/* .env Paste Modal */}
        {showPasteModal && (
          <Card padding="lg">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2">
                <FileText className="h-4 w-4 text-[var(--accent-blue)]" />
                <h4 className="text-sm font-medium text-[var(--text-primary)]">
                  Import from .env file
                </h4>
              </div>
              <button
                onClick={() => {
                  setShowPasteModal(false);
                  setPasteContent("");
                }}
                className="text-xs text-[var(--text-tertiary)] hover:text-[var(--text-primary)]"
              >
                Cancel
              </button>
            </div>
            <p className="text-xs text-[var(--text-tertiary)] mb-2">
              Paste your .env file contents below. Lines starting with # are
              ignored. Variables containing &quot;secret&quot;,
              &quot;password&quot;, &quot;key&quot;, or &quot;token&quot; in
              their name will be automatically marked as secrets.
            </p>
            <textarea
              value={pasteContent}
              onChange={(e) => setPasteContent(e.target.value)}
              placeholder={`DATABASE_URL=mongodb+srv://user:pass@host/db\nSECRET_KEY=mysecret\n# This is a comment\nPORT=3000`}
              rows={8}
              className="w-full px-3 py-2 rounded-md border border-[var(--border-default)] bg-[var(--background-secondary)] text-sm text-[var(--text-primary)] font-mono placeholder:text-[var(--text-tertiary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-blue)] resize-y"
            />
            <div className="flex justify-end gap-2 mt-3">
              <Button
                variant="secondary"
                size="sm"
                onClick={() => {
                  setShowPasteModal(false);
                  setPasteContent("");
                }}
              >
                Cancel
              </Button>
              <Button
                size="sm"
                onClick={handleImportEnv}
                disabled={!pasteContent.trim()}
              >
                <Upload className="h-3.5 w-3.5" />
                Import{" "}
                {pasteContent.trim()
                  ? `(${parseEnvFile(pasteContent).length} vars)`
                  : ""}
              </Button>
            </div>
          </Card>
        )}

        {/* Info banner */}
        <div className="flex items-start gap-2 px-4 py-3 rounded-lg bg-[var(--accent-blue)]/5 border border-[var(--accent-blue)]/15">
          <Info className="h-4 w-4 text-[var(--accent-blue)] mt-0.5 flex-shrink-0" />
          <p className="text-xs text-[var(--text-secondary)]">
            Changes to environment variables require a redeployment to take
            effect. Secret values are encrypted and stored in AWS Secrets
            Manager.
          </p>
        </div>

        {/* Error */}
        {error && (
          <div className="flex items-start gap-2 px-4 py-3 rounded-lg bg-[var(--status-error)]/10 border border-[var(--status-error)]/20">
            <AlertCircle className="h-4 w-4 text-[var(--status-error)] mt-0.5 flex-shrink-0" />
            <p className="text-sm text-[var(--status-error)]">{error}</p>
          </div>
        )}

        {/* Save success */}
        {saveSuccess && (
          <div className="flex items-start gap-2 px-4 py-3 rounded-lg bg-[var(--status-success)]/10 border border-[var(--status-success)]/20">
            <CheckCircle className="h-4 w-4 text-[var(--status-success)] mt-0.5 flex-shrink-0" />
            <p className="text-sm text-[var(--status-success)]">
              Variables saved successfully
            </p>
          </div>
        )}

        {/* Variables List */}
        {envVars.length === 0 ? (
          <Card padding="lg">
            <div className="text-center py-8">
              <Variable className="h-8 w-8 text-[var(--text-tertiary)] mx-auto mb-3" />
              <p className="text-sm text-[var(--text-secondary)] mb-1">
                No environment variables configured
              </p>
              <p className="text-xs text-[var(--text-tertiary)] mb-4">
                Add variables like API keys, database URLs, or feature flags.
              </p>
              <Button variant="secondary" size="sm" onClick={addVariable}>
                <Plus className="h-3.5 w-3.5" />
                Add Your First Variable
              </Button>
            </div>
          </Card>
        ) : (
          <Card padding="none">
            {/* Table header */}
            <div className="grid grid-cols-[1fr_1fr_auto_auto] gap-3 px-4 py-2.5 bg-[var(--background-tertiary)] border-b border-[var(--border-default)] text-xs font-medium text-[var(--text-tertiary)] uppercase tracking-wider">
              <span>Key</span>
              <span>Value</span>
              <span className="text-center">Secret</span>
              <span></span>
            </div>

            {/* Rows */}
            <div className="divide-y divide-[var(--border-default)]">
              {envVars.map((envVar, index) => (
                <div
                  key={index}
                  className="grid grid-cols-[1fr_1fr_auto_auto] gap-3 px-4 py-3 items-center hover:bg-[var(--background-hover)] transition-colors"
                >
                  {/* Key */}
                  <input
                    type="text"
                    value={envVar.key}
                    onChange={(e) =>
                      updateVariable(
                        index,
                        "key",
                        e.target.value.toUpperCase().replace(/[^A-Z0-9_]/g, ""),
                      )
                    }
                    placeholder="VARIABLE_NAME"
                    className="w-full px-3 py-1.5 rounded-md border border-[var(--border-default)] bg-[var(--background-secondary)] text-sm text-[var(--text-primary)] font-mono placeholder:text-[var(--text-tertiary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-blue)]"
                  />

                  {/* Value */}
                  <div className="relative flex items-center gap-1">
                    <input
                      type={
                        envVar.is_secret && !visibleSecrets.has(index)
                          ? "password"
                          : "text"
                      }
                      value={envVar.value}
                      onChange={(e) =>
                        updateVariable(index, "value", e.target.value)
                      }
                      placeholder="value"
                      className="w-full px-3 py-1.5 pr-8 rounded-md border border-[var(--border-default)] bg-[var(--background-secondary)] text-sm text-[var(--text-primary)] font-mono placeholder:text-[var(--text-tertiary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-blue)]"
                    />
                    {envVar.is_secret && (
                      <button
                        type="button"
                        onClick={() => toggleVisibility(index)}
                        className="absolute right-2 text-[var(--text-tertiary)] hover:text-[var(--text-secondary)] transition-colors"
                      >
                        {visibleSecrets.has(index) ? (
                          <EyeOff className="h-3.5 w-3.5" />
                        ) : (
                          <Eye className="h-3.5 w-3.5" />
                        )}
                      </button>
                    )}
                  </div>

                  {/* Secret Toggle */}
                  <button
                    type="button"
                    onClick={() => toggleSecret(index)}
                    className={`flex items-center justify-center w-8 h-8 rounded-md transition-colors ${
                      envVar.is_secret
                        ? "bg-[var(--accent-purple)]/15 text-[var(--accent-purple)]"
                        : "bg-[var(--background-tertiary)] text-[var(--text-tertiary)] hover:text-[var(--text-secondary)]"
                    }`}
                    title={
                      envVar.is_secret
                        ? "Stored as secret (encrypted)"
                        : "Mark as secret"
                    }
                  >
                    <Lock className="h-3.5 w-3.5" />
                  </button>

                  {/* Delete */}
                  <button
                    type="button"
                    onClick={() => removeVariable(index)}
                    className="flex items-center justify-center w-8 h-8 rounded-md text-[var(--text-tertiary)] hover:text-[var(--status-error)] hover:bg-[var(--status-error)]/10 transition-colors"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>

            {/* Add more row */}
            <div className="px-4 py-2 border-t border-[var(--border-default)]">
              <button
                type="button"
                onClick={addVariable}
                className="flex items-center gap-1.5 text-xs text-[var(--accent-blue)] hover:text-[var(--text-primary)] transition-colors py-1"
              >
                <Plus className="h-3 w-3" />
                Add another variable
              </button>
            </div>
          </Card>
        )}

        {/* Action Bar */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            {envVars.filter((v) => v.is_secret).length > 0 && (
              <Badge variant="neutral" className="text-xs">
                <Lock className="h-3 w-3 mr-1" />
                {envVars.filter((v) => v.is_secret).length} secret
                {envVars.filter((v) => v.is_secret).length !== 1 ? "s" : ""}
              </Badge>
            )}
          </div>
          <div className="flex items-center gap-2">
            {/* Save only — shows a toast asking to redeploy */}
            <Button
              variant="secondary"
              onClick={handleSave}
              loading={isSaving}
              disabled={!hasChanges || isSaving || isDeploying}
            >
              <Save className="h-4 w-4" />
              Save
            </Button>

            {/* Save & Redeploy — saves then triggers real redeployment */}
            <Button
              onClick={handleSaveAndDeploy}
              loading={isDeploying}
              disabled={isDeploying || isSaving}
            >
              <Rocket className="h-4 w-4" />
              Save &amp; Redeploy
            </Button>
          </div>
        </div>
      </div>
    </>
  );
}

ApplicationEnvVarsTab.displayName = "ApplicationEnvVarsTab";
