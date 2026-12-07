import { useQuery, type UseQueryResult } from '@tanstack/react-query';

import { getJson } from './api';

export type AiMode = 'fake' | 'live';

/** Body of `GET /api/health/`. */
export interface Health {
  status: 'ok';
  ai_mode: AiMode;
  version: string;
}

/** Runtime check that a value is a healthy `/api/health/` response. */
export function isHealth(value: unknown): value is Health {
  if (typeof value !== 'object' || value === null) {
    return false;
  }
  const candidate = value as Record<string, unknown>;
  return (
    candidate.status === 'ok' &&
    (candidate.ai_mode === 'fake' || candidate.ai_mode === 'live') &&
    typeof candidate.version === 'string'
  );
}

export function fetchHealth(signal: AbortSignal): Promise<Health> {
  return getJson('/api/health/', isHealth, { signal });
}

export const healthQueryKey = ['health'] as const;

/** Query the backend's health; retries follow the app-wide QueryClient defaults. */
export function useHealth(): UseQueryResult<Health> {
  return useQuery({
    queryKey: healthQueryKey,
    queryFn: ({ signal }) => fetchHealth(signal),
  });
}
