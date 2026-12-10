import { act, render, renderHook, screen } from '@testing-library/react';
import type { ReactNode } from 'react';
import { describe, expect, it, vi } from 'vitest';

import { FlowProvider, useFlow } from '../../src/lib/flow';
import {
  emptyFlow,
  FLOW_STORAGE_KEY,
  flowReducer,
  loadFlow,
  saveFlow,
} from '../../src/lib/flowState';
import { analysis, drafts, flowAt } from './flowFixtures';
import { memoryStorage } from './helpers';

describe('flowReducer', () => {
  it('starts a fresh journey when the language changes, keeping saved details', () => {
    const state = { ...flowAt('review'), personalRef: 'p1' };

    const next = flowReducer(state, { type: 'chooseLanguage', language: 'ta' });

    expect(next).toEqual({ ...emptyFlow, language: 'ta', personalRef: 'p1' });
  });

  it('keeps everything when the same language is chosen again', () => {
    const state = flowAt('review', 'hi');

    expect(flowReducer(state, { type: 'chooseLanguage', language: 'hi' })).toBe(state);
  });

  it('drops old drafts when the analysis changes', () => {
    const state = { ...flowAt('output'), savedCaseIds: ['x'] };

    const next = flowReducer(state, { type: 'setAnalysis', analysis: analysis() });

    expect(next.drafts).toBeNull();
    expect(next.savedCaseIds).toEqual([]);
  });

  it('restart clears the conversation but keeps language, consent and details', () => {
    const state = flowAt('output');

    const next = flowReducer(state, { type: 'restart' });

    expect(next).toEqual({
      ...state,
      turns: [],
      analysis: null,
      drafts: null,
      savedCaseIds: [],
    });
  });

  it('reset forgets everything', () => {
    expect(flowReducer(flowAt('output'), { type: 'reset' })).toBe(emptyFlow);
  });
});

describe('loadFlow and saveFlow', () => {
  it('round-trips a journey', () => {
    const storage = memoryStorage();
    saveFlow(storage, flowAt('output'));

    expect(loadFlow(storage)).toEqual(flowAt('output'));
  });

  it.each([
    ['nothing saved', null],
    ['broken JSON', '{nope'],
    ['an old shape', JSON.stringify({ language: 7 })],
  ])('starts afresh with %s', (_label, raw) => {
    const storage = memoryStorage();
    if (raw !== null) storage.setItem(FLOW_STORAGE_KEY, raw);

    expect(loadFlow(storage)).toEqual(emptyFlow);
  });

  it('survives storage that throws or is missing', () => {
    const broken: Storage = {
      length: 0,
      clear: () => undefined,
      key: () => null,
      removeItem: () => undefined,
      getItem: () => {
        throw new Error('blocked');
      },
      setItem: () => {
        throw new Error('full');
      },
    };

    expect(loadFlow(broken)).toEqual(emptyFlow);
    expect(() => {
      saveFlow(broken, emptyFlow);
    }).not.toThrow();
    expect(loadFlow(null)).toEqual(emptyFlow);
  });
});

describe('FlowProvider', () => {
  it('saves every change to storage and reloads it', () => {
    const storage = memoryStorage();
    const wrapper = ({ children }: { children: ReactNode }) => (
      <FlowProvider storage={storage}>{children}</FlowProvider>
    );
    const { result } = renderHook(() => useFlow(), { wrapper });

    act(() => {
      result.current.chooseLanguage('ta');
      result.current.acceptNotice('v1');
      result.current.addTurn({ role: 'citizen', text: 'வணக்கம்', english: null, lang: 'ta' });
      result.current.setPersonalRef('p1');
      result.current.setAnalysis(analysis());
      result.current.setDrafts(drafts());
      result.current.markSaved(['c1']);
    });

    const saved = loadFlow(storage);
    expect(saved.language).toBe('ta');
    expect(saved.noticeVersion).toBe('v1');
    expect(saved.turns[0]?.text).toBe('வணக்கம்');
    expect(saved.turns[0]?.id).toBeTruthy();
    expect(saved.savedCaseIds).toEqual(['c1']);

    act(() => {
      result.current.restart();
    });
    expect(loadFlow(storage).turns).toEqual([]);
    act(() => {
      result.current.reset();
    });
    expect(loadFlow(storage)).toEqual(emptyFlow);
  });

  it('uses sessionStorage when no storage is given', () => {
    window.sessionStorage.clear();
    function Show(): ReactNode {
      return useFlow().state.language ?? 'none';
    }

    render(
      <FlowProvider initial={flowAt('talk', 'hi')}>
        <Show />
      </FlowProvider>,
    );

    expect(screen.getByText('hi')).toBeInTheDocument();
    expect(loadFlow(window.sessionStorage).language).toBe('hi');
  });

  it('useFlow outside the provider is a programming error', () => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined); // React logs the throw
    expect(() => renderHook(() => useFlow())).toThrow(/FlowProvider/);
  });
});
