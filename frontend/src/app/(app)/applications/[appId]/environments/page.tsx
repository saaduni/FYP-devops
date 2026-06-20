'use client';

import { use, useState, useEffect } from 'react';

interface Environment {
  name: string;
  status: string;
  deployment_type: string;
  architecture: any;
  resources: any;
}

export default function EnvironmentsPage({ params }: { params: Promise<{ appId: string }> }) {
  const { appId } = use(params);
  const [environments, setEnvironments] = useState<Environment[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchEnvironments();
  }, [appId]);

  const fetchEnvironments = async () => {
    try {
      const response = await fetch(`/api/applications/${appId}/environments`, {
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('token')}`,
        },
      });

      if (!response.ok) {
        throw new Error('Failed to fetch environments');
      }

      const data = await response.json();
      setEnvironments(data.environments || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load environments');
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center p-8">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600"></div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-8">
        <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg p-4">
          <p className="text-sm text-red-800 dark:text-red-200">{error}</p>
        </div>
      </div>
    );
  }

  return (
    <div className="container mx-auto px-4 py-8 space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-gray-900 dark:text-white">
          Deployment Environments
        </h2>
        <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
          View your application's deployment architecture and resources
        </p>
      </div>

      {environments.length === 0 ? (
        <div className="bg-white dark:bg-gray-800 rounded-lg shadow p-12 text-center">
          <p className="text-gray-500 dark:text-gray-400">
            No environments found. Deploy your application first.
          </p>
        </div>
      ) : (
        environments.map((env) => (
          <div key={env.name} className="bg-white dark:bg-gray-800 rounded-lg shadow overflow-hidden">
            <div className="px-6 py-4 border-b border-gray-200 dark:border-gray-700 flex items-center justify-between">
              <div>
                <h3 className="text-lg font-semibold text-gray-900 dark:text-white capitalize">
                  {env.name}
                </h3>
                <p className="text-sm text-gray-500 dark:text-gray-400">
                  {env.deployment_type}
                </p>
              </div>
              <span className={`px-3 py-1 rounded-full text-sm font-medium ${
                env.status === 'active' 
                  ? 'bg-green-100 text-green-800 dark:bg-green-900/20 dark:text-green-400'
                  : 'bg-gray-100 text-gray-800 dark:bg-gray-700 dark:text-gray-300'
              }`}>
                {env.status}
              </span>
            </div>

            <div className="p-6">
              <h4 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-4">
                Architecture
              </h4>

              {/* ECS Architecture */}
              {env.deployment_type === 'ecs_app' && env.architecture.compute && (
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                  <div className="border border-gray-200 dark:border-gray-700 rounded-lg p-4">
                    <h5 className="text-sm font-medium text-gray-900 dark:text-white mb-2">
                      Compute
                    </h5>
                    <dl className="space-y-1 text-sm">
                      <div>
                        <dt className="text-gray-500 dark:text-gray-400">Type</dt>
                        <dd className="text-gray-900 dark:text-white font-mono text-xs">
                          {env.architecture.compute.type}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-gray-500 dark:text-gray-400">Cluster</dt>
                        <dd className="text-gray-900 dark:text-white font-mono text-xs break-all">
                          {env.architecture.compute.cluster}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-gray-500 dark:text-gray-400">Service</dt>
                        <dd className="text-gray-900 dark:text-white font-mono text-xs break-all">
                          {env.architecture.compute.service}
                        </dd>
                      </div>
                    </dl>
                  </div>

                  <div className="border border-gray-200 dark:border-gray-700 rounded-lg p-4">
                    <h5 className="text-sm font-medium text-gray-900 dark:text-white mb-2">
                      Load Balancer
                    </h5>
                    <dl className="space-y-1 text-sm">
                      <div>
                        <dt className="text-gray-500 dark:text-gray-400">URL</dt>
                        <dd className="text-blue-600 dark:text-blue-400 font-mono text-xs break-all">
                          <a href={env.architecture.networking.url} target="_blank" rel="noopener noreferrer" className="hover:underline">
                            {env.architecture.networking.url}
                          </a>
                        </dd>
                      </div>
                    </dl>
                  </div>

                  <div className="border border-gray-200 dark:border-gray-700 rounded-lg p-4">
                    <h5 className="text-sm font-medium text-gray-900 dark:text-white mb-2">
                      Container
                    </h5>
                    <dl className="space-y-1 text-sm">
                      <div>
                        <dt className="text-gray-500 dark:text-gray-400">Image</dt>
                        <dd className="text-gray-900 dark:text-white font-mono text-xs break-all">
                          {env.architecture.container.image}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-gray-500 dark:text-gray-400">CPU</dt>
                        <dd className="text-gray-900 dark:text-white">{env.architecture.container.cpu}</dd>
                      </div>
                      <div>
                        <dt className="text-gray-500 dark:text-gray-400">Memory</dt>
                        <dd className="text-gray-900 dark:text-white">{env.architecture.container.memory} MB</dd>
                      </div>
                    </dl>
                  </div>
                </div>
              )}

              {/* Static Site Architecture */}
              {env.deployment_type === 'static_site' && env.architecture.storage && (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div className="border border-gray-200 dark:border-gray-700 rounded-lg p-4">
                    <h5 className="text-sm font-medium text-gray-900 dark:text-white mb-2">
                      Storage
                    </h5>
                    <dl className="space-y-1 text-sm">
                      <div>
                        <dt className="text-gray-500 dark:text-gray-400">Type</dt>
                        <dd className="text-gray-900 dark:text-white">{env.architecture.storage.type}</dd>
                      </div>
                      <div>
                        <dt className="text-gray-500 dark:text-gray-400">Bucket</dt>
                        <dd className="text-gray-900 dark:text-white font-mono text-xs break-all">
                          {env.architecture.storage.bucket}
                        </dd>
                      </div>
                    </dl>
                  </div>

                  <div className="border border-gray-200 dark:border-gray-700 rounded-lg p-4">
                    <h5 className="text-sm font-medium text-gray-900 dark:text-white mb-2">
                      CDN
                    </h5>
                    <dl className="space-y-1 text-sm">
                      <div>
                        <dt className="text-gray-500 dark:text-gray-400">Type</dt>
                        <dd className="text-gray-900 dark:text-white">{env.architecture.cdn.type}</dd>
                      </div>
                      <div>
                        <dt className="text-gray-500 dark:text-gray-400">Distribution</dt>
                        <dd className="text-gray-900 dark:text-white font-mono text-xs break-all">
                          {env.architecture.cdn.distribution_id}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-gray-500 dark:text-gray-400">URL</dt>
                        <dd className="text-blue-600 dark:text-blue-400 font-mono text-xs break-all">
                          <a href={env.architecture.cdn.url} target="_blank" rel="noopener noreferrer" className="hover:underline">
                            {env.architecture.cdn.url}
                          </a>
                        </dd>
                      </div>
                    </dl>
                  </div>
                </div>
              )}

              {/* Lambda Architecture */}
              {env.deployment_type === 'lambda' && env.architecture.compute && (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div className="border border-gray-200 dark:border-gray-700 rounded-lg p-4">
                    <h5 className="text-sm font-medium text-gray-900 dark:text-white mb-2">
                      Compute
                    </h5>
                    <dl className="space-y-1 text-sm">
                      <div>
                        <dt className="text-gray-500 dark:text-gray-400">Type</dt>
                        <dd className="text-gray-900 dark:text-white">{env.architecture.compute.type}</dd>
                      </div>
                      <div>
                        <dt className="text-gray-500 dark:text-gray-400">Function</dt>
                        <dd className="text-gray-900 dark:text-white font-mono text-xs break-all">
                          {env.architecture.compute.function_name}
                        </dd>
                      </div>
                    </dl>
                  </div>

                  <div className="border border-gray-200 dark:border-gray-700 rounded-lg p-4">
                    <h5 className="text-sm font-medium text-gray-900 dark:text-white mb-2">
                      API Gateway
                    </h5>
                    <dl className="space-y-1 text-sm">
                      <div>
                        <dt className="text-gray-500 dark:text-gray-400">Type</dt>
                        <dd className="text-gray-900 dark:text-white">{env.architecture.api.type}</dd>
                      </div>
                      <div>
                        <dt className="text-gray-500 dark:text-gray-400">URL</dt>
                        <dd className="text-blue-600 dark:text-blue-400 font-mono text-xs break-all">
                          <a href={env.architecture.api.url} target="_blank" rel="noopener noreferrer" className="hover:underline">
                            {env.architecture.api.url}
                          </a>
                        </dd>
                      </div>
                    </dl>
                  </div>
                </div>
              )}
            </div>
          </div>
        ))
      )}
    </div>
  );
}
