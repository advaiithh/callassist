import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, type RenderResult } from '@testing-library/react';
import type { ReactElement } from 'react';
import { MemoryRouter } from 'react-router';
import { vi, type Mock } from 'vitest';

import { App } from '../../src/App';
import type { AudioDeps } from '../../src/lib/audio';
import { AuthProvider } from '../../src/lib/AuthProvider';
import { createFakeAuthClient, type AuthClient } from '../../src/lib/auth';
import { DevicesProvider } from '../../src/lib/devices';
import { FlowProvider } from '../../src/lib/flow';
import type { FlowState } from '../../src/lib/flowState';
import { memoryQueue, type RecordingQueue } from '../../src/lib/offlineQueue';
import type { SpeechOutput } from '../../src/lib/speech';

/** In-memory `Storage` so fake-auth tests never touch the real localStorage. */
export function memoryStorage(): Storage {
  const data = new Map<string, string>();
  return {
    get length() {
      return data.size;
    },
    clear: () => {
      data.clear();
    },
    getItem: (key) => data.get(key) ?? null,
    key: (index) => [...data.keys()][index] ?? null,
    removeItem: (key) => {
      data.delete(key);
    },
    setItem: (key, value) => {
      data.set(key, value);
    },
  };
}

/** A speaker that records what it was asked to say instead of making a sound. */
export interface FakeSpeech extends SpeechOutput {
  played: Blob[];
  spoken: { text: string; language: string }[];
}

export function fakeSpeech(browserVoice = true): FakeSpeech {
  const played: Blob[] = [];
  const spoken: { text: string; language: string }[] = [];
  return {
    played,
    spoken,
    playWav: (blob) => {
      played.push(blob);
      return Promise.resolve();
    },
    speakWithBrowser: (text, language) => {
      spoken.push({ text, language });
      return browserVoice;
    },
  };
}

interface RenderOptions {
  route?: string;
  client?: AuthClient;
  flow?: FlowState;
  flowStorage?: Storage;
  audioDeps?: AudioDeps;
  speech?: SpeechOutput;
  queue?: RecordingQueue;
}

/** Render with the app's providers. Retries are off so failures show at once. */
export function renderWithProviders(
  ui: ReactElement,
  {
    route = '/',
    client = createFakeAuthClient(memoryStorage()),
    flow,
    flowStorage = memoryStorage(),
    audioDeps,
    speech = fakeSpeech(),
    queue = memoryQueue(),
  }: RenderOptions = {},
): RenderResult {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider client={client}>
        <FlowProvider storage={flowStorage} {...(flow ? { initial: flow } : {})}>
          <DevicesProvider
            speechOutput={speech}
            recordingQueue={queue}
            {...(audioDeps ? { audioDeps } : {})}
          >
            <MemoryRouter initialEntries={[route]}>{ui}</MemoryRouter>
          </DevicesProvider>
        </FlowProvider>
      </AuthProvider>
    </QueryClientProvider>,
  );
}

/** Render the whole app (layout + routes) at `route`. */
export function renderApp(options: RenderOptions = {}): RenderResult {
  return renderWithProviders(<App />, options);
}

/** A fake client that is already signed in. */
export async function signedInClient(): Promise<AuthClient> {
  const client = createFakeAuthClient(memoryStorage());
  await client.signInWithGoogle();
  return client;
}

/** Build a JSON `Response` like the API sends. */
export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

type Handler = (init: RequestInit) => Response | Promise<Response>;

/**
 * Stub `fetch` with a tiny router keyed by `"METHOD /path"`.
 * Unknown routes answer 404 so a missing stub fails loudly.
 */
export function mockApi(routes: Record<string, Handler>): Mock {
  const fetchMock = vi.fn((input: RequestInfo | URL, init: RequestInit = {}) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
    const key = `${init.method ?? 'GET'} ${url}`;
    // The layout checks the backend's health on every page; answer "ok" unless a test says otherwise.
    const handler =
      routes[key] ?? (key === 'GET /api/health/' ? () => jsonResponse(HEALTHY) : undefined);
    return Promise.resolve(handler ? handler(init) : jsonResponse({ detail: 'Not found.' }, 404));
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

export const HEALTHY = { status: 'ok', ai_mode: 'fake', version: 'abc1234' } as const;

export function sampleCase(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    id: 'c'.repeat(32),
    uid: 'demo-user',
    kind: 'rti_application',
    title: 'Road repair spending',
    language: 'en',
    status: 'DRAFT',
    authority: null,
    government_level: 'unknown',
    state: null,
    created_at: '2026-12-08T08:30:00.000000Z',
    updated_at: '2026-12-08T08:30:00.000000Z',
    filed_on: null,
    registration_no: null,
    drafts: { english_portal: '', english_full: '', native_full: '' },
    deadlines: {},
    events: [
      {
        at: '2026-12-08T08:30:00.000000Z',
        action: 'created',
        detail: 'rti_application',
        on: null,
      },
    ],
    personal_ref: null,
    deadline_details: [],
    next_steps: [],
    allowed_actions: ['file_rti', 'close'],
    ...overrides,
  };
}
