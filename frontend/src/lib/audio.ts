/**
 * Microphone recording: MediaRecorder → decode → resample to 16 kHz mono → WAV.
 *
 * Browser APIs are reached through `AudioDeps`, so the whole flow can be tested
 * with fakes. The recording stops on its own at `maxSeconds`; a live level and
 * the elapsed time are available while it runs. Audio never leaves memory
 * except to be uploaded once.
 */
import { encodeWav, rmsLevel, TARGET_SAMPLE_RATE } from './wav';

export type RecorderErrorKind = 'permission-denied' | 'no-microphone' | 'unsupported' | 'failed';

/** A recording problem, with a kind the UI turns into a translated message. */
export class RecorderError extends Error {
  readonly kind: RecorderErrorKind;

  constructor(kind: RecorderErrorKind, options?: ErrorOptions) {
    super(`Recording failed: ${kind}`, options);
    this.name = 'RecorderError';
    this.kind = kind;
  }
}

export interface MediaRecorderLike {
  start(timeslice?: number): void;
  stop(): void;
  ondataavailable: ((event: { data: Blob }) => void) | null;
  onstop: (() => void) | null;
  state: string;
}

export interface AnalyserLike {
  fftSize: number;
  getByteTimeDomainData(array: Uint8Array): void;
}

export interface LiveAudioContextLike {
  createMediaStreamSource(stream: MediaStream): { connect(node: unknown): void };
  createAnalyser(): AnalyserLike;
  decodeAudioData(data: ArrayBuffer): Promise<AudioBuffer>;
  close(): Promise<void>;
}

export interface OfflineContextLike {
  createBufferSource(): {
    buffer: AudioBuffer | null;
    connect(node: unknown): void;
    start(): void;
  };
  destination: unknown;
  startRendering(): Promise<AudioBuffer>;
}

export interface AudioDeps {
  getUserMedia(constraints: MediaStreamConstraints): Promise<MediaStream>;
  createMediaRecorder(stream: MediaStream): MediaRecorderLike;
  createAudioContext(): LiveAudioContextLike;
  createOfflineContext(channels: number, length: number, sampleRate: number): OfflineContextLike;
  now(): number;
  setTimeout(callback: () => void, ms: number): number;
  clearTimeout(id: number): void;
}

/** The real browser implementations. */
export function browserAudioDeps(): AudioDeps {
  return {
    getUserMedia: (constraints) => navigator.mediaDevices.getUserMedia(constraints),
    createMediaRecorder: (stream) => new MediaRecorder(stream) as unknown as MediaRecorderLike,
    createAudioContext: () => new AudioContext(),
    createOfflineContext: (channels, length, sampleRate) =>
      new OfflineAudioContext(channels, length, sampleRate),
    now: () => performance.now(),
    setTimeout: (callback, ms) => window.setTimeout(callback, ms),
    clearTimeout: (id) => {
      window.clearTimeout(id);
    },
  };
}

/** True when this browser can record at all (insecure pages have no `mediaDevices`). */
export function recordingSupported(): boolean {
  return (
    typeof navigator !== 'undefined' &&
    'mediaDevices' in navigator &&
    typeof navigator.mediaDevices.getUserMedia === 'function' &&
    typeof window.MediaRecorder === 'function'
  );
}

function toRecorderError(error: unknown): RecorderError {
  const name = error instanceof Error ? error.name : '';
  if (name === 'NotAllowedError' || name === 'SecurityError') {
    return new RecorderError('permission-denied', { cause: error });
  }
  if (name === 'NotFoundError' || name === 'OverconstrainedError') {
    return new RecorderError('no-microphone', { cause: error });
  }
  return new RecorderError('failed', { cause: error });
}

/** Decode any recorded blob and resample it to a 16 kHz mono WAV. */
export async function toWav16k(blob: Blob, deps: AudioDeps): Promise<Blob> {
  const context = deps.createAudioContext();
  try {
    const decoded = await context.decodeAudioData(await blob.arrayBuffer());
    const length = Math.max(1, Math.ceil(decoded.duration * TARGET_SAMPLE_RATE));
    const offline = deps.createOfflineContext(1, length, TARGET_SAMPLE_RATE);
    const source = offline.createBufferSource();
    source.buffer = decoded;
    source.connect(offline.destination);
    source.start();
    const rendered = await offline.startRendering();
    const wav = encodeWav(rendered.getChannelData(0), TARGET_SAMPLE_RATE);
    return new Blob([wav], { type: 'audio/wav' });
  } catch (error) {
    throw new RecorderError('failed', { cause: error });
  } finally {
    void context.close();
  }
}

export interface RecordingSession {
  /** Stop now and get the 16 kHz WAV. Safe to call after an automatic stop. */
  stop(): Promise<Blob>;
  /** Stop and throw the audio away. */
  cancel(): void;
  /** Current loudness, 0..1. */
  level(): number;
  /** Seconds since recording started. */
  elapsed(): number;
}

export interface StartOptions {
  maxSeconds: number;
  /** Called once if the recording stops itself at `maxSeconds`. */
  onAutoStop?: () => void;
  deps?: AudioDeps;
}

/** Ask for the microphone and start recording. */
export async function startRecording({
  maxSeconds,
  onAutoStop,
  deps = browserAudioDeps(),
}: StartOptions): Promise<RecordingSession> {
  let stream: MediaStream;
  try {
    stream = await deps.getUserMedia({ audio: { channelCount: 1, echoCancellation: true } });
  } catch (error) {
    throw toRecorderError(error);
  }

  const context = deps.createAudioContext();
  const analyser = context.createAnalyser();
  analyser.fftSize = 1024;
  context.createMediaStreamSource(stream).connect(analyser);
  const levelBuffer = new Uint8Array(analyser.fftSize);

  const recorder = deps.createMediaRecorder(stream);
  const chunks: Blob[] = [];
  recorder.ondataavailable = (event) => {
    if (event.data.size > 0) {
      chunks.push(event.data);
    }
  };
  const stopped = new Promise<void>((resolve) => {
    recorder.onstop = () => {
      resolve();
    };
  });

  const startedAt = deps.now();
  let finished = false;
  const release = (): void => {
    stream.getTracks().forEach((track) => {
      track.stop();
    });
    void context.close();
  };
  const halt = (): void => {
    if (!finished) {
      finished = true;
      deps.clearTimeout(timer);
      if (recorder.state !== 'inactive') {
        recorder.stop();
      }
    }
  };
  const timer = deps.setTimeout(() => {
    halt();
    onAutoStop?.();
  }, maxSeconds * 1000);

  recorder.start(250);

  return {
    async stop() {
      halt();
      await stopped;
      release();
      return toWav16k(new Blob(chunks), deps);
    },
    cancel() {
      halt();
      release();
    },
    level() {
      analyser.getByteTimeDomainData(levelBuffer);
      return rmsLevel(levelBuffer);
    },
    elapsed() {
      return Math.min(maxSeconds, (deps.now() - startedAt) / 1000);
    },
  };
}
