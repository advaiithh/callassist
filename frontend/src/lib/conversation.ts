/**
 * The conversation API: one call per turn (`analyze`), then the drafts (`draft`).
 * Shapes mirror `backend/conversation/views.py`; zod rejects anything else.
 */
import { z } from 'zod';

import { apiRequest } from './api';

export const requestTypes = [
  'grievance',
  'rti_application',
  'first_appeal',
  'second_appeal',
  'cpgrams_appeal',
  'excluded',
] as const;
export type RequestType = (typeof requestTypes)[number];
export type DraftKind = Exclude<RequestType, 'excluded'>;

const authorityPickSchema = z.object({
  name: z.string(),
  score: z.number().min(0).max(1),
  reason: z.string(),
});
export type AuthorityPick = z.infer<typeof authorityPickSchema>;

export const extractionSchema = z.object({
  request_type: z.enum(requestTypes),
  exclusion_reason: z.enum(['court', 'religious', 'service_matter']).nullable(),
  summary_en: z.string(),
  government_level: z.enum(['central', 'state', 'unknown']),
  state: z.string().nullable(),
  authority_candidates: z.array(authorityPickSchema),
  information_sought: z.array(z.string()),
  grievance_facts: z.array(z.string()),
  missing_fields: z.array(z.string()),
  life_or_liberty: z.boolean(),
  confidence: z.number(),
});
export type Extraction = z.infer<typeof extractionSchema>;

export const channelSchema = z.object({
  channel: z.string(),
  reason: z.string(),
  portal_url: z.string().nullable(),
  body: z.string().nullable(),
  confident: z.boolean(),
});
export type ChannelInfo = z.infer<typeof channelSchema>;

export const analyzeResponseSchema = z.object({
  session: z.object({
    id: z.string(),
    state: z.enum(['COLLECTING', 'CLARIFYING', 'CONFIRMING', 'DRAFTED']),
    follow_ups: z.number(),
  }),
  extraction: extractionSchema,
  channel: channelSchema,
  next_question: z.object({ field: z.string(), text_en: z.string(), text: z.string() }).nullable(),
  excluded: z.boolean(),
});
export type AnalyzeResponse = z.infer<typeof analyzeResponseSchema>;

export const draftDocumentSchema = z.object({
  title: z.string(),
  kind: z.enum(['grievance', 'rti_application', 'first_appeal', 'second_appeal', 'cpgrams_appeal']),
  english_portal: z.string(),
  english_full: z.string(),
  native_full: z.string(),
  portal_length: z.number(),
  needs_pdf_attachment: z.boolean(),
  items: z.array(z.string()),
  subject: z.string(),
  relief: z.string(),
  warnings: z.array(z.string()),
});
export type DraftDocument = z.infer<typeof draftDocumentSchema>;

/** One way to reach a local office: a call, WhatsApp, SMS, email or its website. */
export const officeChannelSchema = z.object({
  kind: z.enum(['phone', 'whatsapp', 'sms', 'email', 'website']),
  value: z.string(),
  label: z.string(),
});
export type OfficeChannel = z.infer<typeof officeChannelSchema>;

/** A local civic complaint (water, ...) and the office that takes it, when known. */
export const localComplaintSchema = z.object({
  service: z.string(),
  office: z
    .object({
      id: z.string(),
      name: z.string(),
      matched_by: z.enum(['pin', 'place', 'state']),
      area: z.object({ kind: z.enum(['city', 'state', 'state_rural']), state: z.string() }),
      channels: z.array(officeChannelSchema).min(1),
      sources: z.array(z.string()),
      source_kind: z.enum(['official', 'secondary']),
      verified: z.boolean(),
    })
    .nullable(),
});
export type LocalComplaint = z.infer<typeof localComplaintSchema>;

export const draftResponseSchema = z.object({
  drafts: z.array(draftDocumentSchema).min(1),
  channel: channelSchema,
  deep_link: z.string().nullable(),
  authority: z.string(),
  language: z.string(),
  local: localComplaintSchema.nullish(),
});
export type DraftResponse = z.infer<typeof draftResponseSchema>;

export interface AnalyzeRequest {
  text: string;
  language: string;
  english?: string;
  session_id?: string;
}

/** One conversation turn: the server masks personal data, extracts, routes and may ask back. */
export function analyze(body: AnalyzeRequest): Promise<AnalyzeResponse> {
  return apiRequest('/api/analyze/', analyzeResponseSchema, { method: 'POST', body });
}

/** The citizen's own wording for one draft, from the Review screen. */
export interface DraftEdit {
  items: string[];
  subject: string;
  relief: string;
}

export interface DraftRequest {
  session_id: string;
  personal_ref?: string;
  authority?: string;
  edits?: DraftEdit[];
}

/** Write (or rewrite, with edits) every draft for a confirmed conversation. */
export function requestDrafts(body: DraftRequest): Promise<DraftResponse> {
  return apiRequest('/api/draft/', draftResponseSchema, { method: 'POST', body });
}
