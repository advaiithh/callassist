import { describe, expect, it } from 'vitest';

import { encodeWav, formatSeconds, rmsLevel, TARGET_SAMPLE_RATE } from '../../src/lib/wav';

function ascii(view: DataView, offset: number, length: number): string {
  return String.fromCharCode(
    ...Array.from({ length }, (_, index) => view.getUint8(offset + index)),
  );
}

describe('encodeWav', () => {
  it('writes a 16 kHz mono 16-bit PCM header', () => {
    const view = new DataView(encodeWav(new Float32Array(1600)));

    expect(ascii(view, 0, 4)).toBe('RIFF');
    expect(ascii(view, 8, 4)).toBe('WAVE');
    expect(ascii(view, 12, 4)).toBe('fmt ');
    expect(view.getUint16(20, true)).toBe(1); // PCM
    expect(view.getUint16(22, true)).toBe(1); // mono
    expect(view.getUint32(24, true)).toBe(TARGET_SAMPLE_RATE);
    expect(view.getUint32(28, true)).toBe(TARGET_SAMPLE_RATE * 2); // byte rate
    expect(view.getUint16(32, true)).toBe(2); // block align
    expect(view.getUint16(34, true)).toBe(16); // bits per sample
    expect(ascii(view, 36, 4)).toBe('data');
  });

  it('sizes the file from the sample count', () => {
    const buffer = encodeWav(new Float32Array(16_000));
    const view = new DataView(buffer);

    expect(buffer.byteLength).toBe(44 + 32_000);
    expect(view.getUint32(4, true)).toBe(36 + 32_000);
    expect(view.getUint32(40, true)).toBe(32_000);
  });

  it('converts and clamps samples', () => {
    const view = new DataView(encodeWav(new Float32Array([0, 1, -1, 2, -2, 0.5])));

    expect([0, 1, 2, 3, 4, 5].map((index) => view.getInt16(44 + index * 2, true))).toEqual([
      0, 32767, -32767, 32767, -32767, 16384,
    ]);
  });

  it('honours another sample rate', () => {
    expect(new DataView(encodeWav(new Float32Array(1), 24_000)).getUint32(24, true)).toBe(24_000);
  });
});

describe('rmsLevel', () => {
  it('is zero for silence and empty input', () => {
    expect(rmsLevel(new Float32Array(10))).toBe(0);
    expect(rmsLevel(new Uint8Array(10).fill(128))).toBe(0);
    expect(rmsLevel(new Float32Array())).toBe(0);
  });

  it('rises with loudness and is capped at 1', () => {
    expect(rmsLevel(new Float32Array(10).fill(0.25))).toBeCloseTo(0.5);
    expect(rmsLevel(new Float32Array(10).fill(0.9))).toBe(1);
    expect(rmsLevel(new Uint8Array(10).fill(160))).toBeCloseTo(0.5);
  });
});

describe('formatSeconds', () => {
  it.each([
    [0, '0:00'],
    [7.9, '0:07'],
    [60, '1:00'],
    [125, '2:05'],
    [-3, '0:00'],
  ])('formats %s as %s', (seconds, text) => {
    expect(formatSeconds(seconds)).toBe(text);
  });
});
