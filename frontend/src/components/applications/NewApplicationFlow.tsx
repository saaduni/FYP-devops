'use client';

import * as React from 'react';
import { useRouter } from 'next/navigation';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { getGitHubRepositories, getGitHubIntegrationStatus } from '@/lib/actions/settings';
import type { SourceType } from '@/types';
import { Github, FileArchive, Upload, Check, ArrowRight, Lock, Globe, Star, GitFork, Search, Loader2, AlertCircle, RefreshCw, Sparkles, Settings2, Bot, Wrench } from 'lucide-react';

type FlowStep = 'source' | 'details' | 'mode';
type DeployMode = 'ai' | 'manual';
interface SourceConfig { type: SourceType; repoOwner?: string; repoName?: string; repoBranch?: string; zipFile?: File | null; }
interface GitHubRepo { id: number; name: string; owner: string; description: string | null; isPrivate: boolean; defaultBranch: string; stars: number; forks: number; updatedAt: string; url?: string; language?: string | null; }


function getRelativeTime(dateString: string): string {
  const date = new Date(dateString), now = new Date(), diffMs = now.getTime() - date.getTime();
  const diffMins = Math.floor(diffMs / 60000), diffHours = Math.floor(diffMins / 60), diffDays = Math.floor(diffHours / 24);
  if (diffMins < 1) return 'just now';
  if (diffMins < 60) return diffMins + 'm ago';
  if (diffHours < 24) return diffHours + 'h ago';
  if (diffDays < 7) return diffDays + 'd ago';
  return date.toLocaleDateString();
}

export function NewApplicationFlow() {
  const router = useRouter();
  const [step, setStep] = React.useState<FlowStep>('source');
  const [source, setSource] = React.useState<SourceConfig>({ type: 'github' });
  const [projectName, setProjectName] = React.useState('');
  const [deployMode, setDeployMode] = React.useState<DeployMode>('ai');
  const [isCreating, setIsCreating] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const handleGitHubImport = (repo: GitHubRepo) => {
    setSource({ type: 'github', repoOwner: repo.owner, repoName: repo.name, repoBranch: repo.defaultBranch });
    setProjectName(repo.name);
    setStep('details');
  };

  const handleZipUpload = (file: File) => {
    setSource({ type: 'zip', zipFile: file });
    setProjectName(file.name.replace(/\.zip$/i, ''));
    setStep('details');
  };


  const handleContinueFromDetails = () => {
    if (!projectName.trim()) { setError('Project name is required'); return; }
    setError(null);
    setStep('mode');
  };

  const handleCreate = async () => {
    if (!projectName.trim()) { setError('Project name is required'); return; }
    setIsCreating(true); setError(null);
    try {
      const pendingAppId = crypto.randomUUID();
      const params = new URLSearchParams({
        name: projectName,
        sourceType: source.type,
        creating: '1',
        mode: deployMode,
      });
      if (source.type === 'github' && source.repoOwner && source.repoName) {
        params.set('repoOwner', source.repoOwner);
        params.set('repoName', source.repoName);
        params.set('repoBranch', source.repoBranch || 'main');
      }

      router.push(`/applications/${pendingAppId}/deploy?${params.toString()}`);

      const formData = new FormData();
      formData.set('appId', pendingAppId);
      formData.set('name', projectName);
      formData.set('sourceType', source.type);
      formData.set('techStack', 'Auto-detect');
      formData.set('environments', JSON.stringify([{ name: 'production', region: 'us-east-1', desiredResources: { vcpu: 1, memoryGb: 2, minReplicas: 1, maxReplicas: 2 } }]));

      if (source.type === 'zip' && source.zipFile) {
        // ZIP upload — use dedicated multipart endpoint
        formData.set('zipFile', source.zipFile);
        const response = await fetch('/api/applications/upload-zip', {
          method: 'POST',
          credentials: 'include',
          body: formData,
        });
        if (!response.ok) {
          throw new Error('Failed to create application from ZIP');
        }
      } else if (source.type === 'github' && source.repoOwner && source.repoName) {
        // GitHub — use JSON endpoint
        const response = await fetch('/api/applications', {
          method: 'POST',
          credentials: 'include',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            appId: pendingAppId,
            name: projectName,
            sourceType: source.type,
            techStack: 'Auto-detect',
            sourceRepo: {
              owner: source.repoOwner,
              repo: source.repoName,
              branch: source.repoBranch || 'main',
            },
            environments: [
              {
                name: 'production',
                region: 'us-east-1',
                desiredResources: { vcpu: 1, memoryGb: 2, minReplicas: 1, maxReplicas: 2 },
              },
            ],
            deploymentMode: deployMode,
          }),
        });
        if (!response.ok) {
          throw new Error('Failed to create application');
        }
      } else {
        setError('Please select a source repository or upload a ZIP file');
        setIsCreating(false);
        return;
      }
    } catch (err) {
      console.error('Application creation failed:', err);
    }
  };

  if (step === 'details') {
    return (
      <div className="max-w-3xl mx-auto space-y-6">
        <Card padding="md" className="flex items-center gap-4">
          <div className="w-12 h-12 rounded-lg bg-[var(--background-tertiary)] flex items-center justify-center">
            {source.type === 'github' ? <Github className="h-6 w-6 text-[var(--text-secondary)]" /> : <FileArchive className="h-6 w-6 text-[var(--text-secondary)]" />}
          </div>
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium text-[var(--text-primary)] truncate">{source.type === 'github' ? source.repoOwner + '/' + source.repoName : source.zipFile?.name}</p>
            <p className="text-xs text-[var(--text-tertiary)]">{source.type === 'github' ? 'Branch: ' + source.repoBranch : 'ZIP Upload'}</p>
          </div>
          <Button variant="ghost" size="sm" onClick={() => setStep('source')}>Change</Button>
        </Card>
        <div>
          <label className="text-sm font-medium text-[var(--text-secondary)] mb-2 block">Project Name</label>
          <Input placeholder="my-awesome-project" value={projectName} onChange={(e) => setProjectName(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && handleCreate()} className="text-lg" />
          <p className="text-xs text-[var(--text-tertiary)] mt-2">This will be used to identify your project</p>
        </div>
        {error && <div className="p-3 rounded-lg bg-[var(--status-error)]/10 border border-[var(--status-error)]/20"><p className="text-sm text-[var(--status-error)]">{error}</p></div>}
        <div className="flex items-center justify-between pt-4">
          <Button variant="ghost" onClick={() => setStep('source')}>Back</Button>
          <Button onClick={handleContinueFromDetails} size="lg">
            Continue
            <ArrowRight className="h-4 w-4" />
          </Button>
        </div>
      </div>
    );
  }

  if (step === 'mode') {
    return (
      <div className="max-w-3xl mx-auto space-y-6">
        <div>
          <h2 className="text-2xl font-semibold text-[var(--text-primary)]">How would you like to deploy?</h2>
          <p className="text-sm text-[var(--text-secondary)] mt-1">Pick a deployment mode for <span className="text-[var(--text-primary)] font-medium">{projectName}</span>. You can always switch later.</p>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <ModeCard
            selected={deployMode === 'ai'}
            onClick={() => setDeployMode('ai')}
            icon={<Bot className="h-5 w-5" />}
            title="AI Deployment"
            tagline="Recommended"
            description="Let our agents analyze your code and provision a cost-efficient AWS architecture for you."
            bullets={['Auto-detects framework & dependencies', 'Cost & security review built-in', 'Single-click deploy']}
          />
          <ModeCard
            selected={deployMode === 'manual'}
            onClick={() => setDeployMode('manual')}
            icon={<Wrench className="h-5 w-5" />}
            title="Manual Deployment"
            tagline="Full control"
            description="Configure region, resources, env vars and commands yourself. Best for advanced setups."
            bullets={['Choose CPU / memory / replicas', 'Custom build & start commands', 'Pick your AWS region']}
          />
        </div>
        {error && <div className="p-3 rounded-lg bg-[var(--status-error-bg)] border border-[var(--status-error)]/20"><p className="text-sm text-[var(--status-error)]">{error}</p></div>}
        <div className="flex items-center justify-between pt-2">
          <Button variant="ghost" onClick={() => setStep('details')}>Back</Button>
          <Button onClick={handleCreate} loading={isCreating} size="lg">
            {deployMode === 'ai' ? 'Continue with AI' : 'Continue Manually'}
            {!isCreating && <ArrowRight className="h-4 w-4" />}
          </Button>
        </div>
      </div>
    );
  }

  return <SourceStep selectedType={source.type} onSelectType={(t) => setSource({ type: t })} onGitHubImport={handleGitHubImport} onZipUpload={handleZipUpload} />;
}

function ModeCard({ selected, onClick, icon, title, tagline, description, bullets }: {
  selected: boolean; onClick: () => void; icon: React.ReactNode; title: string; tagline: string; description: string; bullets: string[];
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={'group text-left rounded-xl border p-5 transition-all ' + (
        selected
          ? 'border-[var(--accent-purple)] bg-[var(--accent-purple)]/5 shadow-[0_0_0_1px_var(--accent-purple)]'
          : 'border-[var(--border-default)] bg-[var(--background-secondary)] hover:border-[var(--border-hover)]'
      )}
    >
      <div className="flex items-start justify-between mb-3">
        <div className={'h-10 w-10 rounded-lg flex items-center justify-center ' + (
          selected ? 'bg-[var(--accent-purple)] text-white' : 'bg-[var(--background-tertiary)] text-[var(--text-secondary)] group-hover:text-[var(--text-primary)]'
        )}>
          {icon}
        </div>
        <span className={'text-[10px] uppercase tracking-wider font-semibold px-2 py-0.5 rounded-full ' + (
          selected ? 'bg-[var(--accent-purple)]/15 text-[var(--accent-purple)]' : 'bg-[var(--background-tertiary)] text-[var(--text-tertiary)]'
        )}>
          {tagline}
        </span>
      </div>
      <div className="text-base font-semibold text-[var(--text-primary)] mb-1">{title}</div>
      <p className="text-sm text-[var(--text-secondary)] mb-3">{description}</p>
      <ul className="space-y-1">
        {bullets.map((b, i) => (
          <li key={i} className="flex items-start gap-2 text-xs text-[var(--text-secondary)]">
            <Check className={'h-3.5 w-3.5 mt-0.5 flex-shrink-0 ' + (selected ? 'text-[var(--accent-purple)]' : 'text-[var(--text-tertiary)]')} />
            <span>{b}</span>
          </li>
        ))}
      </ul>
    </button>
  );
}


function SourceStep({ selectedType, onSelectType, onGitHubImport, onZipUpload }: { selectedType: SourceType; onSelectType: (t: SourceType) => void; onGitHubImport: (r: GitHubRepo) => void; onZipUpload: (f: File) => void }) {
  const [searchQuery, setSearchQuery] = React.useState('');
  const [isDragging, setIsDragging] = React.useState(false);
  const [repos, setRepos] = React.useState<GitHubRepo[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [githubConnected, setGithubConnected] = React.useState(false);
  const [githubUsername, setGithubUsername] = React.useState<string | null>(null);
  const [tokenNeedsRefresh, setTokenNeedsRefresh] = React.useState(false);
  const fileInputRef = React.useRef<HTMLInputElement>(null);
  
  // Fetch GitHub repositories on mount
  React.useEffect(() => {
    async function fetchRepos() {
      setLoading(true);
      try {
        const [statusResult, reposResult] = await Promise.all([
          getGitHubIntegrationStatus(),
          getGitHubRepositories()
        ]);
        
        setGithubConnected(statusResult.connected);
        setGithubUsername(statusResult.username || null);
        setRepos(reposResult.repositories);
        setTokenNeedsRefresh(!!reposResult.tokenNeedsRefresh);
      } catch (error) {
        console.error('Failed to fetch GitHub data:', error);
      } finally {
        setLoading(false);
      }
    }
    
    if (selectedType === 'github') {
      fetchRepos();
    }
  }, [selectedType]);
  
  const filteredRepos = React.useMemo(() => {
    if (!searchQuery) return repos;
    const q = searchQuery.toLowerCase();
    return repos.filter(r => r.name.toLowerCase().includes(q) || r.description?.toLowerCase().includes(q));
  }, [searchQuery, repos]);

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div className="flex gap-2 p-1 bg-[var(--background-secondary)] rounded-lg border border-[var(--border-default)]">
        <button type="button" onClick={() => onSelectType('github')} className={`flex-1 flex items-center justify-center gap-2 px-4 py-2.5 rounded-md text-sm font-medium transition-all ${selectedType === 'github' ? 'bg-[var(--background-primary)] text-[var(--text-primary)] shadow-sm' : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'}`}>
          <Github className="h-4 w-4" />Import from GitHub
        </button>
        <button type="button" onClick={() => onSelectType('zip')} className={`flex-1 flex items-center justify-center gap-2 px-4 py-2.5 rounded-md text-sm font-medium transition-all ${selectedType === 'zip' ? 'bg-[var(--background-primary)] text-[var(--text-primary)] shadow-sm' : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'}`}>
          <FileArchive className="h-4 w-4" />Upload ZIP
        </button>
      </div>
      {selectedType === 'github' && (
        <div className="space-y-4">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[var(--text-tertiary)]" />
            <Input placeholder="Search repositories..." value={searchQuery} onChange={(e) => setSearchQuery(e.target.value)} className="pl-10" />
          </div>
          
          {!githubConnected ? (
            <Card padding="md">
              <div className="flex flex-col items-center gap-4 py-8">
                <AlertCircle className="h-12 w-12 text-[var(--status-warning)]" />
                <div className="text-center">
                  <p className="text-sm font-medium text-[var(--text-primary)] mb-1">GitHub Not Connected</p>
                  <p className="text-xs text-[var(--text-tertiary)] mb-4">Connect your GitHub account to import repositories</p>
                  <Button onClick={() => window.location.href = '/settings/integrations'}>
                    Connect GitHub
                  </Button>
                </div>
              </div>
            </Card>
          ) : (
            <>
              <div className="flex items-center gap-3 px-4 py-3 bg-[var(--background-secondary)] rounded-lg border border-[var(--border-default)]">
                <div className="w-8 h-8 rounded-full bg-[var(--background-tertiary)] flex items-center justify-center"><Github className="h-4 w-4 text-[var(--text-secondary)]" /></div>
                <div className="flex-1"><p className="text-sm font-medium text-[var(--text-primary)]">{githubUsername}</p><p className="text-xs text-[var(--text-tertiary)]">Connected via GitHub</p></div>
                <span className="flex items-center gap-1 px-2 py-1 rounded-full bg-[var(--status-success)]/10 text-xs text-[var(--status-success)]"><Check className="h-3 w-3" />Connected</span>
              </div>
              
              {tokenNeedsRefresh && (
                <div className="flex items-center gap-3 px-4 py-3 bg-[var(--status-warning)]/10 rounded-lg border border-[var(--status-warning)]/20">
                  <RefreshCw className="h-4 w-4 text-[var(--status-warning)] flex-shrink-0" />
                  <div className="flex-1">
                    <p className="text-sm font-medium text-[var(--status-warning)]">GitHub token expired</p>
                    <p className="text-xs text-[var(--text-tertiary)] mt-0.5">Only public repositories are shown. Reconnect to see private repos.</p>
                  </div>
                  <Button size="sm" variant="secondary" onClick={() => window.location.href = '/settings/integrations'}>
                    Reconnect
                  </Button>
                </div>
              )}
              
              {loading ? (
                <Card padding="md">
                  <div className="flex flex-col items-center gap-4 py-8">
                    <Loader2 className="h-8 w-8 animate-spin text-[var(--text-secondary)]" />
                    <p className="text-sm text-[var(--text-tertiary)]">Loading repositories...</p>
                  </div>
                </Card>
              ) : (
                <Card padding="none" className="divide-y divide-[var(--border-default)] max-h-[400px] overflow-auto">
                  {filteredRepos.length === 0 ? (
                    <div className="p-8 text-center">
                      <p className="text-sm text-[var(--text-tertiary)]">
                        {repos.length === 0 ? 'No repositories found in your GitHub account' : 'No repositories match your search'}
                      </p>
                    </div>
                  ) : (
                    filteredRepos.map((repo) => (
                      <div key={repo.id} className="flex items-center gap-4 px-4 py-3 hover:bg-[var(--background-hover)] transition-colors">
                        <div className="w-10 h-10 rounded-lg bg-[var(--background-tertiary)] flex items-center justify-center flex-shrink-0"><Github className="h-5 w-5 text-[var(--text-secondary)]" /></div>
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-2"><span className="text-sm font-medium text-[var(--text-primary)] truncate">{repo.name}</span>{repo.isPrivate ? <Lock className="h-3 w-3 text-[var(--text-tertiary)]" /> : <Globe className="h-3 w-3 text-[var(--text-tertiary)]" />}</div>
                          {repo.description && <p className="text-xs text-[var(--text-tertiary)] truncate mt-0.5">{repo.description}</p>}
                          <div className="flex items-center gap-3 mt-1 text-xs text-[var(--text-tertiary)]">{!repo.isPrivate && <><span className="flex items-center gap-1"><Star className="h-3 w-3" />{repo.stars}</span><span className="flex items-center gap-1"><GitFork className="h-3 w-3" />{repo.forks}</span></>}<span>Updated {getRelativeTime(repo.updatedAt)}</span></div>
                        </div>
                        <Button size="sm" onClick={() => onGitHubImport(repo)}>Import</Button>
                      </div>
                    ))
                  )}
                </Card>
              )}
            </>
          )}
        </div>
      )}
      {selectedType === 'zip' && (
        <Card padding="none">
          <div className={`flex flex-col items-center justify-center p-12 rounded-lg border-2 border-dashed transition-colors cursor-pointer ${isDragging ? 'border-[var(--accent-blue)] bg-[var(--accent-blue)]/5' : 'border-[var(--border-default)] hover:border-[var(--border-hover)]'}`}
            onDragOver={(e) => { e.preventDefault(); setIsDragging(true); }} onDragLeave={() => setIsDragging(false)}
            onDrop={(e) => { e.preventDefault(); setIsDragging(false); const f = e.dataTransfer.files[0]; if (f?.name.endsWith('.zip')) onZipUpload(f); }}
            onClick={() => fileInputRef.current?.click()}>
            <input ref={fileInputRef} type="file" accept=".zip" onChange={(e) => { const f = e.target.files?.[0]; if (f) onZipUpload(f); }} className="hidden" />
            <Upload className="h-10 w-10 text-[var(--text-tertiary)] mb-4" /><p className="text-sm text-[var(--text-primary)] mb-1">Drag and drop your ZIP file here</p><p className="text-xs text-[var(--text-tertiary)]">or click to browse</p>
          </div>
        </Card>
      )}
    </div>
  );
}

NewApplicationFlow.displayName = 'NewApplicationFlow';
