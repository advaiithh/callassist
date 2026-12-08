/**
 * Sign-in for CallAssist.
 *
 * Two interchangeable clients implement `AuthClient`:
 * - **firebase**: real Firebase Authentication (Google, email/password, and
 *   anonymous "draft without an account"). Loaded lazily, so the demo never
 *   downloads the Firebase SDK.
 * - **fake**: an offline demo client whose tokens look like `test:<uid>`. The
 *   backend accepts those only when it runs with `AUTH_MODE=fake` in DEBUG.
 *
 * Fake mode is used whenever no Firebase web config is set, so `make dev`
 * works without any accounts or keys.
 */

export interface AppUser {
  uid: string;
  displayName: string | null;
  email: string | null;
  /** Signed in anonymously: can draft, but the account is lost when signed out. */
  isGuest: boolean;
}

export type AuthMode = 'firebase' | 'fake';

export interface AuthClient {
  readonly mode: AuthMode;
  /** Call `listener` now and on every change; returns an unsubscribe function. */
  subscribe(listener: (user: AppUser | null) => void): () => void;
  /** A fresh ID token for the API, or `null` when signed out. */
  getIdToken(): Promise<string | null>;
  signInWithGoogle(): Promise<void>;
  signInWithEmail(email: string, password: string): Promise<void>;
  registerWithEmail(email: string, password: string): Promise<void>;
  signInAsGuest(): Promise<void>;
  signOut(): Promise<void>;
}

export interface FirebaseWebConfig {
  apiKey: string;
  authDomain: string;
  projectId: string;
}

/** Firebase config from `VITE_FIREBASE_*`, or `null` when it is not set. */
export function readFirebaseConfig(env: ImportMetaEnv = import.meta.env): FirebaseWebConfig | null {
  const apiKey = env.VITE_FIREBASE_API_KEY ?? '';
  const authDomain = env.VITE_FIREBASE_AUTH_DOMAIN ?? '';
  const projectId = env.VITE_FIREBASE_PROJECT_ID ?? '';
  if (!apiKey || !authDomain || !projectId) {
    return null;
  }
  return { apiKey, authDomain, projectId };
}

/** `VITE_AUTH_MODE` if set, otherwise `firebase` when configured and `fake` when not. */
export function resolveAuthMode(env: ImportMetaEnv = import.meta.env): AuthMode {
  if (env.VITE_AUTH_MODE === 'fake' || env.VITE_AUTH_MODE === 'firebase') {
    return env.VITE_AUTH_MODE;
  }
  return readFirebaseConfig(env) ? 'firebase' : 'fake';
}

const DEMO_STORAGE_KEY = 'callassist.demoUser';

/** `localStorage`, or `null` where it is missing or blocked (some private modes throw). */
function browserStorage(): Storage | null {
  try {
    return typeof localStorage === 'undefined' ? null : localStorage;
  } catch {
    return null;
  }
}

function readStoredDemoUser(storage: Storage | null): AppUser | null {
  try {
    const raw = storage?.getItem(DEMO_STORAGE_KEY);
    return raw ? (JSON.parse(raw) as AppUser) : null;
  } catch {
    return null;
  }
}

function slug(value: string): string {
  return (
    value
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-+|-+$/g, '')
      .slice(0, 60) || 'demo'
  );
}

/** Offline demo client. Its tokens only work against a backend in `AUTH_MODE=fake`. */
export function createFakeAuthClient(storage: Storage | null = browserStorage()): AuthClient {
  let user = readStoredDemoUser(storage);
  const listeners = new Set<(user: AppUser | null) => void>();

  const setUser = (next: AppUser | null): void => {
    user = next;
    try {
      if (next) {
        storage?.setItem(DEMO_STORAGE_KEY, JSON.stringify(next));
      } else {
        storage?.removeItem(DEMO_STORAGE_KEY);
      }
    } catch {
      // Private browsing can block storage; the demo still works for this tab.
    }
    listeners.forEach((listener) => {
      listener(user);
    });
  };

  return {
    mode: 'fake',
    subscribe(listener) {
      listeners.add(listener);
      listener(user);
      return () => listeners.delete(listener);
    },
    getIdToken: () => Promise.resolve(user ? `test:${user.uid}` : null),
    signInWithGoogle: () => {
      setUser({ uid: 'demo-user', displayName: 'Demo user', email: null, isGuest: false });
      return Promise.resolve();
    },
    signInWithEmail: (email) => {
      setUser({ uid: `email-${slug(email)}`, displayName: null, email, isGuest: false });
      return Promise.resolve();
    },
    registerWithEmail: (email) => {
      setUser({ uid: `email-${slug(email)}`, displayName: null, email, isGuest: false });
      return Promise.resolve();
    },
    signInAsGuest: () => {
      const id = Math.random().toString(36).slice(2, 10);
      setUser({ uid: `guest-${id}`, displayName: null, email: null, isGuest: true });
      return Promise.resolve();
    },
    signOut: () => {
      setUser(null);
      return Promise.resolve();
    },
  };
}

/** Build the client for the configured mode (lazy-loading Firebase only when needed). */
export async function createAuthClient(env: ImportMetaEnv = import.meta.env): Promise<AuthClient> {
  const config = readFirebaseConfig(env);
  if (resolveAuthMode(env) === 'fake' || !config) {
    return createFakeAuthClient();
  }
  const { createFirebaseAuthClient } = await import('./firebaseAuth');
  return createFirebaseAuthClient(config, env.VITE_FIREBASE_AUTH_EMULATOR_URL);
}
