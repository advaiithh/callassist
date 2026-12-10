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

/** Rungs of the escalation ladder, as `legal/escalation.py` names them. */
export const stages = [
  'DRAFT',
  'GRIEVANCE_FILED',
  'CLOSURE_CHECKED',
  'CPGRAMS_APPEAL_FILED',
  'RTI_FILED',
  'FIRST_APPEAL_FILED',
  'SECOND_APPEAL_FILED',
  'DONE',
] as const;
export type Stage = (typeof stages)[number];

export const caseActions = [
  'file_grievance',
  'record_closure',
  'file_cpgrams_appeal',
  'file_rti',
  'file_first_appeal',
  'file_second_appeal',
  'mark_resolved',
  'close',
  'record_transfer',
  'record_reply',
  'record_faa_order',
] as const;
export type CaseAction = (typeof caseActions)[number];

const nextStepSchema = z.object({
  action: z.enum(caseActions),
  rule: z.string(),
  earliest: z.string().nullable(),
  last_day: z.string().nullable(),
  verified: z.boolean(),
  missed: z.boolean(),
  days_left: z.number().nullable(),
});
export type NextStep = z.infer<typeof nextStepSchema>;

const deadlineSchema = z.object({
  key: z.string(),
  due: z.string(),
  actor: z.enum(['authority', 'citizen']),
  rule: z.string(),
  section: z.string(),
  verified: z.boolean(),
  days_left: z.number().nullable(),
});
export type DeadlineDetail = z.infer<typeof deadlineSchema>;

const draftsSchema = z.object({
  english_portal: z.string(),
  english_full: z.string(),
  native_full: z.string(),
});
export type CaseDrafts = z.infer<typeof draftsSchema>;

export const caseSchema = z.object({
  id: z.string(),
  uid: z.string(),
  kind: z.enum(caseKinds),
  title: z.string(),
  language: z.string(),
  status: z.enum(stages),
  authority: z.string().nullable(),
  government_level: z.enum(['central', 'state', 'unknown']),
  state: z.string().nullable(),
  created_at: z.string(),
  updated_at: z.string(),
  filed_on: z.string().nullable(),
  registration_no: z.string().nullable(),
  drafts: draftsSchema,
  deadlines: z.record(z.string(), z.string()),
  events: z.array(
    z.object({
      at: z.string(),
      action: z.string(),
      detail: z.string(),
      on: z.string().nullable(),
    }),
  ),
  personal_ref: z.string().nullable(),
  deadline_details: z.array(deadlineSchema),
  next_steps: z.array(nextStepSchema),
  allowed_actions: z.array(z.enum(caseActions)),
});

export type Case = z.infer<typeof caseSchema>;

const caseListSchema = z.object({ cases: z.array(caseSchema) });

export interface NewCase {
  kind: CaseKind;
  title: string;
  language: string;
  authority?: string;
  government_level?: 'central' | 'state' | 'unknown';
  state?: string | null;
  drafts?: CaseDrafts;
  personal_ref?: string;
  /** The numbered points of the document, used later to check replies against. */
  points?: string[];
}

export interface CaseEventInput {
  action: CaseAction;
  /** ISO date (YYYY-MM-DD), the day it happened in India. */
  on: string;
  registration_no?: string;
  via_apio?: boolean;
  life_or_liberty?: boolean;
  note?: string;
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

export function createCase(body: NewCase): Promise<Case> {
  return apiRequest('/api/cases/', caseSchema, { method: 'POST', body });
}

export function useCreateCase(): UseMutationResult<Case, Error, NewCase> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createCase,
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

/** Replace the case's letter with a newly written draft (for example, the appeal). */
export function useSaveCaseDrafts(caseId: string): UseMutationResult<Case, Error, CaseDrafts> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (drafts: CaseDrafts) =>
      apiRequest(`/api/cases/${caseId}/`, caseSchema, { method: 'PATCH', body: { drafts } }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: casesQueryKey }),
  });
}

/** Record that something happened ("I filed it on…"); the server recomputes every deadline. */
export function useRecordEvent(caseId: string): UseMutationResult<Case, Error, CaseEventInput> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: CaseEventInput) =>
      apiRequest(`/api/cases/${caseId}/events/`, caseSchema, { method: 'POST', body }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: casesQueryKey }),
  });
}
