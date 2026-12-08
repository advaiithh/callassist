import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, type RenderResult } from '@testing-library/react';
import type { ReactElement } from 'react';
import { MemoryRouter } from 'react-router';
import { vi, type Mock } from 'vitest';

import { App } from '../../src/App';
import { AuthProvider } from '../../src/lib/AuthProvider';
import { createFakeAuthClient, type AuthClient } from '../../src/lib/auth';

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

interface RenderOptions {
  route?: string;
  client?: AuthClient;
}

/** Render with the app's providers. Retries are off so failures show at once. */
export function renderWithProviders(
  ui: ReactElement,
  { route = '/', client = createFakeAuthClient(memoryStorage()) }: RenderOptions = {},
): RenderResult {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider client={client}>
        <MemoryRouter initialEntries={[route]}>{ui}</MemoryRouter>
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
    const handler = routes[key];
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
    events: [{ at: '2026-12-08T08:30:00.000000Z', action: 'created', detail: 'rti_application' }],
    personal_ref: null,
    ...overrides,
  };
}
