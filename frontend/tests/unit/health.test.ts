import { describe, expect, it, vi } from 'vitest';

import { fetchHealth, isHealth } from '../../src/lib/health';
import { HEALTHY, jsonResponse } from './helpers';

describe('isHealth', () => {
  it('accepts a healthy response in either AI mode', () => {
    expect(isHealth(HEALTHY)).toBe(true);
    expect(isHealth({ ...HEALTHY, ai_mode: 'live' })).toBe(true);
  });

  it.each([
    ['null', null],
    ['a string', 'ok'],
    ['a non-ok status', { ...HEALTHY, status: 'down' }],
    ['an unknown AI mode', { ...HEALTHY, ai_mode: 'turbo' }],
    ['a missing version', { status: 'ok', ai_mode: 'fake' }],
  ])('rejects %s', (_label, value) => {
    expect(isHealth(value)).toBe(false);
  });
});

describe('fetchHealth', () => {
  it('calls the health endpoint with the abort signal', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(HEALTHY));
    vi.stubGlobal('fetch', fetchMock);
    const controller = new AbortController();

    await expect(fetchHealth(controller.signal)).resolves.toEqual(HEALTHY);

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe('/api/health/');
    expect(init.signal).toBe(controller.signal);
  });
});
