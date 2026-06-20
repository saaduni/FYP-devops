'use client';

import React from 'react';
import Link from 'next/link';
import {
  Building2,
  Users,
  DollarSign,
  Rocket,
  UserPlus,
  TrendingUp,
  AlertTriangle,
  ArrowRight,
  RefreshCw,
} from 'lucide-react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  Legend,
} from 'recharts';
import { PageContainer } from '@/components/layout';
import { Card, Button, Badge } from '@/components/ui';
import { useDashboardStats, useTenants } from '@/hooks/useAdminData';
import type { Tenant, SubscriptionTier } from '@/types';

const TIER_COLORS: Record<string, string> = {
  'tier-hobby': '#6b7280',
  'tier-production': '#3b82f6',
  'tier-pro': '#3b82f6',
  'tier-high-traffic': '#f59e0b',
  'tier-enterprise': '#8b5cf6',
  unknown: '#ef4444',
};

const TIER_LABELS: Record<string, string> = {
  'tier-hobby': 'Hobby',
  'tier-production': 'Production',
  'tier-pro': 'Production',
  'tier-high-traffic': 'High Traffic',
  'tier-enterprise': 'Enterprise',
  unknown: 'Unknown',
};

const ROLE_COLORS = ['#3b82f6', '#10b981', '#f59e0b', '#8b5cf6', '#ef4444'];

const ROLE_LABELS: Record<string, string> = {
  admin: 'Admin',
  devops_engineer: 'DevOps',
  developer: 'Developer',
  viewer: 'Viewer',
};

function formatCurrency(amount: number): string {
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  }).format(amount);
}

function KPICard({
  title,
  value,
  subtitle,
  icon,
  trend,
  color,
}: {
  title: string;
  value: string | number;
  subtitle: string;
  icon: React.ReactNode;
  trend?: string;
  color: 'blue' | 'green' | 'purple' | 'amber';
}) {
  const colorMap = {
    blue: 'bg-accent-blue/10 text-accent-blue',
    green: 'bg-status-success/10 text-status-success',
    purple: 'bg-purple-500/10 text-purple-500',
    amber: 'bg-amber-500/10 text-amber-500',
  };

  return (
    <Card padding="lg">
      <div className="flex items-start justify-between">
        <div className="space-y-2">
          <p className="text-sm text-foreground-secondary">{title}</p>
          <p className="text-2xl font-bold text-foreground">{value}</p>
          <p className="text-xs text-foreground-tertiary">{subtitle}</p>
          {trend && (
            <p className="text-xs text-status-success flex items-center gap-1">
              <TrendingUp className="h-3 w-3" />
              {trend}
            </p>
          )}
        </div>
        <div className={`flex h-10 w-10 items-center justify-center rounded-lg ${colorMap[color]}`}>
          {icon}
        </div>
      </div>
    </Card>
  );
}

function SummaryRow({
  label,
  value,
  total,
  icon,
}: {
  label: string;
  value: number;
  total: number;
  icon: React.ReactNode;
}) {
  const pct = total > 0 ? Math.round((value / total) * 100) : 0;

  return (
    <div className="flex items-center justify-between">
      <div className="flex items-center gap-2">
        {icon}
        <span className="text-sm text-foreground-secondary">{label}</span>
      </div>
      <div className="flex items-center gap-3">
        <div className="w-24 h-2 bg-background-tertiary rounded-full overflow-hidden">
          <div
            className="h-full bg-accent-blue rounded-full transition-all"
            style={{ width: `${pct}%` }}
          />
        </div>
        <span className="text-sm font-medium text-foreground w-16 text-right">
          {value} / {total}
        </span>
      </div>
    </div>
  );
}

export default function AdminDashboardPage() {
  const { data: stats, isLoading, error, refetch, isFetching } = useDashboardStats();
  const { data: tenants = [] } = useTenants();

  if (isLoading) {
    return (
      <PageContainer>
        <div className="flex items-center justify-center py-20">
          <div className="h-8 w-8 animate-spin rounded-full border-2 border-foreground-tertiary border-t-accent-blue" />
        </div>
      </PageContainer>
    );
  }

  if (error || !stats) {
    return (
      <PageContainer>
        <div className="flex flex-col items-center justify-center py-20 gap-4">
          <AlertTriangle className="h-8 w-8 text-status-error" />
          <p className="text-sm text-status-error">Failed to load dashboard stats</p>
          <Button variant="secondary" onClick={() => refetch()}>
            <RefreshCw className="h-4 w-4 mr-2" />
            Retry
          </Button>
        </div>
      </PageContainer>
    );
  }

  const tierChartData = Object.entries(stats.subscriptions.tier_distribution).map(
    ([tierId, count]) => ({
      name: TIER_LABELS[tierId] || tierId,
      value: count,
      color: TIER_COLORS[tierId] || '#6b7280',
    }),
  );

  const roleChartData = Object.entries(stats.roles.distribution).map(
    ([role, count]) => ({
      name: ROLE_LABELS[role] || role,
      value: count,
    }),
  );

  const tenantStatusData = [
    { name: 'Active', value: stats.tenants.active, color: '#10b981' },
    { name: 'Suspended', value: stats.tenants.suspended, color: '#f59e0b' },
  ].filter((d) => d.value > 0);

  const recentTenants = (tenants as (Tenant & {
    subscriptionTier?: SubscriptionTier;
    primaryUser?: { email?: string };
  })[]).slice(0, 5);

  return (
    <PageContainer>
      <div className="space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-semibold text-foreground">Admin Dashboard</h1>
            <p className="text-sm text-foreground-secondary mt-1">
              Platform overview and analytics
            </p>
          </div>
          <Button variant="secondary" onClick={() => refetch()} disabled={isFetching}>
            <RefreshCw className={`h-4 w-4 mr-2 ${isFetching ? 'animate-spin' : ''}`} />
            Refresh
          </Button>
        </div>

        {/* KPI Cards */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <KPICard
            title="Total Tenants"
            value={stats.tenants.total}
            subtitle={`${stats.tenants.active} active`}
            icon={<Building2 className="h-6 w-6" />}
            trend={stats.recent_signups_30d > 0 ? `+${stats.recent_signups_30d} last 30d` : undefined}
            color="blue"
          />
          <KPICard
            title="Monthly Revenue"
            value={formatCurrency(stats.revenue.monthly_estimated)}
            subtitle="estimated from active tiers"
            icon={<DollarSign className="h-6 w-6" />}
            color="green"
          />
          <KPICard
            title="Total Users"
            value={stats.users.total}
            subtitle={`${stats.users.active} active`}
            icon={<Users className="h-6 w-6" />}
            trend={stats.recent_signups_30d > 0 ? `+${stats.recent_signups_30d} last 30d` : undefined}
            color="purple"
          />
          <KPICard
            title="Total Deployments"
            value={stats.deployments.total}
            subtitle="all time"
            icon={<Rocket className="h-6 w-6" />}
            color="amber"
          />
        </div>

        {/* Charts Row */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Subscription Tier Distribution */}
          <Card padding="lg">
            <h3 className="text-sm font-medium text-foreground-secondary mb-4">
              Subscription Tiers
            </h3>
            {tierChartData.length > 0 ? (
              <ResponsiveContainer width="100%" height={220}>
                <PieChart>
                  <Pie
                    data={tierChartData}
                    cx="50%"
                    cy="50%"
                    innerRadius={50}
                    outerRadius={80}
                    paddingAngle={3}
                    dataKey="value"
                  >
                    {tierChartData.map((entry, idx) => (
                      <Cell key={idx} fill={entry.color} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{
                      backgroundColor: 'var(--color-background-secondary)',
                      border: '1px solid var(--color-border-default)',
                      borderRadius: '8px',
                      fontSize: '13px',
                    }}
                  />
                  <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: '12px' }} />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex items-center justify-center h-[220px] text-sm text-foreground-tertiary">
                No subscription data yet
              </div>
            )}
          </Card>

          {/* User Role Distribution */}
          <Card padding="lg">
            <h3 className="text-sm font-medium text-foreground-secondary mb-4">
              User Roles
            </h3>
            {roleChartData.length > 0 ? (
              <ResponsiveContainer width="100%" height={220}>
                <BarChart data={roleChartData} layout="vertical">
                  <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                  <XAxis type="number" allowDecimals={false} />
                  <YAxis type="category" dataKey="name" width={70} tick={{ fontSize: 12 }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: 'var(--color-background-secondary)',
                      border: '1px solid var(--color-border-default)',
                      borderRadius: '8px',
                      fontSize: '13px',
                    }}
                  />
                  <Bar dataKey="value" radius={[0, 4, 4, 0]}>
                    {roleChartData.map((_, idx) => (
                      <Cell key={idx} fill={ROLE_COLORS[idx % ROLE_COLORS.length]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex items-center justify-center h-[220px] text-sm text-foreground-tertiary">
                No user data yet
              </div>
            )}
          </Card>

          {/* Tenant Status */}
          <Card padding="lg">
            <h3 className="text-sm font-medium text-foreground-secondary mb-4">
              Tenant Status
            </h3>
            {tenantStatusData.length > 0 ? (
              <ResponsiveContainer width="100%" height={220}>
                <PieChart>
                  <Pie
                    data={tenantStatusData}
                    cx="50%"
                    cy="50%"
                    innerRadius={50}
                    outerRadius={80}
                    paddingAngle={3}
                    dataKey="value"
                  >
                    {tenantStatusData.map((entry, idx) => (
                      <Cell key={idx} fill={entry.color} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{
                      backgroundColor: 'var(--color-background-secondary)',
                      border: '1px solid var(--color-border-default)',
                      borderRadius: '8px',
                      fontSize: '13px',
                    }}
                  />
                  <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: '12px' }} />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex items-center justify-center h-[220px] text-sm text-foreground-tertiary">
                No tenants yet
              </div>
            )}
          </Card>
        </div>

        {/* Recent Tenants + Quick Stats */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Recent Tenants */}
          <Card padding="lg">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-sm font-medium text-foreground-secondary">Recent Tenants</h3>
              <Link
                href="/admin/tenants"
                className="text-xs text-accent-blue hover:underline flex items-center gap-1"
              >
                View all <ArrowRight className="h-3 w-3" />
              </Link>
            </div>
            {recentTenants.length === 0 ? (
              <p className="text-sm text-foreground-tertiary py-4">No tenants yet</p>
            ) : (
              <div className="space-y-3">
                {recentTenants.map((tenant) => (
                  <Link
                    key={tenant.tenantId}
                    href={`/admin/tenants/${tenant.tenantId}`}
                    className="flex items-center justify-between p-3 rounded-lg bg-background-tertiary hover:bg-background-hover transition-colors"
                  >
                    <div className="flex items-center gap-3">
                      <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-background-secondary">
                        <Building2 className="h-4 w-4 text-foreground-secondary" />
                      </div>
                      <div>
                        <div className="text-sm font-medium text-foreground">{tenant.name}</div>
                        <div className="text-xs text-foreground-tertiary">
                          {tenant.primaryUser?.email || 'No primary user'}
                        </div>
                      </div>
                    </div>
                    <Badge
                      variant={
                        tenant.status === 'active'
                          ? 'success'
                          : tenant.status === 'suspended'
                          ? 'warning'
                          : 'neutral'
                      }
                    >
                      {tenant.status}
                    </Badge>
                  </Link>
                ))}
              </div>
            )}
          </Card>

          {/* Quick Stats Summary */}
          <Card padding="lg">
            <h3 className="text-sm font-medium text-foreground-secondary mb-4">
              Platform Summary
            </h3>
            <div className="space-y-4">
              <SummaryRow
                label="Active Subscribers"
                value={stats.tenants.active}
                total={stats.tenants.total}
                icon={<UserPlus className="h-4 w-4 text-status-success" />}
              />
              <SummaryRow
                label="Suspended Tenants"
                value={stats.tenants.suspended}
                total={stats.tenants.total}
                icon={<AlertTriangle className="h-4 w-4 text-status-warning" />}
              />
              <SummaryRow
                label="Active Users"
                value={stats.users.active}
                total={stats.users.total}
                icon={<Users className="h-4 w-4 text-accent-blue" />}
              />
              <SummaryRow
                label="Suspended Users"
                value={stats.users.suspended}
                total={stats.users.total}
                icon={<AlertTriangle className="h-4 w-4 text-status-warning" />}
              />

              <div className="pt-4 border-t border-border-default">
                <div className="flex items-center justify-between">
                  <span className="text-sm text-foreground-secondary">Est. Annual Revenue</span>
                  <span className="text-lg font-semibold text-foreground">
                    {formatCurrency(stats.revenue.monthly_estimated * 12)}
                  </span>
                </div>
                <div className="flex items-center justify-between mt-2">
                  <span className="text-sm text-foreground-secondary">Est. Monthly Revenue</span>
                  <span className="text-sm font-medium text-foreground">
                    {formatCurrency(stats.revenue.monthly_estimated)}
                  </span>
                </div>
              </div>

              <div className="pt-4 border-t border-border-default">
                <div className="flex items-center justify-between">
                  <span className="text-sm text-foreground-secondary">Sign-ups (last 30 days)</span>
                  <span className="text-sm font-medium text-foreground flex items-center gap-1">
                    <TrendingUp className="h-4 w-4 text-status-success" />
                    {stats.recent_signups_30d}
                  </span>
                </div>
              </div>
            </div>
          </Card>
        </div>
      </div>
    </PageContainer>
  );
}
