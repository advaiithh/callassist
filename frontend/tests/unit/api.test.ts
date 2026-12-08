import { afterEach, describe, expect, it, vi } from 'vitest';
import { z } from 'zod';

import { ApiError, apiRequest, apiUrl, setTokenProvider } from '../../src/lib/api';
import { jsonResponse } from './helpers';

const greeting = z.object({ hello: z.string() });

afterEach(() => {
  setTokenProvider(() => Promise.resolve(null));
});

function lastInit(fetchMock: ReturnType<typeof vi.fn>): RequestInit {
  const call = fetchMock.mock.calls.at(-1) as [string, RequestInit];
  return call[1];
}

describe('apiUrl', () => {
  it('stays relative when no backend URL is configured (dev proxy)', () => {
    vi.stubEnv('VITE_API_URL', '');

    expect(apiUrl('/api/health/')).toBe('/api/health/');
  });

  it('prefixes the configured backend URL without doubling slashes', () => {
    vi.stubEnv('VITE_API_URL', 'https://api.example.org/');

    expect(apiUrl('/api/health/')).toBe('https://api.example.org/api/health/');
  });

  it('adds a missing leading slash', () => {
    vi.stubEnv('VITE_API_URL', '');

    expect(apiUrl('api/health/')).toBe('/api/health/');
  });
});

describe('apiRequest', () => {
  it('returns the validated body', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ hello: 'world', extra: 1 })));

    await expect(apiRequest('/api/x/', greeting)).resolves.toEqual({ hello: 'world' });
  });

  it('asks for JSON, keeps caller headers and forwards the abort signal', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ hello: 'world' }));
    vi.stubGlobal('fetch', fetchMock);
    const controller = new AbortController();

    await apiRequest('/api/x/', greeting, {
      headers: { 'X-Test': '1' },
      signal: controller.signal,
    });

    const init = lastInit(fetchMock);
    const headers = new Headers(init.headers);
    expect(init.method).toBe('GET');
    expect(headers.get('Accept')).toBe('application/json');
    expect(headers.get('X-Test')).toBe('1');
    expect(headers.has('Authorization')).toBe(false);
    expect(init.signal).toBe(controller.signal);
  });

  it('attaches the ID token and a JSON body', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ hello: 'created' }, 201));
    vi.stubGlobal('fetch', fetchMock);
    setTokenProvider(() => Promise.resolve('test:alice'));

    await apiRequest('/api/x/', greeting, { method: 'POST', body: { a: 1 } });

    const init = lastInit(fetchMock);
    const headers = new Headers(init.headers);
    expect(init.method).toBe('POST');
    expect(headers.get('Authorization')).toBe('Bearer test:alice');
    expect(headers.get('Content-Type')).toBe('application/json');
    expect(init.body).toBe('{"a":1}');
  });

  it('resolves 204 No Content to undefined', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 204 })));

    await expect(apiRequest('/api/x/', null, { method: 'DELETE' })).resolves.toBeUndefined();
  });

  it('reports a failed no-content request', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ detail: 'no' }, 404)));

    await expect(apiRequest('/api/x/', null, { method: 'DELETE' })).rejects.toMatchObject({
      status: 404,
    });
  });

  it('raises ApiError with the status and field errors on a 400', async () => {
    const body = { detail: 'Bad', errors: [{ field: 'title', message: 'Field required' }] };
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse(body, 400)));

    await expect(apiRequest('/api/x/', greeting)).rejects.toMatchObject({
      name: 'ApiError',
      status: 400,
      fieldErrors: [{ field: 'title', message: 'Field required' }],
    });
  });

  it('copes with error bodies that carry no field list', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ detail: 'x' }, 503)));

    await expect(apiRequest('/api/x/', greeting)).rejects.toMatchObject({
      status: 503,
      fieldErrors: [],
    });
  });

  it('raises ApiError without a status when the network fails', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));

    const error: unknown = await apiRequest('/api/x/', greeting).catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBeNull();
  });

  it('raises ApiError when the body is not JSON', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('<html>', { status: 200 })));

    await expect(apiRequest('/api/x/', greeting)).rejects.toBeInstanceOf(ApiError);
  });

  it('raises ApiError when the body has the wrong shape', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ other: true })));

    await expect(apiRequest('/api/x/', greeting)).rejects.toBeInstanceOf(ApiError);
  });
});
