'use client';

import React, { useState, useMemo } from 'react';
import { useRouter } from 'next/navigation';
import { 
  Building2, 
  Plus, 
  MoreHorizontal, 
  Search,
  Users,
  Layers,
  AlertCircle,
  CheckCircle,
  XCircle,
  Edit,
  Pause,
  Play,
  RefreshCw,
} from 'lucide-react';
import { PageContainer } from '@/components/layout';
import { Card, Button, Input, Badge } from '@/components/ui';
import type { Tenant, SubscriptionTier } from '@/types';
import { 
  useTenants, 
  useSubscriptionTiers,
  useSuspendTenant,
  useActivateTenant,
  useCreateTenant,
  useUpdateTenant,
} from '@/hooks/useAdminData';

/**
 * Extended tenant type with additional details
 */
interface TenantWithDetails extends Tenant {
  primaryUser?: {
    uid: string;
    username: string;
    email: string;
  };
  subscriptionTier?: SubscriptionTier;
  usersCount?: number;
  applicationsCount?: number;
}

/**
 * Tenants Management Page
 * Admin-only page for managing tenants
 * Requirements: 12.1, 12.2
 * 
 * Performance optimizations:
 * - React Query for caching (30s stale time)
 * - Optimistic updates for instant UI feedback
 * - Background refetching on window focus
 * - No full page reloads needed
 */
export default function TenantsPage() {
  const router = useRouter();
  const [searchQuery, setSearchQuery] = useState('');
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [showEditModal, setShowEditModal] = useState(false);
  const [selectedTenant, setSelectedTenant] = useState<TenantWithDetails | null>(null);

  // React Query hooks - cached data, no manual fetching needed
  const { data: tenants = [], isLoading, error, refetch, isFetching } = useTenants();
  const { data: subscriptionTiers = [] } = useSubscriptionTiers();
  
  // Mutations with optimistic updates
  const suspendMutation = useSuspendTenant();
  const activateMutation = useActivateTenant();

  // Memoized filtered tenants - only recalculates when tenants or search changes
  const filteredTenants = useMemo(() => 
    (tenants as TenantWithDetails[]).filter(tenant =>
      tenant.name?.toLowerCase().includes(searchQuery.toLowerCase()) ||
      tenant.primaryUser?.email?.toLowerCase().includes(searchQuery.toLowerCase()) ||
      tenant.tenantId?.toLowerCase().includes(searchQuery.toLowerCase())
    ),
    [tenants, searchQuery]
  );

  // Handle tenant actions - now with optimistic updates (instant UI feedback)
  const handleSuspend = (tenantId: string) => {
    suspendMutation.mutate(tenantId);
  };

  const handleReactivate = (tenantId: string) => {
    activateMutation.mutate(tenantId);
  };

  const handleEdit = (tenant: TenantWithDetails) => {
    setSelectedTenant(tenant);
    setShowEditModal(true);
  };
  
  // Check if any action is in progress for a specific tenant
  const isActionLoading = (tenantId: string) => 
    (suspendMutation.isPending && suspendMutation.variables === tenantId) ||
    (activateMutation.isPending && activateMutation.variables === tenantId);

  const getStatusBadge = (status: Tenant['status']) => {
    switch (status) {
      case 'active':
        return <Badge variant="success"><CheckCircle className="h-3 w-3 mr-1" />Active</Badge>;
      case 'suspended':
        return <Badge variant="warning"><Pause className="h-3 w-3 mr-1" />Suspended</Badge>;
      case 'cancelled':
        return <Badge variant="error"><XCircle className="h-3 w-3 mr-1" />Cancelled</Badge>;
      default:
        return <Badge variant="neutral">{status}</Badge>;
    }
  };

  return (
    <PageContainer>
      <div className="space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div>
              <h1 className="text-2xl font-semibold text-foreground">Tenants</h1>
              <p className="text-sm text-foreground-secondary mt-1">
                Manage organization tenants and subscriptions
              </p>
            </div>
            {isFetching && !isLoading && (
              <RefreshCw className="h-4 w-4 animate-spin text-foreground-tertiary" />
            )}
          </div>
          <div className="flex items-center gap-2">
            <Button 
              variant="secondary" 
              onClick={() => refetch()}
              disabled={isFetching}
            >
              <RefreshCw className={`h-4 w-4 mr-2 ${isFetching ? 'animate-spin' : ''}`} />
              Refresh
            </Button>
            <Button onClick={() => setShowCreateModal(true)}>
              <Plus className="h-4 w-4 mr-2" />
              Create Tenant
            </Button>
          </div>
        </div>

        {/* Search and filters */}
        <div className="flex items-center gap-4">
          <div className="relative flex-1 max-w-md">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-foreground-tertiary" />
            <Input
              placeholder="Search tenants..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="pl-10"
            />
          </div>
        </div>

        {/* Error state */}
        {error && (
          <div className="flex items-center gap-2 p-4 bg-status-error/10 border border-status-error/20 rounded-lg">
            <AlertCircle className="h-5 w-5 text-status-error" />
            <span className="text-sm text-status-error">{error instanceof Error ? error.message : 'An error occurred'}</span>
          </div>
        )}


        {/* Loading state */}
        {isLoading ? (
          <Card padding="lg">
            <div className="flex items-center justify-center py-12">
              <div className="h-8 w-8 animate-spin rounded-full border-2 border-foreground-tertiary border-t-accent-blue" />
            </div>
          </Card>
        ) : filteredTenants.length === 0 ? (
          /* Empty state */
          <Card padding="lg">
            <div className="flex flex-col items-center justify-center py-12 text-center">
              <div className="flex h-12 w-12 items-center justify-center rounded-full bg-background-tertiary mb-4">
                <Building2 className="h-6 w-6 text-foreground-secondary" />
              </div>
              <h3 className="text-lg font-medium text-foreground mb-2">
                {searchQuery ? 'No tenants found' : 'No tenants yet'}
              </h3>
              <p className="text-sm text-foreground-secondary max-w-md mb-4">
                {searchQuery 
                  ? 'Try adjusting your search query.'
                  : 'Create your first tenant to get started.'}
              </p>
              {!searchQuery && (
                <Button onClick={() => setShowCreateModal(true)}>
                  <Plus className="h-4 w-4 mr-2" />
                  Create Tenant
                </Button>
              )}
            </div>
          </Card>
        ) : (
          /* Tenants table */
          <Card padding="none">
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr className="border-b border-border-default">
                    <th className="text-left text-xs font-medium text-foreground-secondary uppercase tracking-wider px-6 py-3">
                      Tenant
                    </th>
                    <th className="text-left text-xs font-medium text-foreground-secondary uppercase tracking-wider px-6 py-3">
                      Primary User
                    </th>
                    <th className="text-left text-xs font-medium text-foreground-secondary uppercase tracking-wider px-6 py-3">
                      Subscription
                    </th>
                    <th className="text-left text-xs font-medium text-foreground-secondary uppercase tracking-wider px-6 py-3">
                      Status
                    </th>
                    <th className="text-left text-xs font-medium text-foreground-secondary uppercase tracking-wider px-6 py-3">
                      Usage
                    </th>
                    <th className="text-right text-xs font-medium text-foreground-secondary uppercase tracking-wider px-6 py-3">
                      Actions
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-default">
                  {filteredTenants.map((tenant) => (
                    <tr 
                      key={tenant.tenantId}
                      onClick={() => router.push(`/admin/tenants/${tenant.tenantId}`)}
                      className="hover:bg-background-hover transition-colors cursor-pointer"
                    >
                      <td className="px-6 py-4">
                        <div className="flex items-center gap-3">
                          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-background-tertiary">
                            <Building2 className="h-5 w-5 text-foreground-secondary" />
                          </div>
                          <div>
                            <div className="font-medium text-foreground">{tenant.name}</div>
                            <div className="text-xs text-foreground-tertiary">
                              ID: {tenant.tenantId?.slice(0, 8) || 'N/A'}...
                            </div>
                          </div>
                        </div>
                      </td>
                      <td className="px-6 py-4">
                        <div className="text-sm text-foreground">
                          {tenant.primaryUser?.username || 'N/A'}
                        </div>
                        <div className="text-xs text-foreground-tertiary">
                          {tenant.primaryUser?.email || '-'}
                        </div>
                      </td>
                      <td className="px-6 py-4">
                        <Badge variant="info">
                          {tenant.subscriptionTier?.name || tenant.subscriptionTierId}
                        </Badge>
                      </td>
                      <td className="px-6 py-4">
                        {getStatusBadge(tenant.status)}
                      </td>
                      <td className="px-6 py-4">
                        <div className="flex items-center gap-4 text-sm text-foreground-secondary">
                          <span className="flex items-center gap-1">
                            <Users className="h-4 w-4" />
                            {tenant.usersCount ?? 0}
                          </span>
                          <span className="flex items-center gap-1">
                            <Layers className="h-4 w-4" />
                            {tenant.applicationsCount ?? 0}
                          </span>
                        </div>
                      </td>
                      <td className="px-6 py-4">
                        <div className="flex items-center justify-end gap-2">
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={(e) => { e.stopPropagation(); handleEdit(tenant); }}
                          >
                            <Edit className="h-4 w-4" />
                          </Button>
                          {tenant.status === 'active' ? (
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={(e) => { e.stopPropagation(); handleSuspend(tenant.tenantId); }}
                              disabled={isActionLoading(tenant.tenantId)}
                            >
                              <Pause className="h-4 w-4" />
                            </Button>
                          ) : tenant.status === 'suspended' ? (
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={(e) => { e.stopPropagation(); handleReactivate(tenant.tenantId); }}
                              disabled={isActionLoading(tenant.tenantId)}
                            >
                              <Play className="h-4 w-4" />
                            </Button>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        )}


        {/* Create Tenant Modal */}
        {showCreateModal && (
          <CreateTenantModal
            subscriptionTiers={subscriptionTiers}
            onClose={() => setShowCreateModal(false)}
            onSuccess={() => setShowCreateModal(false)}
          />
        )}

        {/* Edit Tenant Modal */}
        {showEditModal && selectedTenant && (
          <EditTenantModal
            tenant={selectedTenant}
            subscriptionTiers={subscriptionTiers}
            onClose={() => {
              setShowEditModal(false);
              setSelectedTenant(null);
            }}
            onSuccess={() => {
              setShowEditModal(false);
              setSelectedTenant(null);
            }}
          />
        )}
      </div>
    </PageContainer>
  );
}

// ============================================
// Create Tenant Modal Component
// ============================================

interface CreateTenantModalProps {
  subscriptionTiers: SubscriptionTier[];
  onClose: () => void;
  onSuccess: () => void;
}

function CreateTenantModal({ subscriptionTiers, onClose, onSuccess }: CreateTenantModalProps) {
  const createMutation = useCreateTenant();

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const formData = new FormData(e.currentTarget);
    
    createMutation.mutate({
      name: formData.get('name') as string,
      primaryUserEmail: formData.get('primaryUserEmail') as string,
      subscriptionTierId: formData.get('subscriptionTierId') as string,
    }, {
      onSuccess: () => onSuccess(),
    });
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      <div className="absolute inset-0 bg-black/50" onClick={onClose} />
      <div className="relative bg-background-secondary border border-border-default rounded-lg shadow-xl w-full max-w-md mx-4">
        <div className="p-6">
          <h2 className="text-lg font-semibold text-foreground mb-4">Create Tenant</h2>
          
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-foreground-secondary mb-1">
                Tenant Name
              </label>
              <Input
                name="name"
                placeholder="Acme Corporation"
                required
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-foreground-secondary mb-1">
                Primary User Email
              </label>
              <Input
                name="primaryUserEmail"
                type="email"
                placeholder="admin@acme.com"
                required
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-foreground-secondary mb-1">
                Subscription Tier
              </label>
              <select
                name="subscriptionTierId"
                className="w-full px-3 py-2 bg-background-primary border border-border-default rounded-md text-foreground focus:outline-none focus:ring-2 focus:ring-accent-blue"
                required
              >
                {subscriptionTiers.map((tier) => (
                  <option key={tier.tierId} value={tier.tierId}>
                    {tier.name}
                  </option>
                ))}
              </select>
            </div>

            {createMutation.error && (
              <div className="text-sm text-status-error">
                {createMutation.error instanceof Error ? createMutation.error.message : 'Failed to create tenant'}
              </div>
            )}

            <div className="flex justify-end gap-3 pt-4">
              <Button type="button" variant="secondary" onClick={onClose}>
                Cancel
              </Button>
              <Button type="submit" loading={createMutation.isPending}>
                Create Tenant
              </Button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}


// ============================================
// Edit Tenant Modal Component
// ============================================

interface EditTenantModalProps {
  tenant: TenantWithDetails;
  subscriptionTiers: SubscriptionTier[];
  onClose: () => void;
  onSuccess: () => void;
}

function EditTenantModal({ tenant, subscriptionTiers, onClose, onSuccess }: EditTenantModalProps) {
  const updateMutation = useUpdateTenant();

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const formData = new FormData(e.currentTarget);
    
    updateMutation.mutate({
      tenantId: tenant.tenantId,
      data: {
        name: formData.get('name') as string,
        subscriptionTierId: formData.get('subscriptionTierId') as string,
      },
    }, {
      onSuccess: () => onSuccess(),
    });
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      <div className="absolute inset-0 bg-black/50" onClick={onClose} />
      <div className="relative bg-background-secondary border border-border-default rounded-lg shadow-xl w-full max-w-md mx-4">
        <div className="p-6">
          <h2 className="text-lg font-semibold text-foreground mb-4">Edit Tenant</h2>
          
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-foreground-secondary mb-1">
                Tenant Name
              </label>
              <Input
                name="name"
                defaultValue={tenant.name}
                placeholder="Acme Corporation"
                required
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-foreground-secondary mb-1">
                Subscription Tier
              </label>
              <select
                name="subscriptionTierId"
                defaultValue={tenant.subscriptionTierId}
                className="w-full px-3 py-2 bg-background-primary border border-border-default rounded-md text-foreground focus:outline-none focus:ring-2 focus:ring-accent-blue"
                required
              >
                {subscriptionTiers.map((tier) => (
                  <option key={tier.tierId} value={tier.tierId}>
                    {tier.name}
                  </option>
                ))}
              </select>
            </div>

            {updateMutation.error && (
              <div className="text-sm text-status-error">
                {updateMutation.error instanceof Error ? updateMutation.error.message : 'Failed to update tenant'}
              </div>
            )}

            <div className="flex justify-end gap-3 pt-4">
              <Button type="button" variant="secondary" onClick={onClose}>
                Cancel
              </Button>
              <Button type="submit" loading={updateMutation.isPending}>
                Save Changes
              </Button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}

// ============================================
// Mock Data for Development (kept for fallback)
// ============================================

function getMockTenants(): TenantWithDetails[] {
  return [
    {
      tenantId: 'tenant-001',
      name: 'Acme Corporation',
      primaryUserId: 'user-001',
      subscriptionTierId: 'tier-pro',
      status: 'active',
      createdAt: '2024-01-15T10:00:00Z',
      updatedAt: '2024-06-01T14:30:00Z',
      primaryUser: {
        uid: 'user-001',
        username: 'john.doe',
        email: 'john@acme.com',
      },
      subscriptionTier: {
        tierId: 'tier-pro',
        name: 'Professional',
        maxApplications: 10,
        maxEnvironments: 30,
        maxDeploymentsPerMonth: 100,
        maxCostPerMonth: 5000,
        features: ['Priority Support', 'Advanced Analytics'],
      },
      usersCount: 12,
      applicationsCount: 5,
    },
    {
      tenantId: 'tenant-002',
      name: 'TechStart Inc',
      primaryUserId: 'user-002',
      subscriptionTierId: 'tier-starter',
      status: 'active',
      createdAt: '2024-03-20T08:00:00Z',
      updatedAt: '2024-05-15T11:00:00Z',
      primaryUser: {
        uid: 'user-002',
        username: 'jane.smith',
        email: 'jane@techstart.io',
      },
      subscriptionTier: {
        tierId: 'tier-starter',
        name: 'Starter',
        maxApplications: 3,
        maxEnvironments: 9,
        maxDeploymentsPerMonth: 30,
        maxCostPerMonth: 500,
        features: ['Basic Support'],
      },
      usersCount: 3,
      applicationsCount: 2,
    },
    {
      tenantId: 'tenant-003',
      name: 'Enterprise Solutions',
      primaryUserId: 'user-003',
      subscriptionTierId: 'tier-enterprise',
      status: 'suspended',
      createdAt: '2023-11-01T09:00:00Z',
      updatedAt: '2024-04-01T16:00:00Z',
      primaryUser: {
        uid: 'user-003',
        username: 'admin',
        email: 'admin@enterprise.com',
      },
      subscriptionTier: {
        tierId: 'tier-enterprise',
        name: 'Enterprise',
        maxApplications: 50,
        maxEnvironments: 150,
        maxDeploymentsPerMonth: 500,
        maxCostPerMonth: 25000,
        features: ['24/7 Support', 'Custom Integrations', 'SLA'],
      },
      usersCount: 45,
      applicationsCount: 18,
    },
  ];
}

function getMockTiers(): SubscriptionTier[] {
  return [
    {
      tierId: 'tier-starter',
      name: 'Starter',
      maxApplications: 3,
      maxEnvironments: 9,
      maxDeploymentsPerMonth: 30,
      maxCostPerMonth: 500,
      features: ['Basic Support'],
    },
    {
      tierId: 'tier-pro',
      name: 'Professional',
      maxApplications: 10,
      maxEnvironments: 30,
      maxDeploymentsPerMonth: 100,
      maxCostPerMonth: 5000,
      features: ['Priority Support', 'Advanced Analytics'],
    },
    {
      tierId: 'tier-enterprise',
      name: 'Enterprise',
      maxApplications: 50,
      maxEnvironments: 150,
      maxDeploymentsPerMonth: 500,
      maxCostPerMonth: 25000,
      features: ['24/7 Support', 'Custom Integrations', 'SLA'],
    },
  ];
}
