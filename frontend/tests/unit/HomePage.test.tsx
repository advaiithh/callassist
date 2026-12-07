import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { HomePage } from '../../src/pages/HomePage';
import { HEALTHY, jsonResponse, renderWithProviders } from './helpers';

describe('HomePage', () => {
  it('shows the backend status reported by /api/health/', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(HEALTHY));
    vi.stubGlobal('fetch', fetchMock);

    renderWithProviders(<HomePage />);

    expect(await screen.findByText('Backend: ok')).toBeInTheDocument();
    expect(screen.getByText('AI mode: fake')).toBeInTheDocument();
    expect(screen.getByText('Version: abc1234')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith('/api/health/', expect.anything());
  });

  it('says it is checking while the request is in flight', () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => new Promise<Response>(() => undefined)),
    );

    renderWithProviders(<HomePage />);

    expect(screen.getByRole('status')).toHaveTextContent('Backend: checking…');
  });

  it('explains when the backend is unreachable and recovers on retry', async () => {
    const fetchMock = vi
      .fn()
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockResolvedValueOnce(jsonResponse(HEALTHY));
    vi.stubGlobal('fetch', fetchMock);

    renderWithProviders(<HomePage />);

    expect(await screen.findByText('Backend: not reachable right now')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Try again' }));

    expect(await screen.findByText('Backend: ok')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('treats an unexpected response as unreachable', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ status: 'down' })));

    renderWithProviders(<HomePage />);

    expect(await screen.findByText('Backend: not reachable right now')).toBeInTheDocument();
  });

  it('shows the product name and the drafting-aid disclaimer', () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse(HEALTHY)));

    renderWithProviders(<HomePage />);

    expect(screen.getByRole('heading', { level: 1, name: 'CallAssist AI' })).toBeInTheDocument();
    expect(screen.getByText(/drafting aid, not legal advice/i)).toBeInTheDocument();
  });
});
