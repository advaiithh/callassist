import {
  useMutation,
  useQuery,
  useQueryClient,
  type UseMutationResult,
  type UseQueryResult,
} from '@tanstack/react-query';
import { z } from 'zod';

import { apiRequest } from './api';

export const caseKinds = [
  'grievance',
  'cpgrams_appeal',
  'rti_application',
  'first_appeal',
  'second_appeal',
] as const;
export type CaseKind = (typeof caseKinds)[number];

export const caseSchema = z.object({
  id: z.string(),
  uid: z.string(),
  kind: z.enum(caseKinds),
  title: z.string(),
  language: z.string(),
  status: z.string(),
  authority: z.string().nullable(),
  government_level: z.enum(['central', 'state', 'unknown']),
  state: z.string().nullable(),
  created_at: z.string(),
  updated_at: z.string(),
  filed_on: z.string().nullable(),
  registration_no: z.string().nullable(),
  drafts: z.object({
    english_portal: z.string(),
    english_full: z.string(),
    native_full: z.string(),
  }),
  deadlines: z.record(z.string(), z.string()),
  events: z.array(z.object({ at: z.string(), action: z.string(), detail: z.string() })),
  personal_ref: z.string().nullable(),
});

export type Case = z.infer<typeof caseSchema>;

const caseListSchema = z.object({ cases: z.array(caseSchema) });

export interface NewCase {
  kind: CaseKind;
  title: string;
  language: string;
}

export const casesQueryKey = ['cases'] as const;

export function useCases(enabled = true): UseQueryResult<Case[]> {
  return useQuery({
    queryKey: casesQueryKey,
    queryFn: async ({ signal }) =>
      (await apiRequest('/api/cases/', caseListSchema, { signal })).cases,
    enabled,
  });
}

export function useCreateCase(): UseMutationResult<Case, Error, NewCase> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: NewCase) => apiRequest('/api/cases/', caseSchema, { method: 'POST', body }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: casesQueryKey }),
  });
}

export function useDeleteCase(): UseMutationResult<undefined, Error, string> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => apiRequest(`/api/cases/${id}/`, null, { method: 'DELETE' }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: casesQueryKey }),
  });
}
