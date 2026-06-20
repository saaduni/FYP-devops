'use server';

import { cookies } from 'next/headers';

const API_URL = process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';

async function getAuthToken(): Promise<string | undefined> {
  const cookieStore = await cookies();
  return cookieStore.get('auth_token')?.value;
}

export async function fetchTenants(): Promise<any[]> {
  const token = await getAuthToken();
  if (!token) throw new Error('Authentication required');

  const response = await fetch(`${API_URL}/admin/tenants`, {
    headers: { 'Authorization': `Bearer ${token}` },
    next: { revalidate: 30, tags: ['tenants'] },
  });

  if (!response.ok) {
    if (response.status === 403) throw new Error('Admin access required');
    throw new Error('Failed to fetch tenants');
  }

  const data = await response.json();
  return data.tenants || [];
}

export async function fetchUsers(): Promise<any[]> {
  const token = await getAuthToken();
  if (!token) throw new Error('Authentication required');

  const response = await fetch(`${API_URL}/admin/users`, {
    headers: { 'Authorization': `Bearer ${token}` },
    next: { revalidate: 30, tags: ['users'] },
  });

  if (!response.ok) {
    if (response.status === 403) throw new Error('Admin access required');
    throw new Error('Failed to fetch users');
  }

  const data = await response.json();
  return data.users || data || [];
}

export async function fetchSubscriptionTiers(): Promise<any[]> {
  const token = await getAuthToken();
  if (!token) throw new Error('Authentication required');

  const response = await fetch(`${API_URL}/admin/subscription-tiers`, {
    headers: { 'Authorization': `Bearer ${token}` },
    next: { revalidate: 300 },
  });

  if (!response.ok) {
    return [
      { tierId: 'tier-starter', name: 'Starter', maxApplications: 3, maxEnvironments: 9, maxDeploymentsPerMonth: 30, maxCostPerMonth: 500, features: ['Basic Support'] },
      { tierId: 'tier-pro', name: 'Professional', maxApplications: 10, maxEnvironments: 30, maxDeploymentsPerMonth: 100, maxCostPerMonth: 5000, features: ['Priority Support', 'Advanced Analytics'] },
      { tierId: 'tier-enterprise', name: 'Enterprise', maxApplications: 50, maxEnvironments: 150, maxDeploymentsPerMonth: 500, maxCostPerMonth: 25000, features: ['24/7 Support', 'Custom Integrations', 'SLA'] },
    ];
  }

  return response.json();
}
