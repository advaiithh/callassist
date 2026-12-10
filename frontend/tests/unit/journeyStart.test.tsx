import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { ServerWaking } from '../../src/components/ServerWaking';
import { setUiLanguage } from '../../src/i18n';
import { createFakeAuthClient } from '../../src/lib/auth';
import { loadFlow } from '../../src/lib/flowState';
import { memoryQueue } from '../../src/lib/offlineQueue';
import { domError, fakeAudio } from './fakeAudio';
import { analysis, clarifying, excluded, flowAt, SESSION_ID } from './flowFixtures';
import {
  fakeSpeech,
  HEALTHY,
  jsonResponse,
  memoryStorage,
  mockApi,
  renderApp,
  renderWithProviders,
  signedInClient,
} from './helpers';

const language = (code: string, voiceInput = true) => ({
  code,
  name: code === 'hi' ? 'Hindi' : code === 'ur' ? 'Urdu' : 'English',
  native_name: code === 'hi' ? 'हिन्दी' : code === 'ur' ? 'اردو' : 'English',
  script: 'x',
  direction: code === 'ur' ? 'rtl' : 'ltr',
  noto_font: 'Noto Sans',
  voice_input: voiceInput,
  voice_output: false,
});
const LANGUAGES = { languages: [language('hi'), language('en'), language('ur', false)] };

const TRANSCRIPT = {
  transcript: 'मेरी पेंशन बंद है',
  english: 'My pension has stopped',
  language: 'en',
  provider: 'fake',
};

afterEach(async () => {
  await act(() => setUiLanguage('en'));
});

describe('language page', () => {
  it('offers the eleven interface languages by their own names, with greetings', async () => {
    mockApi({ 'GET /api/health/': () => jsonResponse(HEALTHY) });
    const speech = fakeSpeech();

    renderApp({ speech });

    expect(await screen.findByRole('heading', { name: 'Choose your language' })).toBeVisible();
    const tamil = screen.getByRole('button', { name: /தமிழ்/ });
    expect(within(tamil).getByText('தமிழ்')).toHaveAttribute('lang', 'ta');
    expect(screen.getAllByRole('button', { name: /^Hear a greeting in/ })).toHaveLength(11);

    await userEvent.click(screen.getByRole('button', { name: 'Hear a greeting in Tamil' }));
    expect(speech.spoken[0]?.language).toBe('ta');
    expect(await screen.findByText('Backend: ok')).toBeInTheDocument();
  });

  it('choosing Hindi switches the interface and asks for consent in Hindi', async () => {
    mockApi({ 'GET /api/health/': () => jsonResponse(HEALTHY) });
    const storage = memoryStorage();

    renderApp({ flowStorage: storage });
    await userEvent.click(await screen.findByRole('button', { name: /हिन्दी/ }));

    expect(await screen.findByRole('heading', { name: 'शुरू करने से पहले' })).toBeVisible();
    expect(document.documentElement.lang).toBe('hi');
    expect(loadFlow(storage).language).toBe('hi');
  });

  it('other languages keep English screens', async () => {
    mockApi({
      'GET /api/health/': () => jsonResponse(HEALTHY),
      'GET /api/languages/': () => jsonResponse(LANGUAGES),
    });

    renderApp();
    const select = await screen.findByLabelText('More languages');
    expect(screen.getByRole('button', { name: 'Use this language' })).toBeDisabled();
    await userEvent.selectOptions(select, 'ur');
    await userEvent.click(screen.getByRole('button', { name: 'Use this language' }));

    expect(await screen.findByRole('heading', { name: 'Before we start' })).toBeVisible();
  });

  it('shows when the backend cannot be reached, and retries', async () => {
    let healthy = false;
    mockApi({
      'GET /api/health/': () =>
        healthy ? jsonResponse(HEALTHY) : jsonResponse({ detail: 'down' }, 503),
    });

    renderApp();
    expect(await screen.findByText('Backend: not reachable right now')).toBeVisible();
    healthy = true;
    await userEvent.click(screen.getAllByRole('button', { name: 'Try again' })[0] ?? document.body);

    expect(await screen.findByText('Backend: ok')).toBeVisible();
  });
});

describe('server waking notice', () => {
  it('appears while the first health check is slow, with progress', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let answer: (response: Response) => void = () => undefined;
    vi.stubGlobal(
      'fetch',
      vi.fn(
        () =>
          new Promise<Response>((resolve) => {
            answer = resolve;
          }),
      ),
    );

    renderWithProviders(<ServerWaking slowAfterMs={1000} />);
    expect(screen.queryByText(/Starting the server/)).not.toBeInTheDocument();
    await act(() => vi.advanceTimersByTimeAsync(1500));

    expect(screen.getByText('Starting the server, about a minute…')).toBeVisible();
    expect(screen.getByRole('progressbar', { name: 'Server start-up progress' })).toBeVisible();
    await act(async () => {
      answer(jsonResponse(HEALTHY));
      await vi.advanceTimersByTimeAsync(10);
    });
    expect(screen.queryByText(/Starting the server/)).not.toBeInTheDocument();
    vi.useRealTimers();
  });
});

describe('consent page', () => {
  it('needs a language first', async () => {
    mockApi({ 'GET /api/health/': () => jsonResponse(HEALTHY) });

    renderApp({ route: '/consent' });

    expect(await screen.findByRole('heading', { name: 'Choose your language' })).toBeVisible();
  });

  it('signs a visitor in as a guest, records consent, and moves on', async () => {
    const posted: unknown[] = [];
    mockApi({
      'GET /api/consent/': () => jsonResponse({ current_version: '2026-12-v1', latest: null }),
      'POST /api/consent/': (init) => {
        posted.push(JSON.parse(init.body as string));
        return jsonResponse(
          { id: 'c', version: '2026-12-v1', language: 'en', accepted_at: 'now' },
          201,
        );
      },
      'GET /api/languages/': () => jsonResponse(LANGUAGES),
    });
    const client = createFakeAuthClient(memoryStorage());
    const storage = memoryStorage();
    const speech = fakeSpeech();

    renderApp({ route: '/consent', flow: flowAt('consent'), client, flowStorage: storage, speech });
    expect(await screen.findByText(/You are not signed in/)).toBeVisible();
    expect(screen.getByText(/never stored/)).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: 'Listen' }));
    await waitFor(() => {
      expect(speech.spoken[0]?.text).toMatch(/^Please read or listen/);
    });

    await userEvent.click(screen.getByRole('button', { name: 'I agree, continue' }));

    expect(await screen.findByRole('heading', { name: 'Tell us your problem' })).toBeVisible();
    expect(posted).toEqual([{ version: '2026-12-v1', language: 'en' }]);
    expect(loadFlow(storage).noticeVersion).toBe('2026-12-v1');
    await expect(client.getIdToken()).resolves.toMatch(/^test:guest-/);
  });

  it('explains a failure', async () => {
    mockApi({ 'GET /api/consent/': () => jsonResponse({ detail: 'down' }, 500) });

    renderApp({ route: '/consent', flow: flowAt('consent'), client: await signedInClient() });
    await userEvent.click(await screen.findByRole('button', { name: 'I agree, continue' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('could not save your permission');
  });
});

describe('journey guards', () => {
  it('sends a visitor without consent back to the consent page', async () => {
    renderApp({ route: '/talk', flow: flowAt('consent'), client: await signedInClient() });

    expect(await screen.findByRole('heading', { name: 'Before we start' })).toBeVisible();
  });

  it('sends review and output back to the conversation until drafts exist', async () => {
    mockApi({ 'GET /api/languages/': () => jsonResponse(LANGUAGES) });

    renderApp({ route: '/output', flow: flowAt('talk'), client: await signedInClient() });

    expect(await screen.findByRole('heading', { name: 'Tell us your problem' })).toBeVisible();
  });

  it('sends a confirmed conversation without drafts to the details form', async () => {
    renderApp({ route: '/review', flow: flowAt('details'), client: await signedInClient() });

    expect(await screen.findByRole('heading', { name: 'Your details' })).toBeVisible();
  });
});

interface TalkOptions {
  analyze?: (body: Record<string, unknown>, call: number) => Response;
  transcribeStatus?: number;
  getUserMediaError?: Error;
}

async function renderTalk(options: TalkOptions = {}) {
  const bodies: Record<string, unknown>[] = [];
  const fetchMock = mockApi({
    'GET /api/languages/': () => jsonResponse(LANGUAGES),
    'POST /api/analyze/': (init) => {
      const body = JSON.parse(init.body as string) as Record<string, unknown>;
      bodies.push(body);
      return options.analyze ? options.analyze(body, bodies.length) : jsonResponse(analysis());
    },
    'POST /api/transcribe/': () =>
      options.transcribeStatus
        ? jsonResponse({ detail: 'x' }, options.transcribeStatus)
        : jsonResponse(TRANSCRIPT),
    'POST /api/speak/': () => jsonResponse({ fallback: 'browser' }),
  });
  const audio = fakeAudio(
    options.getUserMediaError ? { getUserMediaError: options.getUserMediaError } : {},
  );
  const speech = fakeSpeech();
  const queue = memoryQueue();
  const storage = memoryStorage();
  renderApp({
    route: '/talk',
    flow: flowAt('talk'),
    client: await signedInClient(),
    audioDeps: audio.deps,
    speech,
    queue,
    flowStorage: storage,
  });
  await screen.findByRole('heading', { name: 'Tell us your problem' });
  return { bodies, speech, queue, storage, fetchMock };
}

async function say(text: string): Promise<void> {
  await userEvent.type(screen.getByLabelText('Or type your problem'), text);
  await userEvent.click(screen.getByRole('button', { name: 'Send' }));
}

describe('conversation page', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('asks a follow-up aloud, then confirms and moves to the details form', async () => {
    const { bodies, speech, storage } = await renderTalk({
      analyze: (_body, call) => jsonResponse(call === 1 ? clarifying() : analysis()),
    });
    expect(screen.getByText(/Press the button and speak/)).toBeVisible();

    await say('My pension stopped');
    const question = await screen.findByText('क्या आपके पास कोई संदर्भ संख्या है?');
    expect(question).toHaveAttribute('lang', 'en');
    await waitFor(() => {
      expect(speech.spoken.map((item) => item.text)).toContain('क्या आपके पास कोई संदर्भ संख्या है?');
    });

    await say('I have no number');
    expect(
      await screen.findByRole('heading', { name: 'Here is what we understood' }),
    ).toBeVisible();
    expect(screen.getByText('Grievance')).toBeVisible();
    expect(bodies[0]).toEqual({ text: 'My pension stopped', language: 'en' });
    expect(bodies[1]).toEqual({ text: 'I have no number', language: 'en', session_id: SESSION_ID });
    expect(loadFlow(storage).turns.map((turn) => turn.role)).toEqual([
      'citizen',
      'assistant',
      'citizen',
    ]);

    await userEvent.click(screen.getByRole('button', { name: "That's right, continue" }));
    expect(await screen.findByRole('heading', { name: 'Your details' })).toBeVisible();
  });

  it('can stay quiet when reading aloud is switched off', async () => {
    const { speech } = await renderTalk({ analyze: () => jsonResponse(clarifying()) });

    await userEvent.click(screen.getByRole('checkbox', { name: 'Read questions aloud' }));
    await say('My pension stopped');

    await screen.findByText('क्या आपके पास कोई संदर्भ संख्या है?');
    expect(speech.spoken).toEqual([]);
  });

  it('explains excluded matters and offers the right place instead', async () => {
    await renderTalk({ analyze: () => jsonResponse(excluded()) });

    await say('My case is in court');

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('This cannot be filed as a grievance or RTI');
    expect(within(alert).getByRole('link', { name: 'Open the right place' })).toHaveAttribute(
      'href',
      'https://nalsa.gov.in',
    );
    expect(screen.queryByLabelText('Or type your problem')).not.toBeInTheDocument();
  });

  it.each([
    [429, "used today's AI help"],
    [500, 'could not process that'],
  ])('explains an analysis failure (%s) and offers a fresh start', async (status, message) => {
    const { storage } = await renderTalk({
      analyze: () => jsonResponse({ detail: 'x' }, status),
    });

    await say('Hello');

    expect(await screen.findByRole('alert')).toHaveTextContent(message);
    await userEvent.click(screen.getByRole('button', { name: 'Start a new problem' }));
    await waitFor(() => {
      expect(loadFlow(storage).turns).toEqual([]);
    });
  });

  it('records, transcribes and analyses the English of what was said', async () => {
    const { bodies } = await renderTalk();

    await userEvent.click(screen.getByRole('button', { name: 'Start recording' }));
    expect(await screen.findByText(/Listening…/)).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: 'Stop recording' }));

    expect(await screen.findByText('मेरी पेंशन बंद है')).toBeVisible();
    await waitFor(() => {
      expect(bodies[0]).toEqual({
        text: 'मेरी पेंशन बंद है',
        language: 'en',
        english: 'My pension has stopped',
      });
    });
  });

  it('explains a blocked microphone', async () => {
    await renderTalk({ getUserMediaError: domError('NotAllowedError') });

    await userEvent.click(screen.getByRole('button', { name: 'Start recording' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Microphone access is blocked');
  });

  it('explains a failed upload', async () => {
    await renderTalk({ transcribeStatus: 500 });

    await userEvent.click(screen.getByRole('button', { name: 'Start recording' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Stop recording' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'could not understand the recording',
    );
  });

  it('keeps recordings made offline and sends them when the phone is back online', async () => {
    const online = vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    const { queue, bodies } = await renderTalk();
    expect(screen.getByText(/You are offline/)).toBeVisible();

    await userEvent.click(screen.getByRole('button', { name: 'Start recording' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Stop recording' }));

    expect(await screen.findByText(/Saved on this phone/)).toBeVisible();
    expect(await screen.findByText('1 recording is waiting to be sent.')).toBeVisible();
    expect(await queue.list()).toHaveLength(1);
    expect(bodies).toEqual([]);

    online.mockReturnValue(true);
    act(() => {
      window.dispatchEvent(new Event('online'));
    });

    await waitFor(async () => {
      expect(await queue.list()).toEqual([]);
    });
    await waitFor(() => {
      expect(bodies).toHaveLength(1);
    });
    expect(screen.queryByText(/waiting to be sent/)).not.toBeInTheDocument();
  });

  it('keeps a recording when the upload fails for lack of network', async () => {
    const { queue, fetchMock } = await renderTalk();
    fetchMock.mockImplementation((input: string) =>
      input.includes('/api/transcribe/')
        ? Promise.reject(new TypeError('Failed to fetch'))
        : Promise.resolve(jsonResponse(LANGUAGES)),
    );

    await userEvent.click(screen.getByRole('button', { name: 'Start recording' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Stop recording' }));

    expect(await screen.findByText(/Saved on this phone/)).toBeVisible();
    expect(await queue.list()).toHaveLength(1);
  });

  it('offers typing only, for a language without voice input', async () => {
    mockApi({ 'GET /api/languages/': () => jsonResponse(LANGUAGES) });

    renderApp({
      route: '/talk',
      flow: { ...flowAt('talk'), language: 'ur' },
      client: await signedInClient(),
    });

    expect(await screen.findByText(/Voice is not available/)).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Start recording' })).not.toBeInTheDocument();
  });

  it('a finished conversation points to the review screen', async () => {
    mockApi({ 'GET /api/languages/': () => jsonResponse(LANGUAGES) });

    renderApp({ route: '/talk', flow: flowAt('review'), client: await signedInClient() });

    expect(await screen.findByText(/This conversation is finished/)).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: 'Check your letter' }));
    expect(await screen.findByRole('heading', { name: 'Check your letter' })).toBeVisible();
  });
});
