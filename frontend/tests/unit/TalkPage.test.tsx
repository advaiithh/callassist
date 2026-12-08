import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import type { SpeechOutput } from '../../src/lib/speech';
import { TalkPage } from '../../src/pages/TalkPage';
import { domError, fakeAudio } from './fakeAudio';
import { jsonResponse, mockApi, renderWithProviders, signedInClient } from './helpers';

const LANGUAGES = {
  languages: [
    {
      code: 'hi',
      name: 'Hindi',
      native_name: 'हिन्दी',
      script: 'Deva',
      direction: 'ltr',
      noto_font: 'Noto Sans Devanagari',
      voice_input: true,
      voice_output: false,
    },
    {
      code: 'sat',
      name: 'Santali',
      native_name: 'ᱥᱟᱱᱛᱟᱲᱤ',
      script: 'Olck',
      direction: 'ltr',
      noto_font: 'Noto Sans Ol Chiki',
      voice_input: false,
      voice_output: false,
    },
  ],
};

const TRANSCRIPT = {
  transcript: 'मेरी पेंशन बंद है',
  english: 'My pension has stopped',
  language: 'hi',
  provider: 'fake',
};

async function renderTalk(
  options: {
    getUserMediaError?: Error;
    transcribeStatus?: number;
    speechOutput?: SpeechOutput;
  } = {},
): Promise<void> {
  mockApi({
    'GET /api/languages/': () => jsonResponse(LANGUAGES),
    'POST /api/transcribe/': () =>
      options.transcribeStatus
        ? jsonResponse({ detail: 'x' }, options.transcribeStatus)
        : jsonResponse(TRANSCRIPT),
    'POST /api/speak/': () => jsonResponse({ fallback: 'browser' }),
  });
  const audio = fakeAudio(
    options.getUserMediaError ? { getUserMediaError: options.getUserMediaError } : {},
  );
  renderWithProviders(
    <TalkPage
      audioDeps={audio.deps}
      {...(options.speechOutput ? { speechOutput: options.speechOutput } : {})}
    />,
    { client: await signedInClient() },
  );
  await screen.findByRole('option', { name: /हिन्दी/ });
}

describe('TalkPage', () => {
  it('records, uploads and shows the transcript and its English', async () => {
    const spoken: string[] = [];
    await renderTalk({
      speechOutput: {
        playWav: () => Promise.resolve(),
        speakWithBrowser: (text) => {
          spoken.push(text);
          return true;
        },
      },
    });

    await userEvent.click(screen.getByRole('button', { name: 'Start recording' }));
    expect(await screen.findByText(/Listening…/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Stop recording' }));

    expect(await screen.findByText('मेरी पेंशन बंद है')).toHaveAttribute('lang', 'hi');
    expect(screen.getByText('My pension has stopped')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Listen' }));
    await waitFor(() => {
      expect(spoken).toEqual(['मेरी पेंशन बंद है']);
    });
  });

  it('explains a blocked microphone', async () => {
    await renderTalk({ getUserMediaError: domError('NotAllowedError') });

    await userEvent.click(screen.getByRole('button', { name: 'Start recording' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Microphone access is blocked');
  });

  it('offers typing for languages without voice input', async () => {
    await renderTalk();

    await userEvent.selectOptions(screen.getByLabelText('Language you will speak'), 'sat');

    expect(screen.getByText(/Please type instead/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Start recording' })).not.toBeInTheDocument();
  });

  it.each([
    [500, 'could not understand the recording'],
    [429, "used today's AI help"],
  ])('explains an upload failure (%s)', async (status, message) => {
    await renderTalk({ transcribeStatus: status });

    await userEvent.click(screen.getByRole('button', { name: 'Start recording' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Stop recording' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(message);
  });

  it('shows the prompt before recording', async () => {
    await renderTalk();

    expect(screen.getByRole('status')).toHaveTextContent('Press the button and speak');
  });
});

describe('useRecorder auto-stop', () => {
  it('tells the citizen when the one-minute limit stopped the recording', async () => {
    mockApi({
      'GET /api/languages/': () => jsonResponse(LANGUAGES),
      'POST /api/transcribe/': () => jsonResponse(TRANSCRIPT),
    });
    const audio = fakeAudio();
    renderWithProviders(<TalkPage audioDeps={audio.deps} />, { client: await signedInClient() });
    await screen.findByRole('option', { name: /हिन्दी/ });

    await userEvent.click(screen.getByRole('button', { name: 'Start recording' }));
    await screen.findByRole('button', { name: 'Stop recording' });
    audio.fireTimer();

    expect(await screen.findByText(/stopped at one minute/)).toBeInTheDocument();
    expect(await screen.findByText('मेरी पेंशन बंद है')).toBeInTheDocument();
    vi.restoreAllMocks();
  });
});
