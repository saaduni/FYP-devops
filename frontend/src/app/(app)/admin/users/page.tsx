'use client';

import React, { useState, useMemo } from 'react';
import { 
  Users, 
  Plus, 
  Search,
  AlertCircle,
  CheckCircle,
  XCircle,
  Clock,
  Edit,
  Pause,
  Play,
  Trash2,
  Mail,
  Shield,
  ShieldCheck,
  ShieldAlert,
  Eye,
  RefreshCw,
} from 'lucide-react';
import { PageContainer } from '@/components/layout';
import { Card, Button, Input, Badge } from '@/components/ui';
import type { User, UserRole, UserStatus, Tenant } from '@/types';
import {
  useUsers,
  useTenants,
  useSuspendUser,
  useReactivateUser,
  useDeleteUser,
  useInviteUser,
  useUpdateUserRole,
} from '@/hooks/useAdminData';

/**
 * Extended user type with additional details
 */
interface UserWithDetails extends User {
  tenantName?: string;
}

/**
 * Users Management Page
 * Admin-only page for managing users
 * Requirements: 12.3, 12.4
 * 
 * Performance optimizations:
 * - React Query for caching (30s stale time)
 * - Optimistic updates for instant UI feedback
 * - Background refetching on window focus
 * - No full page reloads needed
 */
export default function UsersPage() {
  const [searchQuery, setSearchQuery] = useState('');
  const [roleFilter, setRoleFilter] = useState<UserRole | 'all'>('all');
  const [statusFilter, setStatusFilter] = useState<UserStatus | 'all'>('all');
  const [showInviteModal, setShowInviteModal] = useState(false);
  const [showEditRoleModal, setShowEditRoleModal] = useState(false);
  const [selectedUser, setSelectedUser] = useState<UserWithDetails | null>(null);

  // React Query hooks - cached data, no manual fetching needed
  const { data: users = [], isLoading, error, refetch, isFetching } = useUsers();
  const { data: tenants = [] } = useTenants();
  
  // Mutations with optimistic updates
  const suspendMutation = useSuspendUser();
  const reactivateMutation = useReactivateUser();
  const deleteMutation = useDeleteUser();

  // Memoized filtered users - only recalculates when dependencies change
  const filteredUsers = useMemo(() => {
    return (users as UserWithDetails[]).filter(user => {
      const matchesSearch = 
        user.username.toLowerCase().includes(searchQuery.toLowerCase()) ||
        user.email.toLowerCase().includes(searchQuery.toLowerCase()) ||
        (user.fullName?.toLowerCase().includes(searchQuery.toLowerCase()) ?? false);
      
      const matchesRole = roleFilter === 'all' || user.role === roleFilter;
      const matchesStatus = statusFilter === 'all' || user.status === statusFilter;
      
      return matchesSearch && matchesRole && matchesStatus;
    });
  }, [users, searchQuery, roleFilter, statusFilter]);

  // Handle user actions - now with optimistic updates (instant UI feedback)
  const handleSuspend = (userId: string) => {
    suspendMutation.mutate(userId);
  };

  const handleReactivate = (userId: string) => {
    reactivateMutation.mutate(userId);
  };

  const handleDelete = (userId: string) => {
    if (!confirm('Are you sure you want to delete this user? This action cannot be undone.')) {
      return;
    }
    deleteMutation.mutate(userId);
  };

  const handleEditRole = (user: UserWithDetails) => {
    setSelectedUser(user);
    setShowEditRoleModal(true);
  };
  
  // Check if any action is in progress for a specific user
  const isActionLoading = (userId: string) => 
    (suspendMutation.isPending && suspendMutation.variables === userId) ||
    (reactivateMutation.isPending && reactivateMutation.variables === userId) ||
    (deleteMutation.isPending && deleteMutation.variables === userId);

  const getRoleBadge = (role: UserRole) => {
    switch (role) {
      case 'admin':
        return <Badge variant="error"><ShieldAlert className="h-3 w-3 mr-1" />Admin</Badge>;
      case 'devops_engineer':
        return <Badge variant="info"><ShieldCheck className="h-3 w-3 mr-1" />DevOps</Badge>;
      case 'developer':
        return <Badge variant="success"><Shield className="h-3 w-3 mr-1" />Developer</Badge>;
      case 'viewer':
        return <Badge variant="neutral"><Eye className="h-3 w-3 mr-1" />Viewer</Badge>;
      default:
        return <Badge variant="neutral">{role}</Badge>;
    }
  };

  const getStatusBadge = (status: UserStatus) => {
    switch (status) {
      case 'active':
        return <Badge variant="success"><CheckCircle className="h-3 w-3 mr-1" />Active</Badge>;
      case 'inactive':
        return <Badge variant="neutral"><Clock className="h-3 w-3 mr-1" />Inactive</Badge>;
      case 'suspended':
        return <Badge variant="warning"><Pause className="h-3 w-3 mr-1" />Suspended</Badge>;
      case 'pending_verification':
        return <Badge variant="info"><Mail className="h-3 w-3 mr-1" />Pending</Badge>;
      default:
        return <Badge variant="neutral">{status}</Badge>;
    }
  };

  const formatDate = (dateString?: string) => {
    if (!dateString) return 'Never';
    return new Date(dateString).toLocaleDateString('en-US', {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
    });
  };

  return (
    <PageContainer>
      <div className="space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div>
              <h1 className="text-2xl font-semibold text-foreground">Users</h1>
              <p className="text-sm text-foreground-secondary mt-1">
                Manage user accounts and permissions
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
            <Button onClick={() => setShowInviteModal(true)}>
              <Plus className="h-4 w-4 mr-2" />
              Invite User
            </Button>
          </div>
        </div>


        {/* Search and filters */}
        <div className="flex flex-wrap items-center gap-4">
          <div className="relative flex-1 min-w-[200px] max-w-md">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-foreground-tertiary" />
            <Input
              placeholder="Search users..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="pl-10"
            />
          </div>
          
          <select
            value={roleFilter}
            onChange={(e) => setRoleFilter(e.target.value as UserRole | 'all')}
            className="px-3 py-2 bg-background-secondary border border-border-default rounded-md text-foreground text-sm focus:outline-none focus:ring-2 focus:ring-accent-blue"
          >
            <option value="all">All Roles</option>
            <option value="admin">Admin</option>
            <option value="devops_engineer">DevOps Engineer</option>
            <option value="developer">Developer</option>
            <option value="viewer">Viewer</option>
          </select>
          
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as UserStatus | 'all')}
            className="px-3 py-2 bg-background-secondary border border-border-default rounded-md text-foreground text-sm focus:outline-none focus:ring-2 focus:ring-accent-blue"
          >
            <option value="all">All Status</option>
            <option value="active">Active</option>
            <option value="inactive">Inactive</option>
            <option value="suspended">Suspended</option>
            <option value="pending_verification">Pending</option>
          </select>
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
        ) : filteredUsers.length === 0 ? (
          /* Empty state */
          <Card padding="lg">
            <div className="flex flex-col items-center justify-center py-12 text-center">
              <div className="flex h-12 w-12 items-center justify-center rounded-full bg-background-tertiary mb-4">
                <Users className="h-6 w-6 text-foreground-secondary" />
              </div>
              <h3 className="text-lg font-medium text-foreground mb-2">
                {searchQuery || roleFilter !== 'all' || statusFilter !== 'all' 
                  ? 'No users found' 
                  : 'No users yet'}
              </h3>
              <p className="text-sm text-foreground-secondary max-w-md mb-4">
                {searchQuery || roleFilter !== 'all' || statusFilter !== 'all'
                  ? 'Try adjusting your search or filters.'
                  : 'Invite your first user to get started.'}
              </p>
              {!searchQuery && roleFilter === 'all' && statusFilter === 'all' && (
                <Button onClick={() => setShowInviteModal(true)}>
                  <Plus className="h-4 w-4 mr-2" />
                  Invite User
                </Button>
              )}
            </div>
          </Card>
        ) : (
          /* Users table */
          <Card padding="none">
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr className="border-b border-border-default">
                    <th className="text-left text-xs font-medium text-foreground-secondary uppercase tracking-wider px-6 py-3">
                      User
                    </th>
                    <th className="text-left text-xs font-medium text-foreground-secondary uppercase tracking-wider px-6 py-3">
                      Role
                    </th>
                    <th className="text-left text-xs font-medium text-foreground-secondary uppercase tracking-wider px-6 py-3">
                      Status
                    </th>
                    <th className="text-left text-xs font-medium text-foreground-secondary uppercase tracking-wider px-6 py-3">
                      Tenant
                    </th>
                    <th className="text-left text-xs font-medium text-foreground-secondary uppercase tracking-wider px-6 py-3">
                      Last Login
                    </th>
                    <th className="text-right text-xs font-medium text-foreground-secondary uppercase tracking-wider px-6 py-3">
                      Actions
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-default">
                  {filteredUsers.map((user) => (
                    <tr 
                      key={user.uid}
                      className="hover:bg-background-hover transition-colors"
                    >
                      <td className="px-6 py-4">
                        <div className="flex items-center gap-3">
                          <div className="flex h-10 w-10 items-center justify-center rounded-full bg-background-tertiary overflow-hidden">
                            {user.avatarUrl ? (
                              <img 
                                src={user.avatarUrl} 
                                alt={user.username}
                                className="h-full w-full object-cover"
                              />
                            ) : (
                              <span className="text-sm font-medium text-foreground">
                                {user.username.charAt(0).toUpperCase()}
                              </span>
                            )}
                          </div>
                          <div>
                            <div className="font-medium text-foreground">
                              {user.fullName || user.username}
                            </div>
                            <div className="text-xs text-foreground-tertiary">
                              {user.email}
                            </div>
                          </div>
                        </div>
                      </td>
                      <td className="px-6 py-4">
                        {getRoleBadge(user.role)}
                      </td>
                      <td className="px-6 py-4">
                        {getStatusBadge(user.status)}
                      </td>
                      <td className="px-6 py-4">
                        <span className="text-sm text-foreground-secondary">
                          {user.tenantName || user.tenantId.slice(0, 8) + '...'}
                        </span>
                      </td>
                      <td className="px-6 py-4">
                        <span className="text-sm text-foreground-secondary">
                          {formatDate(user.lastLoginAt)}
                        </span>
                      </td>
                      <td className="px-6 py-4">
                        <div className="flex items-center justify-end gap-2">
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => handleEditRole(user)}
                            title="Edit role"
                          >
                            <Edit className="h-4 w-4" />
                          </Button>
                          {user.status === 'active' ? (
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => handleSuspend(user.uid)}
                              disabled={isActionLoading(user.uid)}
                              title="Suspend user"
                            >
                              <Pause className="h-4 w-4" />
                            </Button>
                          ) : user.status === 'suspended' ? (
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => handleReactivate(user.uid)}
                              disabled={isActionLoading(user.uid)}
                              title="Reactivate user"
                            >
                              <Play className="h-4 w-4" />
                            </Button>
                          ) : null}
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => handleDelete(user.uid)}
                            disabled={isActionLoading(user.uid)}
                            title="Delete user"
                          >
                            <Trash2 className="h-4 w-4 text-status-error" />
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        )}


        {/* Invite User Modal */}
        {showInviteModal && (
          <InviteUserModal
            tenants={tenants as Tenant[]}
            onClose={() => setShowInviteModal(false)}
            onSuccess={() => setShowInviteModal(false)}
          />
        )}

        {/* Edit Role Modal */}
        {showEditRoleModal && selectedUser && (
          <EditRoleModal
            user={selectedUser}
            onClose={() => {
              setShowEditRoleModal(false);
              setSelectedUser(null);
            }}
            onSuccess={() => {
              setShowEditRoleModal(false);
              setSelectedUser(null);
            }}
          />
        )}
      </div>
    </PageContainer>
  );
}

// ============================================
// Invite User Modal Component
// ============================================

interface InviteUserModalProps {
  tenants: Tenant[];
  onClose: () => void;
  onSuccess: () => void;
}

function InviteUserModal({ tenants, onClose, onSuccess }: InviteUserModalProps) {
  const inviteMutation = useInviteUser();

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const formData = new FormData(e.currentTarget);
    
    inviteMutation.mutate({
      email: formData.get('email') as string,
      role: formData.get('role') as UserRole,
      tenantId: (formData.get('tenantId') as string) || undefined,
    }, {
      onSuccess: () => onSuccess(),
    });
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      <div className="absolute inset-0 bg-black/50" onClick={onClose} />
      <div className="relative bg-background-secondary border border-border-default rounded-lg shadow-xl w-full max-w-md mx-4">
        <div className="p-6">
          <h2 className="text-lg font-semibold text-foreground mb-4">Invite User</h2>
          
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-foreground-secondary mb-1">
                Email Address
              </label>
              <Input
                name="email"
                type="email"
                placeholder="user@example.com"
                required
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-foreground-secondary mb-1">
                Role
              </label>
              <select
                name="role"
                className="w-full px-3 py-2 bg-background-primary border border-border-default rounded-md text-foreground focus:outline-none focus:ring-2 focus:ring-accent-blue"
                required
              >
                <option value="viewer">Viewer</option>
                <option value="developer">Developer</option>
                <option value="devops_engineer">DevOps Engineer</option>
                <option value="admin">Admin</option>
              </select>
            </div>

            <div>
              <label className="block text-sm font-medium text-foreground-secondary mb-1">
                Tenant (Optional)
              </label>
              <select
                name="tenantId"
                className="w-full px-3 py-2 bg-background-primary border border-border-default rounded-md text-foreground focus:outline-none focus:ring-2 focus:ring-accent-blue"
              >
                <option value="">Current Tenant</option>
                {tenants.map((tenant) => (
                  <option key={tenant.tenantId} value={tenant.tenantId}>
                    {tenant.name}
                  </option>
                ))}
              </select>
            </div>

            {inviteMutation.error && (
              <div className="text-sm text-status-error">
                {inviteMutation.error instanceof Error ? inviteMutation.error.message : 'Failed to invite user'}
              </div>
            )}

            <div className="flex justify-end gap-3 pt-4">
              <Button type="button" variant="secondary" onClick={onClose}>
                Cancel
              </Button>
              <Button type="submit" loading={inviteMutation.isPending}>
                Send Invitation
              </Button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}


// ============================================
// Edit Role Modal Component
// ============================================

interface EditRoleModalProps {
  user: UserWithDetails;
  onClose: () => void;
  onSuccess: () => void;
}

function EditRoleModal({ user, onClose, onSuccess }: EditRoleModalProps) {
  const [selectedRole, setSelectedRole] = useState<UserRole>(user.role);
  const updateRoleMutation = useUpdateUserRole();

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    
    updateRoleMutation.mutate({
      userId: user.uid,
      role: selectedRole,
    }, {
      onSuccess: () => onSuccess(),
    });
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      <div className="absolute inset-0 bg-black/50" onClick={onClose} />
      <div className="relative bg-background-secondary border border-border-default rounded-lg shadow-xl w-full max-w-md mx-4">
        <div className="p-6">
          <h2 className="text-lg font-semibold text-foreground mb-4">Edit User Role</h2>
          
          <div className="mb-4 p-3 bg-background-tertiary rounded-lg">
            <div className="text-sm text-foreground-secondary">Editing role for:</div>
            <div className="font-medium text-foreground">{user.fullName || user.username}</div>
            <div className="text-xs text-foreground-tertiary">{user.email}</div>
          </div>
          
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-foreground-secondary mb-2">
                Select Role
              </label>
              <div className="space-y-2">
                {(['viewer', 'developer', 'devops_engineer', 'admin'] as UserRole[]).map((role) => (
                  <label
                    key={role}
                    className={`flex items-center gap-3 p-3 rounded-lg border cursor-pointer transition-colors ${
                      selectedRole === role
                        ? 'border-accent-blue bg-accent-blue/10'
                        : 'border-border-default hover:border-border-hover'
                    }`}
                  >
                    <input
                      type="radio"
                      name="role"
                      value={role}
                      checked={selectedRole === role}
                      onChange={() => setSelectedRole(role)}
                      className="sr-only"
                    />
                    <div className="flex-1">
                      <div className="font-medium text-foreground capitalize">
                        {role.replace('_', ' ')}
                      </div>
                      <div className="text-xs text-foreground-tertiary">
                        {getRoleDescription(role)}
                      </div>
                    </div>
                    {selectedRole === role && (
                      <CheckCircle className="h-5 w-5 text-accent-blue" />
                    )}
                  </label>
                ))}
              </div>
            </div>

            {updateRoleMutation.error && (
              <div className="text-sm text-status-error">
                {updateRoleMutation.error instanceof Error ? updateRoleMutation.error.message : 'Failed to update role'}
              </div>
            )}

            <div className="flex justify-end gap-3 pt-4">
              <Button type="button" variant="secondary" onClick={onClose}>
                Cancel
              </Button>
              <Button type="submit" loading={updateRoleMutation.isPending} disabled={selectedRole === user.role}>
                Update Role
              </Button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}

function getRoleDescription(role: UserRole): string {
  switch (role) {
    case 'admin':
      return 'Full access to all features including tenant and user management';
    case 'devops_engineer':
      return 'Can view infrastructure diffs, plans, and manage deployments';
    case 'developer':
      return 'Can create applications and trigger deployments';
    case 'viewer':
      return 'Read-only access to dashboards and deployment status';
    default:
      return '';
  }
}


// ============================================
// Mock Data for Development
// ============================================

function getMockUsers(): UserWithDetails[] {
  return [
    {
      uid: 'user-001',
      username: 'john.doe',
      email: 'john@acme.com',
      fullName: 'John Doe',
      role: 'admin',
      status: 'active',
      authProvider: 'email',
      tenantId: 'tenant-001',
      tenantName: 'Acme Corporation',
      createdAt: '2024-01-15T10:00:00Z',
      lastLoginAt: '2024-06-15T09:30:00Z',
      avatarUrl: undefined,
    },
    {
      uid: 'user-002',
      username: 'jane.smith',
      email: 'jane@acme.com',
      fullName: 'Jane Smith',
      role: 'devops_engineer',
      status: 'active',
      authProvider: 'github',
      githubProfile: {
        githubId: 12345,
        githubUsername: 'janesmith',
        githubAvatarUrl: 'https://avatars.githubusercontent.com/u/12345',
      },
      tenantId: 'tenant-001',
      tenantName: 'Acme Corporation',
      createdAt: '2024-02-01T08:00:00Z',
      lastLoginAt: '2024-06-14T16:45:00Z',
      avatarUrl: 'https://avatars.githubusercontent.com/u/12345',
    },
    {
      uid: 'user-003',
      username: 'bob.wilson',
      email: 'bob@acme.com',
      fullName: 'Bob Wilson',
      role: 'developer',
      status: 'active',
      authProvider: 'email',
      tenantId: 'tenant-001',
      tenantName: 'Acme Corporation',
      createdAt: '2024-03-10T14:00:00Z',
      lastLoginAt: '2024-06-13T11:20:00Z',
      avatarUrl: undefined,
    },
    {
      uid: 'user-004',
      username: 'alice.johnson',
      email: 'alice@techstart.io',
      fullName: 'Alice Johnson',
      role: 'admin',
      status: 'active',
      authProvider: 'email',
      tenantId: 'tenant-002',
      tenantName: 'TechStart Inc',
      createdAt: '2024-03-20T08:00:00Z',
      lastLoginAt: '2024-06-15T08:00:00Z',
      avatarUrl: undefined,
    },
    {
      uid: 'user-005',
      username: 'charlie.brown',
      email: 'charlie@acme.com',
      fullName: 'Charlie Brown',
      role: 'viewer',
      status: 'suspended',
      authProvider: 'email',
      tenantId: 'tenant-001',
      tenantName: 'Acme Corporation',
      createdAt: '2024-04-05T10:00:00Z',
      lastLoginAt: '2024-05-20T14:30:00Z',
      avatarUrl: undefined,
    },
    {
      uid: 'user-006',
      username: 'diana.prince',
      email: 'diana@enterprise.com',
      fullName: 'Diana Prince',
      role: 'devops_engineer',
      status: 'pending_verification',
      authProvider: 'email',
      tenantId: 'tenant-003',
      tenantName: 'Enterprise Solutions',
      createdAt: '2024-06-01T09:00:00Z',
      lastLoginAt: undefined,
      avatarUrl: undefined,
    },
  ];
}

function getMockTenants(): Tenant[] {
  return [
    {
      tenantId: 'tenant-001',
      name: 'Acme Corporation',
      primaryUserId: 'user-001',
      subscriptionTierId: 'tier-pro',
      status: 'active',
      createdAt: '2024-01-15T10:00:00Z',
      updatedAt: '2024-06-01T14:30:00Z',
    },
    {
      tenantId: 'tenant-002',
      name: 'TechStart Inc',
      primaryUserId: 'user-004',
      subscriptionTierId: 'tier-starter',
      status: 'active',
      createdAt: '2024-03-20T08:00:00Z',
      updatedAt: '2024-05-15T11:00:00Z',
    },
    {
      tenantId: 'tenant-003',
      name: 'Enterprise Solutions',
      primaryUserId: 'user-006',
      subscriptionTierId: 'tier-enterprise',
      status: 'suspended',
      createdAt: '2023-11-01T09:00:00Z',
      updatedAt: '2024-04-01T16:00:00Z',
    },
  ];
}
