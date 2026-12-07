import { describe, expect, it, vi } from 'vitest';

import { ApiError, apiUrl, getJson } from '../../src/lib/api';
import { jsonResponse } from './helpers';

const isGreeting = (value: unknown): value is { hello: string } =>
  typeof value === 'object' && value !== null && 'hello' in value;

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

describe('getJson', () => {
  it('returns the parsed body when it has the expected shape', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ hello: 'world' })));

    await expect(getJson('/api/x/', isGreeting)).resolves.toEqual({ hello: 'world' });
  });

  it('asks for JSON and keeps caller headers and options', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ hello: 'world' }));
    vi.stubGlobal('fetch', fetchMock);
    const controller = new AbortController();

    await getJson('/api/x/', isGreeting, {
      headers: { 'X-Test': '1' },
      signal: controller.signal,
    });

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = new Headers(init.headers);
    expect(headers.get('Accept')).toBe('application/json');
    expect(headers.get('X-Test')).toBe('1');
    expect(init.signal).toBe(controller.signal);
  });

  it('raises ApiError with the HTTP status on a non-2xx answer', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ detail: 'x' }, 503)));

    await expect(getJson('/api/x/', isGreeting)).rejects.toMatchObject({
      name: 'ApiError',
      status: 503,
    });
  });

  it('raises ApiError without a status when the network fails', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));

    const error: unknown = await getJson('/api/x/', isGreeting).catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBeNull();
  });

  it('raises ApiError when the body is not JSON', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('<html>', { status: 200 })));

    await expect(getJson('/api/x/', isGreeting)).rejects.toBeInstanceOf(ApiError);
  });

  it('raises ApiError when the body has the wrong shape', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ other: true })));

    await expect(getJson('/api/x/', isGreeting)).rejects.toBeInstanceOf(ApiError);
  });
});
