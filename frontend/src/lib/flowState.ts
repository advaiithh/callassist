/**
 * The state of one citizen journey and the pure rules that change it.
 * The React provider lives in `flow.tsx`.
 */
import { z } from 'zod';

import {
  analyzeResponseSchema,
  draftResponseSchema,
  type AnalyzeResponse,
  type DraftResponse,
} from './conversation';

export const FLOW_STORAGE_KEY = 'callassist.flow.v1';

/** The screens of one journey, in order. */
export const FLOW_STEPS = ['language', 'consent', 'talk', 'details', 'review', 'output'] as const;
export type FlowStep = (typeof FLOW_STEPS)[number];

const turnSchema = z.object({
  id: z.string(),
  role: z.enum(['citizen', 'assistant']),
  text: z.string(),
  english: z.string().nullable(),
  lang: z.string(),
});
export type Turn = z.infer<typeof turnSchema>;

/** Where the citizen is, from "Use my current location" (the phone, then OpenStreetMap). */
const locationSchema = z.object({
  address: z.string(),
  pinCode: z.string().nullable(),
  place: z.string(),
});

const flowStateSchema = z.object({
  language: z.string().nullable(),
  noticeVersion: z.string().nullable(),
  turns: z.array(turnSchema),
  analysis: analyzeResponseSchema.nullable(),
  personalRef: z.string().nullable(),
  drafts: draftResponseSchema.nullable(),
  savedCaseIds: z.array(z.string()),
  location: locationSchema.nullish(),
});
export type FlowState = z.infer<typeof flowStateSchema>;

export const emptyFlow: FlowState = {
  language: null,
  noticeVersion: null,
  turns: [],
  analysis: null,
  personalRef: null,
  drafts: null,
  savedCaseIds: [],
  location: null,
};

export type FlowAction =
  | { type: 'chooseLanguage'; language: string }
  | { type: 'acceptNotice'; version: string }
  | { type: 'addTurn'; turn: Turn }
  | { type: 'setAnalysis'; analysis: AnalyzeResponse }
  | { type: 'setPersonalRef'; id: string }
  | { type: 'setDrafts'; drafts: DraftResponse }
  | { type: 'markSaved'; ids: string[] }
  | { type: 'setLocation'; location: z.infer<typeof locationSchema> }
  | { type: 'restart' }
  | { type: 'reset' };

const conversationCleared = {
  turns: [],
  analysis: null,
  drafts: null,
  savedCaseIds: [],
} satisfies Partial<FlowState>;

export function flowReducer(state: FlowState, action: FlowAction): FlowState {
  switch (action.type) {
    case 'chooseLanguage':
      // A new language starts a new conversation; consent is asked again in it.
      return action.language === state.language
        ? state
        : {
            ...emptyFlow,
            personalRef: state.personalRef,
            location: state.location ?? null,
            language: action.language,
          };
    case 'acceptNotice':
      return { ...state, noticeVersion: action.version };
    case 'addTurn':
      return { ...state, turns: [...state.turns, action.turn] };
    case 'setAnalysis':
      return { ...state, analysis: action.analysis, drafts: null, savedCaseIds: [] };
    case 'setPersonalRef':
      return { ...state, personalRef: action.id };
    case 'setDrafts':
      return { ...state, drafts: action.drafts, savedCaseIds: [] };
    case 'markSaved':
      return { ...state, savedCaseIds: action.ids };
    case 'setLocation':
      return { ...state, location: action.location };
    case 'restart':
      return { ...state, ...conversationCleared };
    case 'reset':
      return emptyFlow;
  }
}

/** Read a saved journey; anything unreadable or out of date starts afresh. */
export function loadFlow(storage: Storage | null): FlowState {
  try {
    const raw = storage?.getItem(FLOW_STORAGE_KEY);
    if (!raw) {
      return emptyFlow;
    }
    const parsed = flowStateSchema.safeParse(JSON.parse(raw));
    return parsed.success ? parsed.data : emptyFlow;
  } catch {
    return emptyFlow;
  }
}

export function saveFlow(storage: Storage | null, state: FlowState): void {
  try {
    storage?.setItem(FLOW_STORAGE_KEY, JSON.stringify(state));
  } catch {
    // Storage full or blocked (private mode): the journey just won't survive a reload.
  }
}
