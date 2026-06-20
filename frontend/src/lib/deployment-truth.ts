// Client-safe re-export for deployment display resolution utilities.
// Importing from `@/lib/data` pulls in server-only modules (e.g. `next/headers`).
export {
  resolveDeploymentDisplay,
  resolveFromApplication,
  resolveFromSummary,
} from '@/lib/data/deployment-truth';
export type { DisplayState } from '@/lib/data/deployment-truth';

