import { useCallback, useEffect, useRef, useState } from 'react';

import {
  RecorderError,
  startRecording,
  type AudioDeps,
  type RecorderErrorKind,
  type RecordingSession,
} from './audio';

export type RecorderStatus = 'idle' | 'requesting' | 'recording' | 'processing' | 'error';

export interface RecorderState {
  status: RecorderStatus;
  elapsed: number;
  level: number;
  error: RecorderErrorKind | null;
  /** True if the last recording stopped itself at the time limit. */
  hitLimit: boolean;
}

export interface UseRecorder extends RecorderState {
  start(): Promise<void>;
  /** Stop and return the 16 kHz WAV (or `null` if nothing was recording). */
  stop(): Promise<Blob | null>;
  cancel(): void;
}

const INITIAL: RecorderState = {
  status: 'idle',
  elapsed: 0,
  level: 0,
  error: null,
  hitLimit: false,
};

/** Recording state for a screen: start/stop, a live timer and level, friendly errors. */
export function useRecorder(
  maxSeconds: number,
  onRecorded: (wav: Blob) => void,
  deps?: AudioDeps,
): UseRecorder {
  const [state, setState] = useState<RecorderState>(INITIAL);
  const session = useRef<RecordingSession | null>(null);
  const frame = useRef<number | null>(null);
  const onRecordedRef = useRef(onRecorded);
  useEffect(() => {
    onRecordedRef.current = onRecorded;
  }, [onRecorded]);

  const stopTicking = (): void => {
    if (frame.current !== null) {
      window.clearInterval(frame.current);
      frame.current = null;
    }
  };

  const finish = useCallback(async (): Promise<Blob | null> => {
    const current = session.current;
    if (!current) {
      return null;
    }
    session.current = null;
    stopTicking();
    setState((previous) => ({ ...previous, status: 'processing', level: 0 }));
    try {
      const wav = await current.stop();
      setState((previous) => ({ ...previous, status: 'idle' }));
      onRecordedRef.current(wav);
      return wav;
    } catch (error) {
      const kind = error instanceof RecorderError ? error.kind : 'failed';
      setState((previous) => ({ ...previous, status: 'error', error: kind }));
      return null;
    }
  }, []);

  const start = useCallback(async (): Promise<void> => {
    setState({ ...INITIAL, status: 'requesting' });
    try {
      const options = {
        maxSeconds,
        onAutoStop: () => {
          setState((previous) => ({ ...previous, hitLimit: true }));
          void finish();
        },
        ...(deps ? { deps } : {}),
      };
      session.current = await startRecording(options);
    } catch (error) {
      const kind = error instanceof RecorderError ? error.kind : 'failed';
      setState({ ...INITIAL, status: 'error', error: kind });
      return;
    }
    setState((previous) => ({ ...previous, status: 'recording' }));
    frame.current = window.setInterval(() => {
      const current = session.current;
      if (current) {
        setState((previous) => ({
          ...previous,
          elapsed: current.elapsed(),
          level: current.level(),
        }));
      }
    }, 100);
  }, [deps, finish, maxSeconds]);

  const cancel = useCallback((): void => {
    session.current?.cancel();
    session.current = null;
    stopTicking();
    setState(INITIAL);
  }, []);

  useEffect(
    () => () => {
      session.current?.cancel();
      stopTicking();
    },
    [],
  );

  return { ...state, start, stop: finish, cancel };
}
