import { useQuery, type UseQueryResult } from '@tanstack/react-query';
import { z } from 'zod';

import { apiRequest } from './api';

/** Body of `GET /api/health/`. */
export const healthSchema = z.object({
  status: z.literal('ok'),
  ai_mode: z.enum(['fake', 'live']),
  version: z.string(),
});

export type Health = z.infer<typeof healthSchema>;
export type AiMode = Health['ai_mode'];

/** Runtime check that a value is a healthy `/api/health/` response. */
export function isHealth(value: unknown): value is Health {
  return healthSchema.safeParse(value).success;
}

export function fetchHealth(signal: AbortSignal): Promise<Health> {
  return apiRequest('/api/health/', healthSchema, { signal });
}

export const healthQueryKey = ['health'] as const;

/** Query the backend's health; retries follow the app-wide QueryClient defaults. */
export function useHealth(): UseQueryResult<Health> {
  return useQuery({
    queryKey: healthQueryKey,
    queryFn: ({ signal }) => fetchHealth(signal),
  });
}
