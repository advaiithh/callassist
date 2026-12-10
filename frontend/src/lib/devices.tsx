/**
 * The device services pages use: microphone, speaker and the offline queue.
 * Real browser APIs by default; tests pass fakes through `DevicesProvider`.
 */
import { createContext, useContext, useMemo, type JSX, type ReactNode } from 'react';

import type { AudioDeps } from './audio';
import { defaultRecordingQueue, type RecordingQueue } from './offlineQueue';
import { browserSpeechOutput, type SpeechOutput } from './speech';

export interface Devices {
  audioDeps: AudioDeps | undefined;
  speechOutput: SpeechOutput;
  recordingQueue: RecordingQueue;
}

const DevicesContext = createContext<Devices | null>(null);

interface DevicesProviderProps {
  children: ReactNode;
  audioDeps?: AudioDeps;
  speechOutput?: SpeechOutput;
  recordingQueue?: RecordingQueue;
}

export function DevicesProvider({
  children,
  audioDeps,
  speechOutput,
  recordingQueue,
}: DevicesProviderProps): JSX.Element {
  const value = useMemo<Devices>(
    () => ({
      audioDeps,
      speechOutput: speechOutput ?? browserSpeechOutput,
      recordingQueue: recordingQueue ?? defaultRecordingQueue(),
    }),
    [audioDeps, speechOutput, recordingQueue],
  );
  return <DevicesContext.Provider value={value}>{children}</DevicesContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components -- hook belongs with its provider
export function useDevices(): Devices {
  const devices = useContext(DevicesContext);
  if (!devices) {
    throw new Error('useDevices must be used inside <DevicesProvider>');
  }
  return devices;
}
