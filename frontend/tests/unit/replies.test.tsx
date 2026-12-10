import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { documentFor } from '../../src/lib/replies';
import { drafts } from './flowFixtures';
import { jsonResponse, mockApi, renderApp, sampleCase, signedInClient } from './helpers';

const CASE_ID = 'c'.repeat(32);
const DRAFT = drafts({ language: 'en' }).drafts[0];

const filedGrievance = (overrides: Record<string, unknown> = {}) =>
  sampleCase({
    kind: 'grievance',
    title: 'Pension stopped',
    status: 'GRIEVANCE_FILED',
    filed_on: '2026-11-01',
    deadlines: { resolution_due: '2026-11-22' },
    deadline_details: [
      {
        key: 'resolution_due',
        due: '2026-11-22',
        actor: 'authority',
        rule: 'Resolve within 21 days.',
        section: 'CPGRAMS guidelines',
        verified: true,
        days_left: -18,
      },
    ],
    next_steps: [
      {
        action: 'record_closure',
        rule: 'When the grievance is closed, check the reply.',
        earliest: null,
        last_day: null,
        verified: true,
        missed: false,
        days_left: null,
      },
    ],
    allowed_actions: ['record_closure', 'mark_resolved', 'close'],
    events: [
      { at: '2026-11-01T00:00:00.000000Z', action: 'file_grievance', detail: '', on: '2026-11-01' },
    ],
    ...overrides,
  });

function closureResult(overrides: Record<string, unknown> = {}) {
  return {
    verdict: 'transferred',
    explanation: 'The grievance was forwarded elsewhere instead of being resolved.',
    addresses_points: [
      { point: 'The pension stopped.', addressed: false, quote: '' },
      { point: 'Arrears are unpaid.', addressed: true, quote: 'paid' },
    ],
    reasons: ['The grievance was forwarded, not resolved.'],
    ai_suggestion: 'cpgrams_appeal',
    decision: {
      action: 'file_cpgrams_appeal',
      alternatives: ['file_rti'],
      rule: 'Appeal to the Nodal Appellate Authority.',
      last_day: null,
      days_left: null,
      verified: false,
    },
    text_read: null,
    case: filedGrievance(),
    ...overrides,
  };
}

const nextDraft = {
  ...DRAFT,
  kind: 'cpgrams_appeal',
  language: 'en',
  english_full: 'APPEAL LETTER',
};

afterEach(() => {
  vi.restoreAllMocks();
});

async function openCases(routes: Parameters<typeof mockApi>[0]) {
  const fetchMock = mockApi(routes);
  renderApp({ route: '/cases', client: await signedInClient() });
  await screen.findByRole('heading', { name: 'Pension stopped' });
  return fetchMock;
}

describe('documentFor', () => {
  it.each([
    ['file_cpgrams_appeal', 'grievance', 'cpgrams_appeal'],
    ['file_rti', 'grievance', 'rti_on_grievance'],
    ['file_rti', 'rti', null],
    ['file_first_appeal', 'rti', 'first_appeal'],
    ['file_second_appeal', 'rti', 'second_appeal'],
    ['record_reply', 'rti', null],
  ] as const)('%s on the %s ladder needs %s', (action, ladder, document) => {
    expect(documentFor(action, ladder)).toBe(document);
  });
});

describe('closure check', () => {
  it('asks for the reply, checks it, and writes the appeal it advises', async () => {
    const sent: FormData[] = [];
    let patched: unknown = null;
    await openCases({
      'GET /api/cases/': () => jsonResponse({ cases: [filedGrievance()] }),
      'POST /api/check-closure/': (init) => {
        sent.push(init.body as FormData);
        return jsonResponse(closureResult());
      },
      [`POST /api/cases/${CASE_ID}/next-draft/`]: () => jsonResponse(nextDraft),
      [`PATCH /api/cases/${CASE_ID}/`]: (init) => {
        patched = JSON.parse(init.body as string);
        return jsonResponse(filedGrievance());
      },
    });

    await userEvent.click(screen.getByText('Check the reply you got'));
    await userEvent.click(screen.getByRole('button', { name: 'Check the reply' }));
    expect(screen.getByRole('alert')).toHaveTextContent("Paste the reply's text");

    await userEvent.type(screen.getByLabelText('Text of the reply'), 'Forwarded to the State.');
    await userEvent.type(screen.getByLabelText(/Date on the reply/), '2026-11-25');
    await userEvent.click(screen.getByRole('button', { name: 'Check the reply' }));

    expect(await screen.findByText('What we found: Sent elsewhere')).toBeVisible();
    expect(sent[0]?.get('case_id')).toBe(CASE_ID);
    expect(sent[0]?.get('text')).toBe('Forwarded to the State.');
    expect(sent[0]?.get('on')).toBe('2026-11-25');
    expect(screen.getByText('(not answered)')).toBeVisible();
    expect(screen.getByText('(answered)')).toBeVisible();
    expect(screen.getByText(/Read by AI/)).toBeVisible();
    expect(screen.getAllByText(/Time limit not confirmed/).length).toBeGreaterThan(0);

    const nextStep = screen.getByText('Appeal to the Nodal Appellate Authority').closest('div');
    await userEvent.click(
      within(nextStep as HTMLElement).getByRole('button', { name: 'Write it for me' }),
    );
    expect(await screen.findByText('APPEAL LETTER')).toBeVisible();
    expect(screen.getByText(/drafting aid, not legal advice/, { selector: 'p' })).toBeVisible();

    const print = vi.spyOn(window, 'print').mockImplementation(() => {
      expect(document.body).toHaveClass('print-one');
    });
    await userEvent.click(screen.getByRole('button', { name: 'Print or save as PDF' }));
    expect(print).toHaveBeenCalled();
    expect(document.body).not.toHaveClass('print-one');

    await userEvent.click(screen.getByRole('button', { name: "Keep as this case's letter" }));
    expect(await screen.findByRole('button', { name: '✓ Kept with this case' })).toBeDisabled();
    expect(patched).toEqual({
      drafts: {
        english_portal: nextDraft.english_portal,
        english_full: 'APPEAL LETTER',
        native_full: nextDraft.native_full,
      },
    });
    await userEvent.click(screen.getByRole('button', { name: 'Close' }));
    expect(screen.queryByText('APPEAL LETTER')).not.toBeInTheDocument();
  });

  it('sends a photo and shows what was read from it', async () => {
    const sent: FormData[] = [];
    await openCases({
      'GET /api/cases/': () => jsonResponse({ cases: [filedGrievance()] }),
      'POST /api/check-closure/': (init) => {
        sent.push(init.body as FormData);
        return jsonResponse(
          closureResult({
            verdict: 'unclear',
            decision: { ...closureResult().decision, action: null, alternatives: [] },
            text_read: 'Blurry text',
            addresses_points: [],
            reasons: [],
          }),
        );
      },
    });

    await userEvent.click(screen.getByText('Check the reply you got'));
    expect(screen.getByText(/cover your name, address and phone number/)).toBeVisible();
    const photo = new File(['png'], 'reply.png', { type: 'image/png' });
    await userEvent.upload(screen.getByLabelText('Or add a photo of the reply'), photo);
    await userEvent.click(screen.getByRole('button', { name: 'Check the reply' }));

    expect(await screen.findByText('What we found: Not clear')).toBeVisible();
    expect(screen.getByText(/take a clearer photo/)).toBeVisible();
    expect((sent[0]?.get('image') as File).name).toBe('reply.png');
    await userEvent.click(screen.getByText('Text read from the photo'));
    expect(screen.getByText('Blurry text')).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Write it for me' })).not.toBeInTheDocument();
  });

  it('explains a failed check', async () => {
    await openCases({
      'GET /api/cases/': () => jsonResponse({ cases: [filedGrievance()] }),
      'POST /api/check-closure/': () => jsonResponse({ detail: 'x' }, 503),
    });

    await userEvent.click(screen.getByText('Check the reply you got'));
    await userEvent.type(screen.getByLabelText('Text of the reply'), 'x');
    await userEvent.click(screen.getByRole('button', { name: 'Check the reply' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('could not check the reply');
  });
});

describe('is your problem solved?', () => {
  it('appears once the grievance is overdue; "yes" closes the case', async () => {
    let posted: unknown = null;
    await openCases({
      'GET /api/cases/': () => jsonResponse({ cases: [filedGrievance()] }),
      [`POST /api/cases/${CASE_ID}/events/`]: (init) => {
        posted = JSON.parse(init.body as string);
        return jsonResponse(filedGrievance({ status: 'DONE' }), 201);
      },
    });

    expect(screen.getByText('Is your problem solved?')).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: 'Yes, it is solved' }));

    await waitFor(() => {
      expect(posted).toEqual(expect.objectContaining({ action: 'mark_resolved' }));
    });
  });

  it('"no" opens the reply check', async () => {
    await openCases({ 'GET /api/cases/': () => jsonResponse({ cases: [filedGrievance()] }) });

    await userEvent.click(screen.getByRole('button', { name: 'No, check the reply' }));

    expect(screen.getByLabelText('Text of the reply')).toBeVisible();
    expect(screen.queryByText('Is your problem solved?')).not.toBeInTheDocument();
  });

  it('stays away while the office still has time', async () => {
    const onTime = filedGrievance();
    const details = onTime.deadline_details as Record<string, unknown>[];
    await openCases({
      'GET /api/cases/': () =>
        jsonResponse({
          cases: [{ ...onTime, deadline_details: [{ ...details[0], days_left: 3 }] }],
        }),
    });

    expect(screen.queryByText('Is your problem solved?')).not.toBeInTheDocument();
  });
});

const filedRti = sampleCase({
  title: 'Pension stopped',
  status: 'RTI_FILED',
  filed_on: '2026-11-01',
  next_steps: [
    {
      action: 'file_first_appeal',
      rule: 'If the reply is late, file a first appeal.',
      earliest: '2026-12-01',
      last_day: '2026-12-31',
      verified: true,
      missed: false,
      days_left: 21,
    },
  ],
  allowed_actions: [
    'file_first_appeal',
    'mark_resolved',
    'close',
    'record_transfer',
    'record_reply',
  ],
});

describe('RTI reply check', () => {
  it('lists the grounds and shows the first appeal ready to file', async () => {
    await openCases({
      'GET /api/cases/': () => jsonResponse({ cases: [filedRti] }),
      'POST /api/check-rti-reply/': () =>
        jsonResponse({
          summary: 'All the information was refused under Section 8.',
          refusal: true,
          addresses_items: [],
          flags: [
            {
              code: 'refusal_without_clause',
              ground: 'Refused under Section 8 without naming the clause.',
              section: 'Right to Information Act, 2005, Section 8(1)',
            },
          ],
          appeal_advised: true,
          first_appeal_last_day: '2026-12-20',
          days_left: 10,
          draft: { ...DRAFT, kind: 'first_appeal', english_full: 'FIRST APPEAL' },
          text_read: null,
          case: filedRti,
        }),
    });

    await userEvent.click(screen.getByText("Check the PIO's reply"));
    await userEvent.type(screen.getByLabelText('Text of the reply'), 'Exempt under Section 8.');
    await userEvent.click(screen.getByRole('button', { name: 'Check the reply' }));

    expect(await screen.findByText('Problems in the reply')).toBeVisible();
    expect(screen.getByText('Refused under Section 8 without naming the clause.')).toBeVisible();
    expect(screen.getByText('File a first appeal by 20 Dec 2026')).toBeVisible();
    expect(screen.getByText('FIRST APPEAL')).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: 'Close' }));
    expect(screen.queryByText('FIRST APPEAL')).not.toBeInTheDocument();
  });

  it('says when there is nothing wrong', async () => {
    await openCases({
      'GET /api/cases/': () => jsonResponse({ cases: [filedRti] }),
      'POST /api/check-rti-reply/': () =>
        jsonResponse({
          summary: 'Everything was supplied.',
          refusal: false,
          addresses_items: [{ point: 'Item one.', addressed: true, quote: '' }],
          flags: [],
          appeal_advised: false,
          first_appeal_last_day: '2026-12-20',
          days_left: 10,
          draft: null,
          text_read: null,
          case: filedRti,
        }),
    });

    await userEvent.click(screen.getByText("Check the PIO's reply"));
    await userEvent.type(screen.getByLabelText('Text of the reply'), 'Enclosed.');
    await userEvent.click(screen.getByRole('button', { name: 'Check the reply' }));

    expect(await screen.findByText('We found no problems with this reply.')).toBeVisible();
    expect(screen.queryByText(/File a first appeal by/)).not.toBeInTheDocument();
  });

  it('the next step offers the first appeal, and explains a failure', async () => {
    let calls = 0;
    await openCases({
      'GET /api/cases/': () => jsonResponse({ cases: [filedRti] }),
      [`POST /api/cases/${CASE_ID}/next-draft/`]: (init) => {
        calls += 1;
        expect(JSON.parse(init.body as string)).toEqual({ document: 'first_appeal', reasons: [] });
        return jsonResponse({ detail: 'x' }, 503);
      },
    });

    await userEvent.click(screen.getByRole('button', { name: 'Write it for me' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('could not write the draft');
    expect(calls).toBe(1);
  });
});
