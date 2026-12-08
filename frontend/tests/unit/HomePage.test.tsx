import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { HomePage } from '../../src/pages/HomePage';
import { HEALTHY, jsonResponse, mockApi, renderApp, renderWithProviders } from './helpers';

describe('HomePage', () => {
  it('shows the backend status reported by /api/health/', async () => {
    const fetchMock = mockApi({ 'GET /api/health/': () => jsonResponse(HEALTHY) });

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
    mockApi({ 'GET /api/health/': () => jsonResponse({ status: 'down' }) });

    renderWithProviders(<HomePage />);

    expect(await screen.findByText('Backend: not reachable right now')).toBeInTheDocument();
  });

  it('sits inside the layout with navigation and the drafting-aid disclaimer', async () => {
    mockApi({ 'GET /api/health/': () => jsonResponse(HEALTHY) });

    renderApp();

    expect(screen.getByRole('heading', { level: 1, name: 'CallAssist AI' })).toBeInTheDocument();
    expect(screen.getByRole('navigation', { name: 'Main' })).toBeInTheDocument();
    expect(screen.getByText(/drafting aid, not legal advice/i)).toBeInTheDocument();
    expect(await screen.findByRole('link', { name: 'Sign in' })).toBeInTheDocument();
  });
});
