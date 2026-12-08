import { afterEach, describe, expect, it, vi } from 'vitest';

import {
  browserAudioDeps,
  RecorderError,
  recordingSupported,
  startRecording,
  toWav16k,
} from '../../src/lib/audio';
import { domError, fakeAudio } from './fakeAudio';

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('startRecording', () => {
  it('records, resamples to 16 kHz and returns a WAV blob', async () => {
    const audio = fakeAudio({ recordedSeconds: 1.5 });

    const session = await startRecording({ maxSeconds: 60, deps: audio.deps });
    audio.advance(1500);
    expect(session.elapsed()).toBeCloseTo(1.5);
    expect(session.level()).toBeGreaterThan(0.5);

    const wav = await session.stop();

    expect(wav.type).toBe('audio/wav');
    expect(wav.size).toBe(44 + 1.5 * 16_000 * 2);
    expect(audio.tracksStopped()).toBe(true);
  });

  it('stops itself at the time limit and caps elapsed time', async () => {
    const audio = fakeAudio();
    const onAutoStop = vi.fn();

    const session = await startRecording({ maxSeconds: 60, onAutoStop, deps: audio.deps });
    audio.advance(61_000);
    audio.fireTimer();

    expect(onAutoStop).toHaveBeenCalledOnce();
    expect(audio.recorder()?.state).toBe('inactive');
    expect(session.elapsed()).toBe(60);
    await expect(session.stop()).resolves.toBeInstanceOf(Blob);
  });

  it.each([
    ['NotAllowedError', 'permission-denied'],
    ['SecurityError', 'permission-denied'],
    ['NotFoundError', 'no-microphone'],
    ['OverconstrainedError', 'no-microphone'],
    ['AbortError', 'failed'],
  ])('maps %s to a %s error', async (name, kind) => {
    const audio = fakeAudio({ getUserMediaError: domError(name) });

    await expect(startRecording({ maxSeconds: 60, deps: audio.deps })).rejects.toMatchObject({
      name: 'RecorderError',
      kind,
    });
  });

  it('maps non-Error failures to failed', async () => {
    const audio = fakeAudio();
    audio.deps.getUserMedia = () => Promise.reject(new Error('weird'));

    await expect(startRecording({ maxSeconds: 60, deps: audio.deps })).rejects.toMatchObject({
      kind: 'failed',
    });
  });

  it('cancel releases the microphone and discards the audio', async () => {
    const audio = fakeAudio();

    const session = await startRecording({ maxSeconds: 60, deps: audio.deps });
    session.cancel();

    expect(audio.tracksStopped()).toBe(true);
    expect(audio.recorder()?.state).toBe('inactive');
  });
});

describe('toWav16k', () => {
  it('turns decoding failures into RecorderError', async () => {
    const audio = fakeAudio({ decodeError: new Error('bad codec') });

    await expect(toWav16k(new Blob([new Uint8Array([1])]), audio.deps)).rejects.toBeInstanceOf(
      RecorderError,
    );
  });
});

describe('browser support', () => {
  it('reports unsupported browsers', () => {
    vi.stubGlobal('MediaRecorder', undefined);

    expect(recordingSupported()).toBe(false);
  });

  it('reports supported browsers', () => {
    vi.stubGlobal('MediaRecorder', vi.fn());
    vi.stubGlobal('navigator', { mediaDevices: { getUserMedia: () => undefined } });

    expect(recordingSupported()).toBe(true);
  });

  it('wires the real browser APIs lazily', () => {
    const deps = browserAudioDeps();
    const callback = vi.fn();

    const id = deps.setTimeout(callback, 10_000);
    deps.clearTimeout(id);

    expect(typeof deps.now()).toBe('number');
    expect(callback).not.toHaveBeenCalled();
  });
});
