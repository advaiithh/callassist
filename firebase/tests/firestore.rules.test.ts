/**
 * Firestore security rules tests (run against the emulator by `npm test`).
 *
 * The API (Admin SDK) is the only writer, so browsers must never write. A
 * signed-in user may read only documents under their own `users/{uid}`.
 */
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

import {
  assertFails,
  assertSucceeds,
  initializeTestEnvironment,
  type RulesTestEnvironment,
} from '@firebase/rules-unit-testing';
import { deleteDoc, doc, getDoc, getDocs, collection, setDoc } from 'firebase/firestore';
import { afterAll, beforeAll, beforeEach, describe, it } from 'vitest';

const RULES_PATH = fileURLToPath(new URL('../firestore.rules', import.meta.url));

let env: RulesTestEnvironment;

beforeAll(async () => {
  env = await initializeTestEnvironment({
    projectId: 'demo-callassist',
    firestore: { rules: readFileSync(RULES_PATH, 'utf8') },
  });
});

afterAll(async () => {
  await env.cleanup();
});

beforeEach(async () => {
  await env.clearFirestore();
  await env.withSecurityRulesDisabled(async (context) => {
    const db = context.firestore();
    await setDoc(doc(db, 'users/alice/cases/c1'), { title: 'Pension stopped' });
    await setDoc(doc(db, 'users/alice/personal/p1'), { full_name: 'Alice' });
    await setDoc(doc(db, 'users/alice/consents/k1'), { version: 'v1' });
    await setDoc(doc(db, 'config/app'), { flag: true });
  });
});

describe('owner reads', () => {
  it.each(['users/alice/cases/c1', 'users/alice/personal/p1', 'users/alice/consents/k1'])(
    'lets alice read her own %s',
    async (path) => {
      const db = env.authenticatedContext('alice').firestore();
      await assertSucceeds(getDoc(doc(db, path)));
    },
  );

  it('lets alice list her own cases', async () => {
    const db = env.authenticatedContext('alice').firestore();
    await assertSucceeds(getDocs(collection(db, 'users/alice/cases')));
  });
});

describe('everyone else is denied', () => {
  it.each(['users/alice/cases/c1', 'users/alice/personal/p1', 'users/alice/consents/k1'])(
    'stops bob reading alice’s %s',
    async (path) => {
      const db = env.authenticatedContext('bob').firestore();
      await assertFails(getDoc(doc(db, path)));
    },
  );

  it('stops signed-out visitors reading anything', async () => {
    const db = env.unauthenticatedContext().firestore();
    await assertFails(getDoc(doc(db, 'users/alice/cases/c1')));
  });

  it('stops anyone reading documents outside users/', async () => {
    const db = env.authenticatedContext('alice').firestore();
    await assertFails(getDoc(doc(db, 'config/app')));
  });
});

describe('browsers never write', () => {
  it('stops alice creating a case directly', async () => {
    const db = env.authenticatedContext('alice').firestore();
    await assertFails(setDoc(doc(db, 'users/alice/cases/c2'), { title: 'x' }));
  });

  it('stops alice editing her own deadlines by hand', async () => {
    const db = env.authenticatedContext('alice').firestore();
    await assertFails(
      setDoc(doc(db, 'users/alice/cases/c1'), { deadlines: { reply_due: '2099-01-01' } }),
    );
  });

  it('stops alice deleting documents directly', async () => {
    const db = env.authenticatedContext('alice').firestore();
    await assertFails(deleteDoc(doc(db, 'users/alice/personal/p1')));
  });

  it('stops bob writing into alice’s space', async () => {
    const db = env.authenticatedContext('bob').firestore();
    await assertFails(setDoc(doc(db, 'users/alice/cases/evil'), { title: 'x' }));
  });
});
