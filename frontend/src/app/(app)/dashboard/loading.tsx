import { PageContainer } from '@/components/layout/PageContainer';

export default function DashboardLoading() {
  return (
    <PageContainer>
      <div className="space-y-8">
        <div className="space-y-2">
          <div className="h-8 w-40 animate-pulse rounded bg-[var(--background-tertiary)]" />
          <div className="h-4 w-72 animate-pulse rounded bg-[var(--background-tertiary)]" />
        </div>

        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => (
            <div
              key={index}
              className="h-28 animate-pulse rounded-xl border border-[var(--border-default)] bg-[var(--background-secondary)]"
            />
          ))}
        </div>

        <div className="grid gap-4 xl:grid-cols-[1.25fr_0.75fr]">
          <div className="h-[420px] animate-pulse rounded-xl border border-violet-600 bg-[#7c3aed]" />
          <div className="h-[420px] animate-pulse rounded-xl border border-[var(--border-default)] bg-[var(--background-secondary)]" />
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          <div className="h-80 animate-pulse rounded-xl border border-[var(--border-default)] bg-[var(--background-secondary)]" />
          <div className="h-80 animate-pulse rounded-xl border border-[var(--border-default)] bg-[var(--background-secondary)]" />
        </div>
      </div>
    </PageContainer>
  );
}
