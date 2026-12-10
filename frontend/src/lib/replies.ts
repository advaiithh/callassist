/**
 * Replies from the government and the next draft up the ladder.
 * Shapes mirror `backend/conversation/check_views.py`.
 */
import { z } from 'zod';

import { apiRequest } from './api';
import { caseActions, caseSchema } from './cases';
import { draftDocumentSchema } from './conversation';

export const verdicts = [
  'resolved',
  'partially_resolved',
  'transferred',
  'generic_reply',
  'rejected_with_reason',
  'unclear',
] as const;
export type Verdict = (typeof verdicts)[number];

const pointSchema = z.object({ point: z.string(), addressed: z.boolean(), quote: z.string() });
export type PointCheck = z.infer<typeof pointSchema>;

export const closureCheckSchema = z.object({
  verdict: z.enum(verdicts),
  explanation: z.string(),
  addresses_points: z.array(pointSchema),
  reasons: z.array(z.string()),
  ai_suggestion: z.string(),
  decision: z.object({
    action: z.enum(caseActions).nullable(),
    alternatives: z.array(z.enum(caseActions)),
    rule: z.string(),
    last_day: z.string().nullable(),
    days_left: z.number().nullable(),
    verified: z.boolean(),
  }),
  text_read: z.string().nullable(),
  case: caseSchema,
});
export type ClosureCheck = z.infer<typeof closureCheckSchema>;

export const replyCheckSchema = z.object({
  summary: z.string(),
  refusal: z.boolean(),
  addresses_items: z.array(pointSchema),
  flags: z.array(z.object({ code: z.string(), ground: z.string(), section: z.string() })),
  appeal_advised: z.boolean(),
  first_appeal_last_day: z.string().nullable(),
  days_left: z.number().nullable(),
  draft: draftDocumentSchema.nullable(),
  text_read: z.string().nullable(),
  case: caseSchema,
});
export type ReplyCheck = z.infer<typeof replyCheckSchema>;

export const nextDraftSchema = draftDocumentSchema.extend({ language: z.string() });
export type NextDraft = z.infer<typeof nextDraftSchema>;

export const nextDocuments = [
  'cpgrams_appeal',
  'rti_on_grievance',
  'first_appeal',
  'second_appeal',
] as const;
export type NextDocument = (typeof nextDocuments)[number];

export interface ReplyInput {
  caseId: string;
  text: string;
  image: File | null;
  /** ISO date on the reply, if known. */
  on: string;
}

function replyBody(input: ReplyInput): FormData {
  const form = new FormData();
  form.append('case_id', input.caseId);
  if (input.text.trim()) form.append('text', input.text.trim());
  if (input.image) form.append('image', input.image, input.image.name);
  if (input.on) form.append('on', input.on);
  return form;
}

/** Is this closure reply a real fix? The next step comes from the rules, not the AI. */
export function checkClosure(input: ReplyInput): Promise<ClosureCheck> {
  return apiRequest('/api/check-closure/', closureCheckSchema, {
    method: 'POST',
    body: replyBody(input),
  });
}

/** What is wrong with this PIO reply? A first appeal comes back when one is advised. */
export function checkRtiReply(input: ReplyInput): Promise<ReplyCheck> {
  return apiRequest('/api/check-rti-reply/', replyCheckSchema, {
    method: 'POST',
    body: replyBody(input),
  });
}

/** The next document up the ladder, filled from the case's own dates. */
export function writeNextDraft(
  caseId: string,
  document: NextDocument,
  reasons: string[] = [],
): Promise<NextDraft> {
  return apiRequest(`/api/cases/${caseId}/next-draft/`, nextDraftSchema, {
    method: 'POST',
    body: { document, reasons },
  });
}

/** Which draft an action on the dashboard needs, if any. */
export function documentFor(action: string, ladder: 'grievance' | 'rti'): NextDocument | null {
  switch (action) {
    case 'file_cpgrams_appeal':
      return 'cpgrams_appeal';
    case 'file_rti':
      return ladder === 'grievance' ? 'rti_on_grievance' : null;
    case 'file_first_appeal':
      return 'first_appeal';
    case 'file_second_appeal':
      return 'second_appeal';
    default:
      return null;
  }
}
