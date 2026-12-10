/**
 * Account API: privacy-notice consent and the citizen's typed personal details.
 * Personal details go to `/api/me/personal/` only and are never sent to an AI.
 */
import { z } from 'zod';

import { apiRequest } from './api';

const consentRecordSchema = z.object({
  id: z.string(),
  version: z.string(),
  language: z.string(),
  accepted_at: z.string(),
});

const consentStatusSchema = z.object({
  current_version: z.string(),
  latest: consentRecordSchema.nullable(),
});
export type ConsentStatus = z.infer<typeof consentStatusSchema>;

export function getConsentStatus(): Promise<ConsentStatus> {
  return apiRequest('/api/consent/', consentStatusSchema);
}

/** Record that the citizen accepted notice `version`, shown (and read aloud) in `language`. */
export async function acceptNotice(language: string): Promise<string> {
  const { current_version: version } = await getConsentStatus();
  await apiRequest('/api/consent/', consentRecordSchema, {
    method: 'POST',
    body: { version, language },
  });
  return version;
}

export interface PersonalDetails {
  full_name: string;
  address: string;
  pin_code: string | null;
  phone: string | null;
  email: string | null;
  is_bpl: boolean;
}

const personalRecordSchema = z.object({
  id: z.string(),
  full_name: z.string(),
  address: z.string(),
  pin_code: z.string().nullable(),
  phone: z.string().nullable(),
  email: z.string().nullable(),
  is_bpl: z.boolean(),
  bpl_card_number: z.string().nullable(),
  updated_at: z.string(),
});
export type PersonalRecord = z.infer<typeof personalRecordSchema>;

/** Create the details, or replace them when `id` is known. */
export function savePersonal(details: PersonalDetails, id?: string): Promise<PersonalRecord> {
  return id
    ? apiRequest(`/api/me/personal/${id}/`, personalRecordSchema, { method: 'PUT', body: details })
    : apiRequest('/api/me/personal/', personalRecordSchema, { method: 'POST', body: details });
}

export function getPersonal(id: string): Promise<PersonalRecord> {
  return apiRequest(`/api/me/personal/${id}/`, personalRecordSchema);
}
