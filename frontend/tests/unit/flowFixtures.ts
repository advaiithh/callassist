import type { AnalyzeResponse, DraftResponse } from '../../src/lib/conversation';
import { emptyFlow, type FlowState } from '../../src/lib/flowState';

export const SESSION_ID = 'a'.repeat(32);
export const PERSONAL_ID = 'b'.repeat(32);

const PENSION = "Department of Pension and Pensioners' Welfare";

export function analysis(overrides: Partial<AnalyzeResponse> = {}): AnalyzeResponse {
  return {
    session: { id: SESSION_ID, state: 'CONFIRMING', follow_ups: 1 },
    extraction: {
      request_type: 'grievance',
      exclusion_reason: null,
      summary_en: "The citizen's family pension stopped without notice.",
      government_level: 'central',
      state: null,
      authority_candidates: [
        { name: PENSION, score: 0.86, reason: 'Pension payments for central pensioners.' },
        {
          name: 'Department of Financial Services',
          score: 0.32,
          reason: 'The pension is paid through a bank.',
        },
      ],
      information_sought: [],
      grievance_facts: ['No pension since March 2026.'],
      missing_fields: [],
      life_or_liberty: false,
      confidence: 0.82,
    },
    channel: {
      channel: 'cpgrams',
      reason: 'Central government grievances go to CPGRAMS.',
      portal_url: 'https://pgportal.gov.in',
      body: 'CPGRAMS',
      confident: true,
    },
    next_question: null,
    excluded: false,
    ...overrides,
  };
}

export const clarifying = (): AnalyzeResponse =>
  analysis({
    session: { id: SESSION_ID, state: 'CLARIFYING', follow_ups: 1 },
    next_question: {
      field: 'reference_number',
      text_en: 'Do you have a reference number?',
      text: 'क्या आपके पास कोई संदर्भ संख्या है?',
    },
  });

export const excluded = (): AnalyzeResponse =>
  analysis({
    extraction: { ...analysis().extraction, request_type: 'excluded', exclusion_reason: 'court' },
    channel: {
      channel: 'legal_aid',
      reason: 'Matters pending in court cannot be filed as grievances. Contact legal aid.',
      portal_url: 'https://nalsa.gov.in',
      body: null,
      confident: true,
    },
    excluded: true,
  });

export function drafts(overrides: Partial<DraftResponse> = {}): DraftResponse {
  return {
    drafts: [
      {
        title: "The citizen's family pension stopped without notice.",
        kind: 'grievance',
        english_portal: 'Family pension stopped\n1. No pension since March 2026.',
        english_full: 'To\nThe Secretary\n\nSubject: Family pension stopped\n\nName: Ravi Kumar',
        native_full: 'सेवा में\nसचिव\n\nविषय: पारिवारिक पेंशन बंद\n\nनाम: Ravi Kumar',
        portal_length: 52,
        needs_pdf_attachment: false,
        items: ['No pension since March 2026.', 'No notice was given.'],
        subject: 'Family pension stopped',
        relief: 'Restore the pension.',
        warnings: ['Check that this is the right authority and portal before filing.'],
      },
    ],
    channel: analysis().channel,
    deep_link: 'https://pgportal.gov.in',
    authority: PENSION,
    language: 'hi',
    ...overrides,
  };
}

/** A journey that has reached `step` (English unless another language is given). */
export function flowAt(
  step: 'consent' | 'talk' | 'details' | 'review' | 'output',
  language = 'en',
): FlowState {
  const base: FlowState = { ...emptyFlow, language };
  if (step === 'consent') return base;
  const consented = { ...base, noticeVersion: '2026-12-v1' };
  if (step === 'talk') return consented;
  const confirmed = {
    ...consented,
    turns: [
      {
        id: '1',
        role: 'citizen' as const,
        text: 'My pension stopped',
        english: null,
        lang: language,
      },
    ],
    analysis: analysis(),
  };
  if (step === 'details') return confirmed;
  return { ...confirmed, personalRef: PERSONAL_ID, drafts: drafts({ language }) };
}
