/**
 * The citizen's journey through one problem: language → consent → talk →
 * details → review → output. Kept in `sessionStorage` so a reload (or a
 * phone that drops the tab) does not lose the conversation; it disappears
 * when the tab closes or the citizen signs out.
 */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useReducer,
  type JSX,
  type ReactNode,
} from 'react';
import type { AnalyzeResponse, DraftResponse } from './conversation';
import { flowReducer, loadFlow, saveFlow, type FlowState, type Turn } from './flowState';
import type { DetectedAddress } from './location';

function defaultStorage(): Storage | null {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

export interface Flow {
  state: FlowState;
  chooseLanguage: (language: string) => void;
  acceptNotice: (version: string) => void;
  addTurn: (turn: Omit<Turn, 'id'>) => void;
  setAnalysis: (analysis: AnalyzeResponse) => void;
  setPersonalRef: (id: string) => void;
  setDrafts: (drafts: DraftResponse) => void;
  markSaved: (ids: string[]) => void;
  setLocation: (location: DetectedAddress) => void;
  restart: () => void;
  reset: () => void;
}

const FlowContext = createContext<Flow | null>(null);

interface FlowProviderProps {
  children: ReactNode;
  /** Inject storage in tests; `sessionStorage` otherwise. */
  storage?: Storage | null;
  initial?: FlowState;
}

let turnCounter = 0;

export function FlowProvider({ children, storage, initial }: FlowProviderProps): JSX.Element {
  const store = storage === undefined ? defaultStorage() : storage;
  const [state, dispatch] = useReducer(
    flowReducer,
    initial ?? null,
    (seed) => seed ?? loadFlow(store),
  );

  useEffect(() => {
    saveFlow(store, state);
  }, [store, state]);

  const addTurn = useCallback((turn: Omit<Turn, 'id'>) => {
    turnCounter += 1;
    dispatch({ type: 'addTurn', turn: { ...turn, id: `${Date.now()}-${turnCounter}` } });
  }, []);

  const value = useMemo<Flow>(
    () => ({
      state,
      chooseLanguage: (language) => {
        dispatch({ type: 'chooseLanguage', language });
      },
      acceptNotice: (version) => {
        dispatch({ type: 'acceptNotice', version });
      },
      addTurn,
      setAnalysis: (analysis) => {
        dispatch({ type: 'setAnalysis', analysis });
      },
      setPersonalRef: (id) => {
        dispatch({ type: 'setPersonalRef', id });
      },
      setDrafts: (drafts) => {
        dispatch({ type: 'setDrafts', drafts });
      },
      markSaved: (ids) => {
        dispatch({ type: 'markSaved', ids });
      },
      setLocation: (location) => {
        dispatch({ type: 'setLocation', location });
      },
      restart: () => {
        dispatch({ type: 'restart' });
      },
      reset: () => {
        dispatch({ type: 'reset' });
      },
    }),
    [state, addTurn],
  );

  return <FlowContext.Provider value={value}>{children}</FlowContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components -- hook belongs with its provider
export function useFlow(): Flow {
  const flow = useContext(FlowContext);
  if (!flow) {
    throw new Error('useFlow must be used inside <FlowProvider>');
  }
  return flow;
}
