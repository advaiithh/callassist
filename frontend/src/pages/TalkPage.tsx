import { useState, type JSX } from 'react';
import { useTranslation } from 'react-i18next';

import { LevelMeter, MicButton } from '../components/MicButton';
import { ApiError } from '../lib/api';
import type { AudioDeps } from '../lib/audio';
import {
  MAX_RECORDING_SECONDS,
  speak,
  transcribe,
  useLanguages,
  type Language,
  type SpeechOutput,
  type Transcription,
} from '../lib/speech';
import { useRecorder } from '../lib/useRecorder';
import { formatSeconds } from '../lib/wav';

interface TalkPageProps {
  /** Injected in tests; the browser's real APIs otherwise. */
  audioDeps?: AudioDeps;
  speechOutput?: SpeechOutput;
}

type Problem =
  'permission-denied' | 'no-microphone' | 'unsupported' | 'failed' | 'upload' | 'limit';

/** Speak in your language and see what was understood, in your script and in English. */
export function TalkPage({ audioDeps, speechOutput }: TalkPageProps): JSX.Element {
  const { t } = useTranslation();
  const languages = useLanguages();
  const [language, setLanguage] = useState('hi');
  const [result, setResult] = useState<Transcription | null>(null);
  const [uploading, setUploading] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);

  const onRecorded = (wav: Blob): void => {
    setUploading(true);
    setProblem(null);
    transcribe(wav, language)
      .then(setResult)
      .catch((error: unknown) => {
        setProblem(error instanceof ApiError && error.status === 429 ? 'limit' : 'upload');
      })
      .finally(() => {
        setUploading(false);
      });
  };
  const recorder = useRecorder(MAX_RECORDING_SECONDS, onRecorded, audioDeps);
  const recording = recorder.status === 'recording';
  const busy = recorder.status === 'requesting' || recorder.status === 'processing' || uploading;
  const shownProblem: Problem | null = recorder.error ?? problem;
  const selected: Language | undefined = languages.data?.find((item) => item.code === language);

  const onPress = (): void => {
    if (recording) {
      void recorder.stop();
    } else {
      setResult(null);
      setProblem(null);
      void recorder.start();
    }
  };

  return (
    <section aria-labelledby="talk-heading" className="flex flex-col gap-6">
      <h1 id="talk-heading" className="text-2xl font-bold">
        {t('talk.heading')}
      </h1>

      <div>
        <label htmlFor="talk-language" className="block font-medium">
          {t('talk.language')}
        </label>
        <select
          id="talk-language"
          value={language}
          disabled={recording || busy}
          onChange={(event) => {
            setLanguage(event.target.value);
            setResult(null);
          }}
          className="mt-1 min-h-12 w-full rounded-lg border border-slate-400 bg-white px-3 text-lg"
        >
          {(languages.data ?? []).map((item) => (
            <option key={item.code} value={item.code} lang={item.code}>
              {item.native_name} ({item.name})
            </option>
          ))}
        </select>
      </div>

      {selected && !selected.voice_input ? (
        <p className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-amber-900">
          {t('talk.typeInstead')}
        </p>
      ) : (
        <div className="flex flex-col items-center gap-4">
          <MicButton recording={recording} disabled={busy} onPress={onPress} />
          {recording && <LevelMeter level={recorder.level} />}
          <p role="status" className="min-h-7 text-lg">
            {recording &&
              t('talk.listening', {
                elapsed: formatSeconds(recorder.elapsed),
                limit: formatSeconds(MAX_RECORDING_SECONDS),
              })}
            {busy && !recording && t('talk.working')}
            {!recording && !busy && !result && !shownProblem && t('talk.prompt')}
          </p>
          {recorder.hitLimit && <p className="text-slate-700">{t('talk.hitLimit')}</p>}
        </div>
      )}

      {shownProblem && (
        <p role="alert" className="rounded-lg border border-red-300 bg-red-50 p-3 text-red-900">
          {t(`talk.problem.${shownProblem}`)}
        </p>
      )}

      {result && (
        <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div>
            <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-600">
              {t('talk.youSaid')}
            </h2>
            <p lang={result.language} dir={selected?.direction ?? 'auto'} className="mt-1 text-lg">
              {result.transcript}
            </p>
          </div>
          <div>
            <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-600">
              {t('talk.inEnglish')}
            </h2>
            <p lang="en" className="mt-1">
              {result.english}
            </p>
          </div>
          <button
            type="button"
            onClick={() => void speak(result.transcript, result.language, speechOutput)}
            className="min-h-12 rounded-xl border border-slate-300 px-5 font-semibold hover:bg-slate-100"
          >
            {t('talk.listen')}
          </button>
        </div>
      )}
    </section>
  );
}
