import { describe, expect, it, vi } from 'vitest';

import {
  createAuthClient,
  createFakeAuthClient,
  readFirebaseConfig,
  resolveAuthMode,
  type AppUser,
} from '../../src/lib/auth';
import { memoryStorage } from './helpers';

const CONFIG = {
  VITE_FIREBASE_API_KEY: 'key',
  VITE_FIREBASE_AUTH_DOMAIN: 'callassist.firebaseapp.com',
  VITE_FIREBASE_PROJECT_ID: 'callassist',
} as unknown as ImportMetaEnv;

const EMPTY = {} as unknown as ImportMetaEnv;

describe('configuration', () => {
  it('reads a complete Firebase config', () => {
    expect(readFirebaseConfig(CONFIG)).toEqual({
      apiKey: 'key',
      authDomain: 'callassist.firebaseapp.com',
      projectId: 'callassist',
    });
  });

  it('treats a partial config as missing', () => {
    expect(readFirebaseConfig({ VITE_FIREBASE_API_KEY: 'key' } as unknown as ImportMetaEnv)).toBe(
      null,
    );
  });

  it.each([
    ['firebase when configured', CONFIG, 'firebase'],
    ['fake without a config', EMPTY, 'fake'],
    ['an explicit fake override', { ...CONFIG, VITE_AUTH_MODE: 'fake' }, 'fake'],
    ['an explicit firebase override', { VITE_AUTH_MODE: 'firebase' }, 'firebase'],
    ['firebase despite a junk override', { ...CONFIG, VITE_AUTH_MODE: 'junk' }, 'firebase'],
  ])('resolves %s', (_label, env, expected) => {
    expect(resolveAuthMode(env as unknown as ImportMetaEnv)).toBe(expected);
  });
});

describe('fake auth client', () => {
  it('starts signed out and has no token', async () => {
    const client = createFakeAuthClient(memoryStorage());
    const seen: (AppUser | null)[] = [];

    client.subscribe((user) => seen.push(user));

    expect(seen).toEqual([null]);
    await expect(client.getIdToken()).resolves.toBeNull();
  });

  it('signs in as the demo user with a test token', async () => {
    const client = createFakeAuthClient(memoryStorage());
    const seen: (AppUser | null)[] = [];
    client.subscribe((user) => seen.push(user));

    await client.signInWithGoogle();

    expect(seen.at(-1)).toMatchObject({ uid: 'demo-user', isGuest: false });
    await expect(client.getIdToken()).resolves.toBe('test:demo-user');
  });

  it('derives a safe uid from an email address', async () => {
    const client = createFakeAuthClient(memoryStorage());

    await client.signInWithEmail('Asha.Devi@Example.org', 'secret1');
    await expect(client.getIdToken()).resolves.toBe('test:email-asha-devi-example-org');

    await client.registerWithEmail('!!!', 'secret1');
    await expect(client.getIdToken()).resolves.toBe('test:email-demo');
  });

  it('marks guest sessions', async () => {
    const client = createFakeAuthClient(memoryStorage());
    let latest: AppUser | null = null;
    client.subscribe((user) => {
      latest = user;
    });

    await client.signInAsGuest();

    expect(latest).toMatchObject({ isGuest: true });
    await expect(client.getIdToken()).resolves.toMatch(/^test:guest-[a-z0-9]+$/);
  });

  it('remembers the demo user across reloads and forgets it on sign-out', async () => {
    const storage = memoryStorage();
    await createFakeAuthClient(storage).signInWithGoogle();

    const reloaded = createFakeAuthClient(storage);
    await expect(reloaded.getIdToken()).resolves.toBe('test:demo-user');

    await reloaded.signOut();
    await expect(createFakeAuthClient(storage).getIdToken()).resolves.toBeNull();
  });

  it('stops notifying after unsubscribe', async () => {
    const client = createFakeAuthClient(memoryStorage());
    const listener = vi.fn();
    const unsubscribe = client.subscribe(listener);

    unsubscribe();
    await client.signInWithGoogle();

    expect(listener).toHaveBeenCalledTimes(1);
  });

  it('survives storage that throws (private browsing)', async () => {
    const broken = memoryStorage();
    broken.getItem = () => {
      throw new Error('blocked');
    };
    broken.setItem = () => {
      throw new Error('blocked');
    };

    const client = createFakeAuthClient(broken);
    await client.signInWithGoogle();

    await expect(client.getIdToken()).resolves.toBe('test:demo-user');
  });

  it('works with no storage at all', async () => {
    const client = createFakeAuthClient(null);
    await client.signInWithGoogle();
    await client.signOut();

    await expect(client.getIdToken()).resolves.toBeNull();
  });
});

describe('createAuthClient', () => {
  it('builds the fake client when Firebase is not configured', async () => {
    await expect(createAuthClient(EMPTY)).resolves.toMatchObject({ mode: 'fake' });
  });

  it('builds the fake client when fake mode is forced', async () => {
    const env = { ...CONFIG, VITE_AUTH_MODE: 'fake' } as unknown as ImportMetaEnv;

    await expect(createAuthClient(env)).resolves.toMatchObject({ mode: 'fake' });
  });
});
