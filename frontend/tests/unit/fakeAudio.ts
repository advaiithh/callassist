import type {
  AnalyserLike,
  AudioDeps,
  LiveAudioContextLike,
  MediaRecorderLike,
  OfflineContextLike,
} from '../../src/lib/audio';

export interface FakeAudio {
  deps: AudioDeps;
  /** Advance the fake clock (ms). */
  advance(ms: number): void;
  /** Fire the pending auto-stop timer. */
  fireTimer(): void;
  tracksStopped(): boolean;
  recorder(): FakeMediaRecorder | null;
}

export class FakeMediaRecorder implements MediaRecorderLike {
  ondataavailable: ((event: { data: Blob }) => void) | null = null;
  onstop: (() => void) | null = null;
  state = 'inactive';

  start(): void {
    this.state = 'recording';
  }

  stop(): void {
    this.state = 'inactive';
    this.ondataavailable?.({ data: new Blob([new Uint8Array([1, 2, 3])]) });
    this.ondataavailable?.({ data: new Blob([]) });
    this.onstop?.();
  }
}

function fakeAudioBuffer(seconds: number, sampleRate: number): AudioBuffer {
  const samples = new Float32Array(Math.ceil(seconds * sampleRate)).fill(0.25);
  return {
    duration: seconds,
    sampleRate,
    length: samples.length,
    numberOfChannels: 1,
    getChannelData: () => samples,
  } as unknown as AudioBuffer;
}

interface Options {
  getUserMediaError?: Error;
  decodeError?: Error;
  recordedSeconds?: number;
}

export function fakeAudio({
  getUserMediaError,
  decodeError,
  recordedSeconds = 1.5,
}: Options = {}): FakeAudio {
  let clock = 0;
  let timer: (() => void) | null = null;
  let stopped = false;
  let currentRecorder: FakeMediaRecorder | null = null;

  const analyser: AnalyserLike = {
    fftSize: 0,
    getByteTimeDomainData(array: Uint8Array) {
      array.fill(192); // a steady, fairly loud signal
    },
  };

  const context: LiveAudioContextLike = {
    createMediaStreamSource: () => ({ connect: () => undefined }),
    createAnalyser: () => analyser,
    decodeAudioData: () =>
      decodeError
        ? Promise.reject(decodeError)
        : Promise.resolve(fakeAudioBuffer(recordedSeconds, 48_000)),
    close: () => Promise.resolve(),
  };

  const deps: AudioDeps = {
    getUserMedia: () =>
      getUserMediaError
        ? Promise.reject(getUserMediaError)
        : Promise.resolve({
            getTracks: () => [
              {
                stop: () => {
                  stopped = true;
                },
              },
            ],
          } as unknown as MediaStream),
    createMediaRecorder: () => {
      currentRecorder = new FakeMediaRecorder();
      return currentRecorder;
    },
    createAudioContext: () => context,
    createOfflineContext: (_channels, length, sampleRate): OfflineContextLike => ({
      createBufferSource: () => ({
        buffer: null,
        connect: () => undefined,
        start: () => undefined,
      }),
      destination: {},
      startRendering: () => Promise.resolve(fakeAudioBuffer(length / sampleRate, sampleRate)),
    }),
    now: () => clock,
    setTimeout: (callback) => {
      timer = callback;
      return 1;
    },
    clearTimeout: () => {
      timer = null;
    },
  };

  return {
    deps,
    advance: (ms) => {
      clock += ms;
    },
    fireTimer: () => {
      timer?.();
    },
    tracksStopped: () => stopped,
    recorder: () => currentRecorder,
  };
}

export function domError(name: string): Error {
  const error = new Error(name);
  error.name = name;
  return error;
}
