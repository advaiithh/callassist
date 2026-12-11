import { afterEach, describe, expect, it, vi } from 'vitest';

import { browserSpeechOutput, speak, transcribe, type SpeechOutput } from '../../src/lib/speech';
import { jsonResponse } from './helpers';

function output(): SpeechOutput & { played: Blob[]; spoken: string[] } {
  const played: Blob[] = [];
  const spoken: string[] = [];
  return {
    played,
    spoken,
    playWav: (blob) => {
      played.push(blob);
      return Promise.resolve();
    },
    speakWithBrowser: (text) => {
      spoken.push(text);
      return true;
    },
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('transcribe', () => {
  it('uploads the WAV and language as multipart form data', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(
        jsonResponse({ transcript: 'नमस्ते', english: 'Hello', language: 'hi', provider: 'fake' }),
      );
    vi.stubGlobal('fetch', fetchMock);

    const result = await transcribe(new Blob(['RIFF'], { type: 'audio/wav' }), 'hi');

    expect(result.english).toBe('Hello');
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe('/api/transcribe/');
    expect(init.method).toBe('POST');
    const body = init.body as FormData;
    expect(body).toBeInstanceOf(FormData);
    expect(body.get('language')).toBe('hi');
    expect(body.get('audio')).toBeInstanceOf(Blob);
    expect(new Headers(init.headers).has('Content-Type')).toBe(false);
  });
});

describe('speak', () => {
  it('plays server audio when the language is supported', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValue(
          new Response(new Blob(['RIFF']), { headers: { 'Content-Type': 'audio/wav' } }),
        ),
    );
    const out = output();

    await expect(speak('नमस्ते', 'hi', out)).resolves.toBe('server');
    expect(out.played).toHaveLength(1);
  });

  it("falls back to the phone's own voice", async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ fallback: 'browser' })));
    const out = output();

    await expect(speak('வணக்கம்', 'ta', out)).resolves.toBe('browser');
    expect(out.spoken).toEqual(['வணக்கம்']);
  });

  it('reports when no voice is available at all', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ fallback: 'browser' })));

    await expect(
      speak('x', 'sat', { playWav: () => Promise.resolve(), speakWithBrowser: () => false }),
    ).resolves.toBe('none');
  });

  it("uses the phone's own voice first, without calling the server", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
    const out = { ...output(), hasVoice: (language: string) => language === 'hi' };

    await expect(speak('नमस्ते', 'hi', out)).resolves.toBe('browser');
    expect(out.spoken).toEqual(['नमस्ते']);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('throws on server errors', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ detail: 'x' }, 429)));

    await expect(speak('x', 'hi', output())).rejects.toMatchObject({ status: 429 });
  });
});

describe('browserSpeechOutput', () => {
  it('speaks with an Indian locale and cancels anything already speaking', () => {
    const speakMock = vi.fn();
    const cancel = vi.fn();
    vi.stubGlobal('speechSynthesis', { speak: speakMock, cancel });
    vi.stubGlobal(
      'SpeechSynthesisUtterance',
      class {
        lang = '';
        text: string;
        constructor(text: string) {
          this.text = text;
        }
      },
    );

    expect(browserSpeechOutput.speakWithBrowser('नमस्ते', 'hi')).toBe(true);
    expect(browserSpeechOutput.speakWithBrowser('Hello', 'en')).toBe(true);

    expect(cancel).toHaveBeenCalledTimes(2);
    const [[hindi], [english]] = speakMock.mock.calls as [[{ lang: string }], [{ lang: string }]];
    expect(hindi.lang).toBe('hi-IN');
    expect(english.lang).toBe('en-IN');
  });

  it("knows which languages the phone's voices cover", () => {
    vi.stubGlobal('speechSynthesis', {
      getVoices: () => [{ lang: 'hi-IN' }, { lang: 'en_GB' }],
    });

    expect(browserSpeechOutput.hasVoice?.('hi')).toBe(true);
    expect(browserSpeechOutput.hasVoice?.('en')).toBe(true);
    expect(browserSpeechOutput.hasVoice?.('ta')).toBe(false);
  });

  it('says so when the browser cannot speak', () => {
    expect(browserSpeechOutput.hasVoice?.('hi')).toBe(false);
    const descriptor = Object.getOwnPropertyDescriptor(window, 'speechSynthesis');
    // jsdom has no speechSynthesis by default
    expect(descriptor).toBeUndefined();
    expect(browserSpeechOutput.speakWithBrowser('x', 'hi')).toBe(false);
  });

  it('plays WAV audio through an audio element', async () => {
    const play = vi.fn().mockResolvedValue(undefined);
    vi.stubGlobal(
      'Audio',
      class {
        src: string;
        play = play;
        constructor(src: string) {
          this.src = src;
        }
      },
    );
    URL.createObjectURL = vi.fn(() => 'blob:test');
    URL.revokeObjectURL = vi.fn();

    await browserSpeechOutput.playWav(new Blob(['RIFF']));

    expect(play).toHaveBeenCalledOnce();
  });
});
