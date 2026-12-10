import { act, render, renderHook } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { useDevices } from '../../src/lib/devices';
import { formatIsoDate, todayInIndia } from '../../src/lib/languages';
import { defaultRecordingQueue, memoryQueue, useOnline } from '../../src/lib/offlineQueue';

const wav = (text: string): Blob => new Blob([text], { type: 'audio/wav' });

describe('recording queues', () => {
  it('the memory queue lists oldest first and removes by id', async () => {
    const queue = memoryQueue();
    await queue.add({ id: 'b', language: 'hi', wav: wav('2'), createdAt: 2 });
    await queue.add({ id: 'a', language: 'hi', wav: wav('1'), createdAt: 1 });

    expect((await queue.list()).map((item) => item.id)).toEqual(['a', 'b']);
    await queue.remove('a');
    expect((await queue.list()).map((item) => item.id)).toEqual(['b']);
  });

  it('falls back to memory where IndexedDB is missing (as in jsdom)', async () => {
    const queue = defaultRecordingQueue();
    await queue.add({ id: 'x', language: 'ta', wav: wav('1'), createdAt: 1 });

    expect(await queue.list()).toHaveLength(1);
  });
});

describe('useOnline', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('follows the online and offline events', () => {
    const online = vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true);
    const { result } = renderHook(() => useOnline());
    expect(result.current).toBe(true);

    online.mockReturnValue(false);
    act(() => {
      window.dispatchEvent(new Event('offline'));
    });
    expect(result.current).toBe(false);
  });
});

describe('useDevices', () => {
  it('must be used inside its provider', () => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined); // React logs the throw
    function Probe(): null {
      useDevices();
      return null;
    }
    expect(() => render(<Probe />)).toThrow(/DevicesProvider/);
  });
});

describe('dates', () => {
  it('today is the calendar date in India', () => {
    // 20:00 UTC on 9 December is already 10 December in India.
    expect(todayInIndia(new Date('2026-12-09T20:00:00Z'))).toBe('2026-12-10');
  });

  it('formats ISO dates without time-zone drift', () => {
    expect(formatIsoDate('2027-01-30', 'en')).toBe('30 Jan 2027');
    expect(formatIsoDate('2027-01-30', 'hi')).toContain('2027');
  });
});
