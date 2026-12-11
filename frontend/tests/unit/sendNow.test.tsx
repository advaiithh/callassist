import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { SendNow } from '../../src/components/SendNow';
import { channelHref } from '../../src/lib/sendLinks';
import { draftResponseSchema, type LocalComplaint } from '../../src/lib/conversation';
import { drafts, flowAt } from './flowFixtures';
import {
  jsonResponse,
  mockApi,
  renderApp,
  renderWithProviders,
  sampleCase,
  signedInClient,
} from './helpers';

const OFFICE: NonNullable<LocalComplaint['office']> = {
  id: 'mumbai-bmc-water',
  name: 'Brihanmumbai Municipal Corporation (water supply)',
  matched_by: 'pin',
  area: { kind: 'city', state: 'Maharashtra' },
  channels: [
    { kind: 'phone', value: '1916', label: '24-hour civic helpline' },
    { kind: 'whatsapp', value: '918999228999', label: 'MyBMC Assist' },
    { kind: 'website', value: 'https://portal.mcgm.example', label: 'MCGM' },
  ],
  sources: ['https://www.lokmattimes.com/mumbai/a507/'],
  source_kind: 'secondary',
  verified: false,
};
const BMC: LocalComplaint = { service: 'water', office: OFFICE };

const LETTER = drafts().drafts[0];
if (!LETTER) throw new Error('fixture needs a draft');

/** Give jsdom's navigator a Web Share function (or take it away). */
function setShare(share: unknown): void {
  Object.defineProperty(navigator, 'share', { value: share, configurable: true });
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  setShare(undefined);
});

describe('the draft response', () => {
  it.each(['city', 'state', 'state_rural'] as const)('accepts a %s office', (kind) => {
    const response = drafts({
      local: { service: 'water', office: { ...OFFICE, area: { kind, state: 'Kerala' } } },
    });

    expect(draftResponseSchema.parse(response).local?.office?.area.kind).toBe(kind);
  });
});

describe('channelHref', () => {
  it('opens each channel with the complaint filled in', () => {
    const message = 'No water & no notice';
    const encoded = encodeURIComponent(message);

    expect(channelHref({ kind: 'phone', value: '1916', label: '' }, 's', message)).toBe('tel:1916');
    expect(channelHref({ kind: 'whatsapp', value: '911', label: '' }, 's', message)).toBe(
      `https://wa.me/911?text=${encoded}`,
    );
    expect(channelHref({ kind: 'sms', value: '911', label: '' }, 's', message)).toBe(
      `sms:911?body=${encoded}`,
    );
    expect(channelHref({ kind: 'email', value: 'a@b.in', label: '' }, 'No water', message)).toBe(
      `mailto:a@b.in?subject=No%20water&body=${encoded}`,
    );
    expect(channelHref({ kind: 'website', value: 'https://x.in', label: '' }, 's', message)).toBe(
      'https://x.in',
    );
  });
});

describe('SendNow', () => {
  it('offers every channel of the office, and says the contact is unverified', async () => {
    const writeText = vi.fn(() => Promise.resolve());
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true });
    const open = vi.spyOn(window, 'open').mockImplementation(() => null);

    renderWithProviders(<SendNow local={BMC} document={LETTER} />);

    expect(screen.getByRole('heading', { name: 'Send it now' })).toBeVisible();
    expect(screen.getByText(`To: ${OFFICE.name}`)).toBeVisible();
    expect(screen.getByRole('link', { name: 'Call 1916' })).toHaveAttribute('href', 'tel:1916');
    expect(screen.getByRole('link', { name: 'Send on WhatsApp' })).toHaveAttribute(
      'href',
      `https://wa.me/918999228999?text=${encodeURIComponent(LETTER.english_full)}`,
    );
    expect(screen.getByText(/Read your complaint out/)).toBeVisible();
    expect(screen.getByText(/have not confirmed it yet/)).toBeVisible();
    expect(screen.getByRole('link', { name: 'www.lokmattimes.com' })).toHaveAttribute(
      'href',
      'https://www.lokmattimes.com/mumbai/a507/',
    );

    await userEvent.click(screen.getByRole('button', { name: 'Open the website (text copied)' }));
    expect(writeText).toHaveBeenCalledWith(LETTER.english_full);
    expect(open).toHaveBeenCalledWith('https://portal.mcgm.example', '_blank', 'noopener');
    expect(screen.queryByRole('button', { name: "I've sent it" })).toBeNull();
  });

  it('groups long numbers so they are easy to read', () => {
    const chennai: LocalComplaint = {
      service: 'water',
      office: {
        ...OFFICE,
        channels: [{ kind: 'phone', value: '04445674567', label: 'Grievances' }],
        verified: true,
      },
    };

    renderWithProviders(<SendNow local={chennai} document={LETTER} />);

    expect(screen.getByRole('link', { name: 'Call 044 4567 4567' })).toHaveAttribute(
      'href',
      'tel:04445674567',
    );
    expect(screen.queryByText(/have not confirmed it yet/)).toBeNull();
  });

  it('shares the complaint when the office is not known yet', async () => {
    const share = vi.fn(() => Promise.resolve());
    setShare(share);

    renderWithProviders(
      <SendNow local={{ service: 'water', office: null }} document={LETTER} onSent={vi.fn()} />,
    );

    expect(screen.getByText(/municipal office or gram panchayat/)).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: 'Share the complaint' }));
    expect(share).toHaveBeenCalledWith({ title: LETTER.subject, text: LETTER.english_full });
  });

  it('falls back to WhatsApp when the phone cannot share', async () => {
    setShare(undefined);
    const open = vi.spyOn(window, 'open').mockImplementation(() => null);

    renderWithProviders(<SendNow local={{ service: 'water', office: null }} document={LETTER} />);
    await userEvent.click(screen.getByRole('button', { name: 'Share the complaint' }));

    expect(open).toHaveBeenCalledWith(
      `https://wa.me/?text=${encodeURIComponent(LETTER.english_full)}`,
      '_blank',
      'noopener',
    );
  });

  it('also falls back when sharing is cancelled', async () => {
    setShare(() => Promise.reject(new Error('cancel')));
    const open = vi.spyOn(window, 'open').mockImplementation(() => null);

    renderWithProviders(<SendNow local={{ service: 'water', office: null }} document={LETTER} />);
    await userEvent.click(screen.getByRole('button', { name: 'Share the complaint' }));

    expect(open).toHaveBeenCalledOnce();
  });
});

describe('the output page', () => {
  it('puts one-tap sending first for a local complaint, and saves the case once sent', async () => {
    const created: unknown[] = [];
    mockApi({
      'POST /api/cases/': (init) => {
        const body = JSON.parse(init.body as string) as Record<string, unknown>;
        created.push(body);
        return jsonResponse(sampleCase({ ...body, id: 'd'.repeat(32) }), 201);
      },
    });
    const flow = flowAt('output');

    renderApp({
      route: '/output',
      flow: { ...flow, drafts: drafts({ language: 'en', local: BMC }) },
      client: await signedInClient(),
    });

    expect(await screen.findByRole('heading', { name: 'Send it now' })).toBeVisible();
    // The grievance portal is not where a municipal water complaint goes.
    expect(screen.queryByRole('link', { name: /Open the official portal/ })).toBeNull();
    await userEvent.click(screen.getByRole('button', { name: "I've sent it" }));

    expect(await screen.findByText('Saved. Track it in My cases.')).toBeVisible();
    expect(created).toHaveLength(1);
    expect(screen.queryByRole('button', { name: "I've sent it" })).toBeNull();
  });

  it('shows no sending panel for a central grievance', async () => {
    mockApi({});

    renderApp({ route: '/output', flow: flowAt('output'), client: await signedInClient() });

    expect(await screen.findByRole('heading', { name: 'File it yourself' })).toBeVisible();
    expect(screen.queryByRole('heading', { name: 'Send it now' })).toBeNull();
  });
});
