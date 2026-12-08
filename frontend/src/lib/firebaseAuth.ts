/**
 * Real Firebase Authentication. Loaded only in `firebase` mode (see `auth.ts`),
 * so the offline demo never downloads the SDK.
 */
import { initializeApp } from 'firebase/app';
import {
  connectAuthEmulator,
  createUserWithEmailAndPassword,
  getAuth,
  GoogleAuthProvider,
  onAuthStateChanged,
  signInAnonymously,
  signInWithEmailAndPassword,
  signInWithPopup,
  signOut,
  type User,
} from 'firebase/auth';

import type { AppUser, AuthClient, FirebaseWebConfig } from './auth';

function toAppUser(user: User | null): AppUser | null {
  if (!user) {
    return null;
  }
  return {
    uid: user.uid,
    displayName: user.displayName,
    email: user.email,
    isGuest: user.isAnonymous,
  };
}

export function createFirebaseAuthClient(
  config: FirebaseWebConfig,
  emulatorUrl?: string,
): AuthClient {
  const app = initializeApp(config);
  const auth = getAuth(app);
  if (emulatorUrl) {
    connectAuthEmulator(auth, emulatorUrl, { disableWarnings: true });
  }

  return {
    mode: 'firebase',
    subscribe: (listener) =>
      onAuthStateChanged(auth, (user) => {
        listener(toAppUser(user));
      }),
    getIdToken: async () => (auth.currentUser ? auth.currentUser.getIdToken() : null),
    signInWithGoogle: async () => {
      await signInWithPopup(auth, new GoogleAuthProvider());
    },
    signInWithEmail: async (email, password) => {
      await signInWithEmailAndPassword(auth, email, password);
    },
    registerWithEmail: async (email, password) => {
      await createUserWithEmailAndPassword(auth, email, password);
    },
    signInAsGuest: async () => {
      await signInAnonymously(auth);
    },
    signOut: () => signOut(auth),
  };
}
