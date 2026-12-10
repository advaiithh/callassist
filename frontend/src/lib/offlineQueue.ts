/**
 * Recordings made while offline wait on the phone and are uploaded when the
 * connection returns. Each is deleted from the phone as soon as it has been
 * transcribed; the server never stores audio either.
 */
import { createStore, del, entries, set } from 'idb-keyval';
import { useSyncExternalStore } from 'react';

export interface QueuedRecording {
  id: string;
  language: string;
  wav: Blob;
  createdAt: number;
}

export interface RecordingQueue {
  add(item: QueuedRecording): Promise<void>;
  /** Oldest first. */
  list(): Promise<QueuedRecording[]>;
  remove(id: string): Promise<void>;
}

const byAge = (a: QueuedRecording, b: QueuedRecording): number => a.createdAt - b.createdAt;

/** The real queue, in IndexedDB. */
export function indexedDbQueue(): RecordingQueue {
  const store = createStore('callassist', 'recordings');
  return {
    add: (item) => set(item.id, item, store),
    list: async () =>
      (await entries<string, QueuedRecording>(store)).map(([, item]) => item).sort(byAge),
    remove: (id) => del(id, store),
  };
}

/** A queue that lives only in memory: for tests, and browsers without IndexedDB. */
export function memoryQueue(): RecordingQueue {
  const items = new Map<string, QueuedRecording>();
  return {
    add: (item) => {
      items.set(item.id, item);
      return Promise.resolve();
    },
    list: () => Promise.resolve([...items.values()].sort(byAge)),
    remove: (id) => {
      items.delete(id);
      return Promise.resolve();
    },
  };
}

export function defaultRecordingQueue(): RecordingQueue {
  return typeof indexedDB === 'undefined' ? memoryQueue() : indexedDbQueue();
}

function subscribeOnline(onChange: () => void): () => void {
  window.addEventListener('online', onChange);
  window.addEventListener('offline', onChange);
  return () => {
    window.removeEventListener('online', onChange);
    window.removeEventListener('offline', onChange);
  };
}

/** Whether the browser thinks it is online; updates on `online`/`offline` events. */
export function useOnline(): boolean {
  return useSyncExternalStore(
    subscribeOnline,
    () => navigator.onLine,
    () => true,
  );
}
