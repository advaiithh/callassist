import { useQuery, type UseQueryResult } from '@tanstack/react-query';
import { z } from 'zod';

import { ApiError, apiFetch, apiRequest } from './api';

/** Longest recording the server accepts (MAX_AUDIO_SECONDS). */
export const MAX_RECORDING_SECONDS = 60;

const transcriptionSchema = z.object({
  transcript: z.string(),
  english: z.string(),
  language: z.string(),
  provider: z.string(),
});
export type Transcription = z.infer<typeof transcriptionSchema>;

const languageSchema = z.object({
  code: z.string(),
  name: z.string(),
  native_name: z.string(),
  script: z.string(),
  direction: z.enum(['ltr', 'rtl']),
  noto_font: z.string(),
  voice_input: z.boolean(),
  voice_output: z.boolean(),
});
export type Language = z.infer<typeof languageSchema>;

const languagesSchema = z.object({ languages: z.array(languageSchema) });

/** Upload a 16 kHz WAV and get the transcript plus its English translation. */
export function transcribe(wav: Blob, language: string): Promise<Transcription> {
  const form = new FormData();
  form.append('audio', wav, 'note.wav');
  form.append('language', language);
  return apiRequest('/api/transcribe/', transcriptionSchema, { method: 'POST', body: form });
}

export function useLanguages(): UseQueryResult<Language[]> {
  return useQuery({
    queryKey: ['languages'],
    queryFn: async ({ signal }) =>
      (await apiRequest('/api/languages/', languagesSchema, { signal })).languages,
    staleTime: Infinity,
  });
}

export interface SpeechOutput {
  playWav(blob: Blob): Promise<void>;
  speakWithBrowser(text: string, language: string): boolean;
  /** True when the phone has its own voice for this language (free, offline, unlimited). */
  hasVoice?(language: string): boolean;
}

/** Real playback: an <audio> element for WAV, speechSynthesis for the fallback. */
export const browserSpeechOutput: SpeechOutput = {
  async playWav(blob) {
    const url = URL.createObjectURL(blob);
    try {
      await new Audio(url).play();
    } finally {
      setTimeout(() => {
        URL.revokeObjectURL(url);
      }, 60_000);
    }
  },
  hasVoice(language) {
    if (!('speechSynthesis' in window)) {
      return false;
    }
    const wanted = language.toLowerCase();
    return window.speechSynthesis
      .getVoices()
      .some((voice) => voice.lang.toLowerCase().replace('_', '-').split('-')[0] === wanted);
  },
  speakWithBrowser(text, language) {
    if (!('speechSynthesis' in window)) {
      return false;
    }
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = language === 'en' ? 'en-IN' : `${language}-IN`;
    window.speechSynthesis.speak(utterance);
    return true;
  },
};

/**
 * Read `text` aloud: the phone's own voice when it has one for the language
 * (free and offline), otherwise server audio, otherwise any browser voice.
 * Returns how it was spoken, or `none` if nothing works.
 */
export async function speak(
  text: string,
  language: string,
  output: SpeechOutput = browserSpeechOutput,
): Promise<'server' | 'browser' | 'none'> {
  if (output.hasVoice?.(language) && output.speakWithBrowser(text, language)) {
    return 'browser';
  }
  const response = await apiFetch('/api/speak/', { method: 'POST', body: { text, language } });
  if (!response.ok) {
    throw new ApiError(`/api/speak/ answered HTTP ${response.status}`, response.status);
  }
  if (response.headers.get('Content-Type')?.startsWith('audio/')) {
    await output.playWav(await response.blob());
    return 'server';
  }
  return output.speakWithBrowser(text, language) ? 'browser' : 'none';
}
