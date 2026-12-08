import { beforeEach, describe, expect, it, vi } from 'vitest';

const sdk = vi.hoisted(() => {
  const currentUser = { getIdToken: vi.fn(() => Promise.resolve('real-token')) };
  const auth: { currentUser: typeof currentUser | null } = { currentUser };
  return {
    auth,
    currentUser,
    initializeApp: vi.fn(() => ({ name: 'app' })),
    getAuth: vi.fn(),
    connectAuthEmulator: vi.fn(),
    onAuthStateChanged: vi.fn(),
    signInWithPopup: vi.fn(() => Promise.resolve()),
    signInWithEmailAndPassword: vi.fn(() => Promise.resolve()),
    createUserWithEmailAndPassword: vi.fn(() => Promise.resolve()),
    signInAnonymously: vi.fn(() => Promise.resolve()),
    signOut: vi.fn(() => Promise.resolve()),
    GoogleAuthProvider: vi.fn(),
  };
});

vi.mock('firebase/app', () => ({ initializeApp: sdk.initializeApp }));
vi.mock('firebase/auth', () => ({
  getAuth: sdk.getAuth,
  connectAuthEmulator: sdk.connectAuthEmulator,
  onAuthStateChanged: sdk.onAuthStateChanged,
  signInWithPopup: sdk.signInWithPopup,
  signInWithEmailAndPassword: sdk.signInWithEmailAndPassword,
  createUserWithEmailAndPassword: sdk.createUserWithEmailAndPassword,
  signInAnonymously: sdk.signInAnonymously,
  signOut: sdk.signOut,
  GoogleAuthProvider: sdk.GoogleAuthProvider,
}));

const { createFirebaseAuthClient } = await import('../../src/lib/firebaseAuth');
const { createAuthClient } = await import('../../src/lib/auth');

const CONFIG = { apiKey: 'k', authDomain: 'd.firebaseapp.com', projectId: 'p' };

beforeEach(() => {
  sdk.getAuth.mockReturnValue(sdk.auth);
  sdk.auth.currentUser = sdk.currentUser;
});

describe('createFirebaseAuthClient', () => {
  it('initialises Firebase with the web config', () => {
    const client = createFirebaseAuthClient(CONFIG);

    expect(client.mode).toBe('firebase');
    expect(sdk.initializeApp).toHaveBeenCalledWith(CONFIG);
    expect(sdk.connectAuthEmulator).not.toHaveBeenCalled();
  });

  it('connects to the Auth emulator when asked', () => {
    createFirebaseAuthClient(CONFIG, 'http://127.0.0.1:9099');

    expect(sdk.connectAuthEmulator).toHaveBeenCalledWith(sdk.auth, 'http://127.0.0.1:9099', {
      disableWarnings: true,
    });
  });

  it('maps Firebase users to app users', () => {
    sdk.onAuthStateChanged.mockImplementation((_auth: unknown, callback: (u: unknown) => void) => {
      callback({ uid: 'u1', displayName: 'Asha', email: 'a@b.c', isAnonymous: false });
      callback(null);
      return () => undefined;
    });
    const listener = vi.fn();

    createFirebaseAuthClient(CONFIG).subscribe(listener);

    expect(listener).toHaveBeenNthCalledWith(1, {
      uid: 'u1',
      displayName: 'Asha',
      email: 'a@b.c',
      isGuest: false,
    });
    expect(listener).toHaveBeenNthCalledWith(2, null);
  });

  it('returns the current user ID token, or null when signed out', async () => {
    const client = createFirebaseAuthClient(CONFIG);

    await expect(client.getIdToken()).resolves.toBe('real-token');

    sdk.auth.currentUser = null;
    await expect(client.getIdToken()).resolves.toBeNull();
  });

  it('delegates every sign-in method to the SDK', async () => {
    const client = createFirebaseAuthClient(CONFIG);

    await client.signInWithGoogle();
    await client.signInWithEmail('a@b.c', 'secret1');
    await client.registerWithEmail('a@b.c', 'secret1');
    await client.signInAsGuest();
    await client.signOut();

    expect(sdk.signInWithPopup).toHaveBeenCalledOnce();
    expect(sdk.signInWithEmailAndPassword).toHaveBeenCalledWith(sdk.auth, 'a@b.c', 'secret1');
    expect(sdk.createUserWithEmailAndPassword).toHaveBeenCalledWith(sdk.auth, 'a@b.c', 'secret1');
    expect(sdk.signInAnonymously).toHaveBeenCalledWith(sdk.auth);
    expect(sdk.signOut).toHaveBeenCalledWith(sdk.auth);
  });
});

describe('createAuthClient in firebase mode', () => {
  it('lazily loads the Firebase client', async () => {
    const env = {
      VITE_FIREBASE_API_KEY: 'k',
      VITE_FIREBASE_AUTH_DOMAIN: 'd.firebaseapp.com',
      VITE_FIREBASE_PROJECT_ID: 'p',
    } as unknown as ImportMetaEnv;

    await expect(createAuthClient(env)).resolves.toMatchObject({ mode: 'firebase' });
  });
});
