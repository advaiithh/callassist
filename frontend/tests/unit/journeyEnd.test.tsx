import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { setUiLanguage } from '../../src/i18n';
import { loadFlow } from '../../src/lib/flowState';
import { analysis, drafts, flowAt, PERSONAL_ID, SESSION_ID } from './flowFixtures';
import {
  fakeSpeech,
  jsonResponse,
  memoryStorage,
  mockApi,
  renderApp,
  sampleCase,
  signedInClient,
} from './helpers';

const PERSONAL_RECORD = {
  id: PERSONAL_ID,
  full_name: 'Ravi Kumar',
  address: '12 Station Road, Pune',
  pin_code: '411001',
  phone: null,
  email: null,
  is_bpl: false,
  bpl_card_number: null,
  updated_at: '2026-12-09T08:00:00.000000Z',
};

const json = (init: RequestInit): Record<string, unknown> =>
  JSON.parse(init.body as string) as Record<string, unknown>;

afterEach(async () => {
  await act(() => setUiLanguage('en'));
});

describe('details page', () => {
  it('checks the form before saving', async () => {
    const fetchMock = mockApi({});

    renderApp({ route: '/details', flow: flowAt('details'), client: await signedInClient() });
    await userEvent.type(await screen.findByLabelText('PIN code (optional)'), '011001');
    await userEvent.type(screen.getByLabelText('Mobile number (optional)'), '12345');
    await userEvent.type(screen.getByLabelText('Email (optional)'), 'not-an-email');
    await userEvent.click(screen.getByRole('button', { name: 'Save and make my letter' }));

    expect(screen.getByText('Please enter your name.')).toBeVisible();
    expect(screen.getByText('Please enter your address.')).toBeVisible();
    expect(screen.getByText(/A PIN code has 6 digits/)).toBeVisible();
    expect(screen.getByText(/10-digit Indian mobile/)).toBeVisible();
    expect(screen.getByText('Enter a valid email address.')).toBeVisible();
    expect(screen.getByLabelText('Full name')).toHaveFocus();
    expect(screen.getByLabelText('Full name')).toHaveAttribute('aria-invalid', 'true');
    const posts = (fetchMock.mock.calls as [string, RequestInit][]).filter(
      ([, init]) => init.method === 'POST',
    );
    expect(posts).toEqual([]);
  });

  it('saves the details apart from the AI, then makes the letter', async () => {
    const calls: [string, Record<string, unknown>][] = [];
    mockApi({
      'POST /api/me/personal/': (init) => {
        calls.push(['personal', json(init)]);
        return jsonResponse(PERSONAL_RECORD, 201);
      },
      'POST /api/draft/': (init) => {
        calls.push(['draft', json(init)]);
        return jsonResponse(drafts({ language: 'en' }));
      },
    });
    const storage = memoryStorage();

    renderApp({
      route: '/details',
      flow: flowAt('details'),
      client: await signedInClient(),
      flowStorage: storage,
    });
    expect(await screen.findByText(/Not shared with AI/)).toBeVisible();
    expect(screen.getByLabelText('Email (optional)')).toHaveAccessibleDescription(
      /Deadline reminders are emailed here/,
    );
    await userEvent.type(screen.getByLabelText('Full name'), 'Ravi Kumar');
    await userEvent.type(screen.getByLabelText('Full postal address'), '12 Station Road, Pune');
    await userEvent.type(screen.getByLabelText('PIN code (optional)'), '411001');
    await userEvent.type(screen.getByLabelText('Mobile number (optional)'), '9876543210');
    await userEvent.click(screen.getByRole('checkbox', { name: /below-poverty-line/ }));
    await userEvent.click(screen.getByRole('button', { name: 'Save and make my letter' }));

    expect(await screen.findByRole('heading', { name: 'Check your letter' })).toBeVisible();
    expect(calls).toEqual([
      [
        'personal',
        {
          full_name: 'Ravi Kumar',
          address: '12 Station Road, Pune',
          pin_code: '411001',
          phone: '9876543210',
          email: null,
          is_bpl: true,
        },
      ],
      ['draft', { session_id: SESSION_ID, personal_ref: PERSONAL_ID }],
    ]);
    expect(loadFlow(storage).personalRef).toBe(PERSONAL_ID);
  });

  it('fills the form from saved details and replaces them', async () => {
    let method = '';
    mockApi({
      [`GET /api/me/personal/${PERSONAL_ID}/`]: () => jsonResponse(PERSONAL_RECORD),
      [`PUT /api/me/personal/${PERSONAL_ID}/`]: (init) => {
        method = init.method ?? '';
        return jsonResponse(PERSONAL_RECORD);
      },
      'POST /api/draft/': () => jsonResponse(drafts({ language: 'en' })),
    });

    renderApp({
      route: '/details',
      flow: { ...flowAt('details'), personalRef: PERSONAL_ID },
      client: await signedInClient(),
    });

    expect(await screen.findByDisplayValue('Ravi Kumar')).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: 'Save and make my letter' }));
    expect(await screen.findByRole('heading', { name: 'Check your letter' })).toBeVisible();
    expect(method).toBe('PUT');
  });

  it('creates new details when the saved ones were deleted', async () => {
    let created = false;
    mockApi({
      [`GET /api/me/personal/${PERSONAL_ID}/`]: () => jsonResponse(PERSONAL_RECORD),
      [`PUT /api/me/personal/${PERSONAL_ID}/`]: () => jsonResponse({ detail: 'gone' }, 404),
      'POST /api/me/personal/': () => {
        created = true;
        return jsonResponse(PERSONAL_RECORD, 201);
      },
      'POST /api/draft/': () => jsonResponse(drafts({ language: 'en' })),
    });

    renderApp({
      route: '/details',
      flow: { ...flowAt('details'), personalRef: PERSONAL_ID },
      client: await signedInClient(),
    });
    await screen.findByDisplayValue('Ravi Kumar');
    await userEvent.click(screen.getByRole('button', { name: 'Save and make my letter' }));

    expect(await screen.findByRole('heading', { name: 'Check your letter' })).toBeVisible();
    expect(created).toBe(true);
  });

  it('can skip the details, and explains failures', async () => {
    let draftStatus = 500;
    mockApi({
      'POST /api/me/personal/': () => jsonResponse({ detail: 'bad' }, 400),
      'POST /api/draft/': () =>
        draftStatus === 200
          ? jsonResponse(drafts({ language: 'en' }))
          : jsonResponse({ detail: 'x' }, draftStatus),
    });

    renderApp({ route: '/details', flow: flowAt('details'), client: await signedInClient() });
    await userEvent.type(await screen.findByLabelText('Full name'), 'Ravi');
    await userEvent.type(screen.getByLabelText('Full postal address'), 'Pune');
    await userEvent.click(screen.getByRole('button', { name: 'Save and make my letter' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('could not save your details');

    await userEvent.click(screen.getByRole('button', { name: 'Skip for now' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('could not make your letter');

    draftStatus = 200;
    await userEvent.click(screen.getByRole('button', { name: 'Skip for now' }));
    expect(await screen.findByRole('heading', { name: 'Check your letter' })).toBeVisible();
  });
});

describe('review page', () => {
  it('edits points, picks an authority and rebuilds the letter', async () => {
    const bodies: Record<string, unknown>[] = [];
    mockApi({
      'POST /api/draft/': (init) => {
        bodies.push(json(init));
        const updated = drafts({ language: 'en', authority: 'Department of Financial Services' });
        const first = updated.drafts[0];
        if (first) {
          first.items = ['No pension since March 2026.', 'Arrears are also due.'];
          first.english_full = 'Updated letter';
        }
        return jsonResponse(updated);
      },
    });
    const speech = fakeSpeech();

    renderApp({ route: '/review', flow: flowAt('review'), client: await signedInClient(), speech });
    expect(await screen.findByRole('heading', { name: 'Check your letter' })).toBeVisible();
    expect(screen.getByText('86% match', { exact: false })).toBeVisible();
    expect(screen.getByText(/right authority and portal/)).toBeVisible();
    const update = screen.getByRole('button', { name: 'Update the letter' });
    expect(update).toBeDisabled();

    await userEvent.click(screen.getByRole('radio', { name: /Department of Financial Services/ }));
    await userEvent.click(screen.getByRole('button', { name: 'Remove point 2' }));
    await userEvent.click(screen.getByRole('button', { name: 'Add a point' }));
    await userEvent.type(screen.getByLabelText('Point 2'), 'Arrears are also due.');
    await userEvent.clear(screen.getByLabelText('Subject'));
    await userEvent.type(screen.getByLabelText('Subject'), 'Pension and arrears');
    await userEvent.type(screen.getByLabelText('What you want done'), ' Pay the arrears.');
    await userEvent.click(update);

    await waitFor(() => {
      expect(bodies).toHaveLength(1);
    });
    expect(bodies[0]).toEqual({
      session_id: SESSION_ID,
      authority: 'Department of Financial Services',
      personal_ref: PERSONAL_ID,
      edits: [
        {
          items: ['No pension since March 2026.', 'Arrears are also due.'],
          subject: 'Pension and arrears',
          relief: 'Restore the pension. Pay the arrears.',
        },
      ],
    });
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Update the letter' })).toBeDisabled();
    });

    await userEvent.click(screen.getByText('Your letter'));
    await userEvent.click(screen.getByRole('button', { name: 'Listen' }));
    await waitFor(() => {
      expect(speech.spoken).toHaveLength(1);
    });
  });

  it('saves pending edits before moving on, and moves straight on without edits', async () => {
    let calls = 0;
    mockApi({
      'POST /api/draft/': () => {
        calls += 1;
        return jsonResponse(drafts({ language: 'en' }));
      },
    });

    renderApp({ route: '/review', flow: flowAt('review'), client: await signedInClient() });
    await userEvent.type(await screen.findByLabelText('Point 1'), ' Since March.');
    await userEvent.click(screen.getByRole('button', { name: 'It looks right, continue' }));

    expect(await screen.findByRole('heading', { name: 'File it yourself' })).toBeVisible();
    expect(calls).toBe(1);
  });

  it('explains a failed update and stays put', async () => {
    mockApi({ 'POST /api/draft/': () => jsonResponse({ detail: 'x' }, 503) });

    renderApp({ route: '/review', flow: flowAt('review'), client: await signedInClient() });
    await userEvent.type(await screen.findByLabelText('Point 1'), '!');
    await userEvent.click(screen.getByRole('button', { name: 'It looks right, continue' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('could not update the letter');
    expect(screen.getByRole('heading', { name: 'Check your letter' })).toBeVisible();
  });

  it('labels each draft of a split RTI', async () => {
    const two = drafts({ language: 'en' });
    const [first] = two.drafts;
    if (first) {
      two.drafts = [
        { ...first, kind: 'rti_application', title: 'Road repairs' },
        { ...first, kind: 'rti_application', title: 'Ration cards' },
      ];
    }

    renderApp({
      route: '/review',
      flow: { ...flowAt('review'), drafts: two },
      client: await signedInClient(),
    });

    expect(await screen.findByText('Letter 1 of 2')).toBeVisible();
    expect(screen.getByText('Letter 2 of 2')).toBeVisible();
    expect(screen.queryByLabelText('Subject')).not.toBeInTheDocument();
  });
});

describe('output page', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('copies the portal text, links the portal, prints, and saves the case', async () => {
    const created: Record<string, unknown>[] = [];
    mockApi({
      'POST /api/cases/': (init) => {
        const body = json(init);
        created.push(body);
        return jsonResponse(sampleCase({ ...body, id: 'd'.repeat(32) }), 201);
      },
    });
    const writeText = vi.fn(() => Promise.resolve());
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true });
    const print = vi.spyOn(window, 'print').mockImplementation(() => undefined);
    const storage = memoryStorage();

    renderApp({
      route: '/output',
      flow: flowAt('output', 'hi'),
      client: await signedInClient(),
      flowStorage: storage,
    });

    expect(await screen.findByRole('heading', { name: 'इसे स्वयं दर्ज करें' })).toBeVisible();
    await act(() => setUiLanguage('en'));
    expect(await screen.findByRole('heading', { name: 'File it yourself' })).toBeVisible();
    expect(screen.getByText(/drafting aid, not legal advice/, { selector: 'p' })).toBeVisible();
    expect(screen.getByText('52 of 3,000 characters')).toBeVisible();
    expect(screen.getByText(/विषय: पारिवारिक पेंशन बंद/)).toHaveAttribute('lang', 'hi');

    await userEvent.click(screen.getByRole('button', { name: 'Copy text' }));
    expect(writeText).toHaveBeenCalledWith(drafts().drafts[0]?.english_portal);
    expect(await screen.findByRole('button', { name: '✓ Copied' })).toBeVisible();
    expect(screen.getByRole('link', { name: /Open the official portal/ })).toHaveAttribute(
      'href',
      'https://pgportal.gov.in',
    );
    await userEvent.click(screen.getByRole('button', { name: 'Print or save as PDF' }));
    expect(print).toHaveBeenCalled();

    await userEvent.click(screen.getByRole('button', { name: 'Save to My cases' }));
    expect(await screen.findByRole('link', { name: /Saved. Track it in My cases./ })).toBeVisible();
    expect(created[0]).toEqual(
      expect.objectContaining({
        kind: 'grievance',
        language: 'hi',
        authority: "Department of Pension and Pensioners' Welfare",
        government_level: 'central',
        personal_ref: PERSONAL_ID,
      }),
    );
    expect(loadFlow(storage).savedCaseIds).toEqual(['d'.repeat(32)]);
  });

  it('explains copy and save failures, and can start a new problem', async () => {
    mockApi({
      'POST /api/cases/': () => jsonResponse({ detail: 'x' }, 500),
      'GET /api/languages/': () => jsonResponse({ languages: [] }),
    });
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: () => Promise.reject(new Error('denied')) },
      configurable: true,
    });
    const flow = { ...flowAt('output'), analysis: analysis() };
    const big = drafts({ language: 'en' });
    const [first] = big.drafts;
    if (first) {
      big.drafts = [{ ...first, needs_pdf_attachment: true, portal_length: 3000 }];
    }

    renderApp({ route: '/output', flow: { ...flow, drafts: big }, client: await signedInClient() });
    expect(await screen.findByText(/too small for the whole letter/)).toBeVisible();
    expect(screen.queryByText('In your language')).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Copy text' }));
    expect(await screen.findByText(/Copy did not work/)).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: 'Save to My cases' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('could not save the case');

    await userEvent.click(screen.getByRole('button', { name: 'Start a new problem' }));
    expect(await screen.findByRole('heading', { name: 'Tell us your problem' })).toBeVisible();
  });
});

const TRACKED = {
  status: 'RTI_FILED',
  filed_on: '2026-12-01',
  registration_no: 'DOPAT/R/2026/1',
  deadlines: { reply_due: '2026-12-31', first_appeal_last_day: '2027-01-30' },
  deadline_details: [
    {
      key: 'reply_due',
      due: '2026-12-31',
      actor: 'authority',
      rule: 'The PIO must reply within 30 days.',
      section: 'Right to Information Act, 2005, Section 7(1)',
      verified: true,
      days_left: 21,
    },
    {
      key: 'mystery_date',
      due: '2027-01-30',
      actor: 'citizen',
      rule: 'Something new.',
      section: 'Somewhere',
      verified: false,
      days_left: 51,
    },
  ],
  next_steps: [
    {
      action: 'file_first_appeal',
      rule: 'If the reply is late, file a first appeal.',
      earliest: '2026-12-31',
      last_day: '2027-01-30',
      verified: true,
      missed: false,
      days_left: 51,
    },
  ],
  allowed_actions: [
    'file_first_appeal',
    'mark_resolved',
    'close',
    'record_transfer',
    'record_reply',
  ],
};

describe('cases dashboard', () => {
  it('shows the ladder, the next step with a countdown, and the dates', async () => {
    mockApi({ 'GET /api/cases/': () => jsonResponse({ cases: [sampleCase(TRACKED)] }) });

    renderApp({ route: '/cases', client: await signedInClient() });

    const card = (await screen.findByRole('heading', { name: 'Road repair spending' })).closest(
      'li',
    ) as HTMLElement;
    const ladder = within(card).getByRole('list');
    expect(
      within(ladder)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual([
      '✓Draft(Done)',
      '●RTI filed(Now)',
      '○First appeal filed(Later)',
      '○Second appeal filed(Later)',
      '○Finished(Later)',
    ]);
    expect(within(ladder).getByText('RTI filed').closest('li')).toHaveAttribute(
      'aria-current',
      'step',
    );
    expect(within(card).getByText('File a first appeal')).toBeVisible();
    expect(within(card).getByText('Last day: 30 Jan 2027')).toBeVisible();
    expect(within(card).getByText('Not before 31 Dec 2026')).toBeVisible();
    expect(within(card).getByText('51 days left')).toBeVisible();
    await userEvent.click(within(card).getByText('Dates to remember'));
    expect(within(card).getByText('RTI reply due')).toBeVisible();
    expect(within(card).getByText('mystery_date')).toBeVisible();
    expect(within(card).getByText(/Time limit not confirmed/)).toBeVisible();
  });

  it.each([
    [{ days_left: 0, missed: false }, 'Today is the last day'],
    [{ days_left: -3, missed: true }, 'Missed by 3 days'],
    [{ days_left: -1, missed: true }, 'Missed by 1 day'],
    [{ days_left: null, last_day: null, verified: false }, 'Time limit not confirmed'],
  ])('says plainly where a step stands (%o)', async (step, text) => {
    const nextStep = { ...TRACKED.next_steps[0], ...step };
    mockApi({
      'GET /api/cases/': () =>
        jsonResponse({ cases: [sampleCase({ ...TRACKED, next_steps: [nextStep] })] }),
    });

    renderApp({ route: '/cases', client: await signedInClient() });

    expect((await screen.findAllByText(new RegExp(text)))[0]).toBeVisible();
  });

  it('records what happened and shows the new stage', async () => {
    let current = sampleCase(TRACKED);
    let posted: Record<string, unknown> | null = null;
    mockApi({
      'GET /api/cases/': () => jsonResponse({ cases: [current] }),
      [`POST /api/cases/${'c'.repeat(32)}/events/`]: (init) => {
        posted = json(init);
        current = sampleCase({
          ...TRACKED,
          status: 'FIRST_APPEAL_FILED',
          kind: 'first_appeal',
          next_steps: [],
          allowed_actions: ['mark_resolved', 'close', 'record_faa_order'],
        });
        return jsonResponse(current, 201);
      },
    });

    renderApp({ route: '/cases', client: await signedInClient() });
    await userEvent.click(await screen.findByText('Record what happened'));
    expect(screen.getByLabelText('What happened')).toHaveValue('file_first_appeal');
    await userEvent.clear(screen.getByLabelText('On which day'));
    await userEvent.type(screen.getByLabelText('On which day'), '2026-12-05');
    await userEvent.type(screen.getByLabelText('Registration number (optional)'), 'FA/1');
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));

    expect(await screen.findByText(/First appeal filed ·/)).toBeVisible();
    expect(posted).toEqual({
      action: 'file_first_appeal',
      on: '2026-12-05',
      registration_no: 'FA/1',
    });
    expect(screen.getByText('Nothing more to do on this case.')).toBeVisible();
  });

  it('explains a refused event', async () => {
    mockApi({
      'GET /api/cases/': () => jsonResponse({ cases: [sampleCase(TRACKED)] }),
      [`POST /api/cases/${'c'.repeat(32)}/events/`]: () =>
        jsonResponse({ detail: 'That date is in the future.' }, 400),
    });

    renderApp({ route: '/cases', client: await signedInClient() });
    await userEvent.click(await screen.findByText('Record what happened'));
    await userEvent.selectOptions(screen.getByLabelText('What happened'), 'record_reply');
    expect(screen.queryByLabelText(/Registration number/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('could not save that');
  });

  it('deletes all of the user’s data after a clear warning, then signs out', async () => {
    let deleted = false;
    mockApi({
      'GET /api/cases/': () => jsonResponse({ cases: [] }),
      'DELETE /api/me/': () => {
        deleted = true;
        return new Response(null, { status: 204 });
      },
    });
    const client = await signedInClient();

    renderApp({ route: '/cases', client });
    await userEvent.click(await screen.findByRole('button', { name: 'Delete all my data' }));
    expect(screen.getByText(/cannot be undone/)).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: 'No, keep it' }));
    await userEvent.click(screen.getByRole('button', { name: 'Delete all my data' }));
    await userEvent.click(screen.getByRole('button', { name: 'Yes, delete everything' }));

    expect(await screen.findByRole('heading', { name: 'Choose your language' })).toBeVisible();
    expect(deleted).toBe(true);
    await expect(client.getIdToken()).resolves.toBeNull();
  });

  it('explains a failed deletion', async () => {
    mockApi({
      'GET /api/cases/': () => jsonResponse({ cases: [] }),
      'DELETE /api/me/': () => jsonResponse({ detail: 'x' }, 500),
    });

    renderApp({ route: '/cases', client: await signedInClient() });
    await userEvent.click(await screen.findByRole('button', { name: 'Delete all my data' }));
    await userEvent.click(screen.getByRole('button', { name: 'Yes, delete everything' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('could not delete your data');
  });
});
