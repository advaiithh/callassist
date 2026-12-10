import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { createFakeAuthClient, type AuthClient } from '../../src/lib/auth';
import {
  HEALTHY,
  jsonResponse,
  memoryStorage,
  mockApi,
  renderApp,
  sampleCase,
  signedInClient,
} from './helpers';

describe('sign-in page', () => {
  it('signs in to the demo and lands on My cases', async () => {
    mockApi({ 'GET /api/cases/': () => jsonResponse({ cases: [] }) });

    renderApp({ route: '/signin' });

    expect(await screen.findByText(/Demo mode/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Sign in to the demo' }));

    expect(await screen.findByRole('heading', { name: 'My cases' })).toBeInTheDocument();
    expect(await screen.findByText('You have no cases yet.')).toBeInTheDocument();
  });

  it('lets people continue without an account', async () => {
    mockApi({ 'GET /api/cases/': () => jsonResponse({ cases: [] }) });

    renderApp({ route: '/signin' });
    await userEvent.click(
      await screen.findByRole('button', { name: 'Continue without an account' }),
    );

    expect(await screen.findByRole('heading', { name: 'My cases' })).toBeInTheDocument();
  });

  it('signs in and registers with email', async () => {
    mockApi({ 'GET /api/cases/': () => jsonResponse({ cases: [] }) });
    const client = createFakeAuthClient(memoryStorage());

    renderApp({ route: '/signin', client });
    await userEvent.type(await screen.findByLabelText('Email'), 'asha@example.org');
    await userEvent.type(screen.getByLabelText(/Password/), 'secret12');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in with email' }));

    expect(await screen.findByRole('heading', { name: 'My cases' })).toBeInTheDocument();
    await expect(client.getIdToken()).resolves.toBe('test:email-asha-example-org');
  });

  it('creates an account from the same form', async () => {
    mockApi({ 'GET /api/cases/': () => jsonResponse({ cases: [] }) });

    renderApp({ route: '/signin' });
    await userEvent.type(await screen.findByLabelText('Email'), 'new@example.org');
    await userEvent.type(screen.getByLabelText(/Password/), 'secret12');
    await userEvent.click(screen.getByRole('button', { name: 'Create an account' }));

    expect(await screen.findByRole('heading', { name: 'My cases' })).toBeInTheDocument();
  });

  it('explains a failed sign-in', async () => {
    mockApi({});
    const client: AuthClient = {
      ...createFakeAuthClient(memoryStorage()),
      signInWithGoogle: () => Promise.reject(new Error('popup closed')),
    };

    renderApp({ route: '/signin', client });
    await userEvent.click(await screen.findByRole('button', { name: 'Sign in to the demo' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('We could not sign you in');
  });
});

describe('cases page', () => {
  it('sends signed-out visitors to sign in', async () => {
    renderApp({ route: '/cases' });

    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
  });

  it('lists cases with their kind', async () => {
    mockApi({ 'GET /api/cases/': () => jsonResponse({ cases: [sampleCase()] }) });

    renderApp({ route: '/cases', client: await signedInClient() });

    expect(
      await screen.findByRole('heading', { name: 'Road repair spending' }),
    ).toBeInTheDocument();
    expect(screen.getByText(/RTI application · Draft ·/)).toBeInTheDocument();
  });

  it('adds a sample case and refreshes the list', async () => {
    let cases: Record<string, unknown>[] = [];
    const fetchMock = mockApi({
      'GET /api/cases/': () => jsonResponse({ cases }),
      'POST /api/cases/': (init) => {
        const created = sampleCase(JSON.parse(init.body as string) as Record<string, unknown>);
        cases = [created];
        return jsonResponse(created, 201);
      },
    });

    renderApp({ route: '/cases', client: await signedInClient() });
    await screen.findByText('You have no cases yet.');
    await userEvent.click(screen.getByRole('button', { name: 'Add a sample case' }));

    expect(
      await screen.findByRole('heading', { name: 'Sample RTI: road repair spending' }),
    ).toBeInTheDocument();
    const calls = fetchMock.mock.calls as [string, RequestInit | undefined][];
    const post = calls.find(([, init]) => init?.method === 'POST');
    expect(new Headers(post?.[1]?.headers).get('Authorization')).toBe('Bearer test:demo-user');
  });

  it('asks before deleting, and can be cancelled', async () => {
    let cases = [sampleCase()];
    mockApi({
      'GET /api/cases/': () => jsonResponse({ cases }),
      [`DELETE /api/cases/${'c'.repeat(32)}/`]: () => {
        cases = [];
        return new Response(null, { status: 204 });
      },
    });

    renderApp({ route: '/cases', client: await signedInClient() });
    const item = (await screen.findByRole('heading', { name: 'Road repair spending' })).closest(
      'li',
    ) as HTMLElement;

    await userEvent.click(
      within(item).getByRole('button', { name: 'Delete Road repair spending' }),
    );
    await userEvent.click(within(item).getByRole('button', { name: 'No, keep it' }));
    expect(within(item).queryByText('Delete this case for good?')).not.toBeInTheDocument();

    await userEvent.click(
      within(item).getByRole('button', { name: 'Delete Road repair spending' }),
    );
    await userEvent.click(within(item).getByRole('button', { name: 'Yes, delete' }));

    expect(await screen.findByText('You have no cases yet.')).toBeInTheDocument();
  });

  it('says so when cases cannot be loaded or created', async () => {
    mockApi({
      'GET /api/cases/': () => jsonResponse({ detail: 'boom' }, 500),
      'POST /api/cases/': () => jsonResponse({ detail: 'boom' }, 500),
    });

    renderApp({ route: '/cases', client: await signedInClient() });

    expect(await screen.findByText(/could not load your cases/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Add a sample case' }));
    expect(await screen.findByText(/could not create the case/)).toBeInTheDocument();
  });
});

describe('layout', () => {
  it('signs out from the header', async () => {
    mockApi({ 'GET /api/health/': () => jsonResponse(HEALTHY) });
    const client = await signedInClient();

    renderApp({ client });
    await userEvent.click(await screen.findByRole('button', { name: 'Sign out' }));

    await waitFor(async () => {
      await expect(client.getIdToken()).resolves.toBeNull();
    });
    expect(await screen.findByRole('link', { name: 'Sign in' })).toBeInTheDocument();
  });
});
