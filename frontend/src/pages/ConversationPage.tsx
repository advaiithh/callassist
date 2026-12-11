import { useEffect, useRef, useState, type FormEvent, type JSX } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';

import { ListenButton, StepHeader } from '../components/FlowParts';
import { LocationButton } from '../components/LocationButton';
import { LevelMeter, MicButton } from '../components/MicButton';
import { ApiError } from '../lib/api';
import { analyze, type AnalyzeResponse } from '../lib/conversation';
import { useDevices } from '../lib/devices';
import { useFlow } from '../lib/flow';
import { useOnline } from '../lib/offlineQueue';
import { MAX_RECORDING_SECONDS, speak, transcribe, useLanguages } from '../lib/speech';
import { useRecorder } from '../lib/useRecorder';
import { formatSeconds } from '../lib/wav';

type Problem =
  'permission-denied' | 'no-microphone' | 'unsupported' | 'failed' | 'upload' | 'limit' | 'analyze';

function problemFor(error: unknown, fallback: Problem): Problem {
  return error instanceof ApiError && error.status === 429 ? 'limit' : fallback;
}

/**
 * The conversation: speak or type, see each turn as a bubble, hear each
 * follow-up question, and confirm what was understood.
 */
export function ConversationPage(): JSX.Element {
  const { t } = useTranslation();
  const flow = useFlow();
  const navigate = useNavigate();
  const { audioDeps, speechOutput, recordingQueue } = useDevices();
  const online = useOnline();
  const languages = useLanguages();
  const language = flow.state.language ?? 'en';
  const voice = languages.data?.find((item) => item.code === language);
  const direction = voice?.direction ?? 'ltr';
  const analysis = flow.state.analysis;
  const finished = flow.state.drafts !== null;

  const [typed, setTyped] = useState('');
  const [working, setWorking] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [savedOffline, setSavedOffline] = useState(false);
  const [queued, setQueued] = useState(0);
  const [readAloud, setReadAloud] = useState(true);
  const sessionId = useRef<string | undefined>(analysis?.session.id);

  const sayQuestion = (text: string): void => {
    speak(text, language, speechOutput).catch(() => {
      speechOutput.speakWithBrowser(text, language);
    });
  };

  const submit = async (text: string, english?: string): Promise<AnalyzeResponse | null> => {
    flow.addTurn({ role: 'citizen', text, english: english ?? null, lang: language });
    setWorking(true);
    setProblem(null);
    try {
      const result = await analyze({
        text,
        language,
        ...(english ? { english } : {}),
        ...(sessionId.current ? { session_id: sessionId.current } : {}),
      });
      sessionId.current = result.session.id;
      flow.setAnalysis(result);
      const question = result.next_question;
      if (question) {
        flow.addTurn({
          role: 'assistant',
          text: question.text,
          english: question.text_en,
          lang: language,
        });
        if (readAloud) {
          sayQuestion(question.text);
        }
      }
      return result;
    } catch (error) {
      setProblem(problemFor(error, 'analyze'));
      return null;
    } finally {
      setWorking(false);
    }
  };

  const refreshQueued = async (): Promise<void> => {
    setQueued((await recordingQueue.list()).length);
  };

  const keepForLater = async (wav: Blob): Promise<void> => {
    await recordingQueue.add({
      id: `${Date.now()}-${Math.random().toString(36).slice(2)}`,
      language,
      wav,
      createdAt: Date.now(),
    });
    setSavedOffline(true);
    await refreshQueued();
  };

  const onRecorded = (wav: Blob): void => {
    setSavedOffline(false);
    if (!navigator.onLine) {
      void keepForLater(wav);
      return;
    }
    setWorking(true);
    setProblem(null);
    transcribe(wav, language)
      .then((heard) => submit(heard.transcript, heard.english))
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.status === null) {
          void keepForLater(wav);
        } else {
          setProblem(problemFor(error, 'upload'));
        }
      })
      .finally(() => {
        setWorking(false);
      });
  };

  // Send recordings kept while offline, oldest first, once the phone is back online.
  const submitRef = useRef(submit);
  useEffect(() => {
    submitRef.current = submit;
  });
  useEffect(() => {
    if (!online) {
      return;
    }
    const run = { cancelled: false };
    void (async () => {
      const items = await recordingQueue.list();
      setQueued(items.length);
      for (const item of items) {
        if (run.cancelled) {
          return;
        }
        try {
          const heard = await transcribe(item.wav, item.language);
          await recordingQueue.remove(item.id);
          setQueued((count) => Math.max(0, count - 1));
          await submitRef.current(heard.transcript, heard.english);
        } catch {
          return; // still unreachable: try again on the next "online" event
        }
      }
    })();
    return () => {
      run.cancelled = true;
    };
  }, [online, recordingQueue]);

  const recorder = useRecorder(MAX_RECORDING_SECONDS, onRecorded, audioDeps);
  const recording = recorder.status === 'recording';
  const busy = recorder.status === 'requesting' || recorder.status === 'processing' || working;
  const shownProblem: Problem | null = recorder.error ?? problem;

  const onPress = (): void => {
    if (recording) {
      void recorder.stop();
    } else {
      setProblem(null);
      setSavedOffline(false);
      void recorder.start();
    }
  };

  const onType = (event: FormEvent<HTMLFormElement>): void => {
    event.preventDefault();
    const text = typed.trim();
    if (text) {
      setTyped('');
      void submit(text);
    }
  };

  const startOver = (): void => {
    sessionId.current = undefined;
    setProblem(null);
    flow.restart();
  };

  const confirming = analysis?.session.state === 'CONFIRMING' && !analysis.excluded;
  const canTalk = !finished && !analysis?.excluded;

  return (
    <section aria-labelledby="talk-heading" className="flex flex-col gap-5">
      <StepHeader step="talk" />
      <h1 id="talk-heading" className="text-2xl font-bold">
        {t('talk.heading')}
      </h1>

      {!online && (
        <p
          role="status"
          className="rounded-xl border-2 border-amber-600 bg-amber-50 p-3 text-amber-950"
        >
          {t('offline.banner')}
        </p>
      )}
      {queued > 0 && <p role="status">{t('offline.queued', { count: queued })}</p>}

      {flow.state.turns.length > 0 && (
        <ol aria-live="polite" className="flex flex-col gap-3">
          {flow.state.turns.map((turn) => (
            <li
              key={turn.id}
              className={`max-w-[90%] rounded-2xl border-2 p-3 ${
                turn.role === 'citizen'
                  ? 'self-end border-slate-300 bg-white'
                  : 'self-start border-slate-900 bg-slate-100'
              }`}
            >
              <p className="text-sm font-semibold text-slate-700">
                {turn.role === 'citizen' ? t('talk.you') : t('talk.assistant')}
              </p>
              <p lang={turn.lang} dir={direction} className="mt-1 text-lg">
                {turn.text}
              </p>
              {turn.role === 'assistant' && (
                <div className="mt-2">
                  <ListenButton text={turn.text} language={turn.lang} />
                </div>
              )}
            </li>
          ))}
        </ol>
      )}

      {analysis?.excluded && (
        <div role="alert" className="rounded-2xl border-2 border-amber-600 bg-amber-50 p-4">
          <h2 className="text-lg font-bold">{t('talk.excluded')}</h2>
          <p lang="en" className="mt-1">
            {analysis.channel.reason}
          </p>
          {analysis.channel.portal_url && (
            <a
              href={analysis.channel.portal_url}
              target="_blank"
              rel="noopener noreferrer"
              className="mt-2 inline-flex min-h-12 items-center font-semibold underline underline-offset-4"
            >
              {t('talk.openChannel')}
            </a>
          )}
        </div>
      )}

      {confirming && !finished && (
        <div className="rounded-2xl border-2 border-slate-900 bg-white p-4 shadow-sm">
          <h2 className="text-lg font-bold">{t('talk.understood')}</h2>
          {analysis.extraction.request_type !== 'excluded' && (
            <p className="mt-1 font-semibold">
              {t(`caseKind.${analysis.extraction.request_type}`)}
            </p>
          )}
          <p lang="en" className="mt-1">
            {analysis.extraction.summary_en}
          </p>
          {analysis.channel.body && (
            <p className="mt-2">
              <span className="font-semibold">{t('talk.where')}: </span>
              <span lang="en">{analysis.channel.body}</span>
            </p>
          )}
          <button
            type="button"
            onClick={() => void navigate('/details')}
            className="mt-4 min-h-14 w-full rounded-xl bg-slate-900 px-5 text-lg font-semibold text-white hover:bg-slate-700"
          >
            {t('talk.continue')}
          </button>
          <p className="mt-2 text-slate-700">{t('talk.addMore')}</p>
        </div>
      )}

      {finished && (
        <div className="rounded-2xl border-2 border-slate-900 bg-white p-4">
          <p>{t('talk.problem.finished')}</p>
          <button
            type="button"
            onClick={() => void navigate('/review')}
            className="mt-3 min-h-12 rounded-xl bg-slate-900 px-5 font-semibold text-white hover:bg-slate-700"
          >
            {t('review.heading')}
          </button>
        </div>
      )}

      {shownProblem && (
        <div role="alert" className="rounded-lg border-2 border-red-700 bg-red-50 p-3 text-red-900">
          <p>{t(`talk.problem.${shownProblem}`)}</p>
        </div>
      )}
      {savedOffline && <p role="status">{t('offline.saved')}</p>}

      {canTalk && (
        <>
          {voice && !voice.voice_input ? (
            <p className="rounded-lg border-2 border-amber-600 bg-amber-50 p-3 text-amber-950">
              {t('talk.voiceUnavailable')}
            </p>
          ) : (
            <div className="flex flex-col items-center gap-3">
              <MicButton recording={recording} disabled={busy} onPress={onPress} />
              {recording && <LevelMeter level={recorder.level} />}
              <p role="status" className="min-h-7 text-center text-lg">
                {recording &&
                  t('talk.listening', {
                    elapsed: formatSeconds(recorder.elapsed),
                    limit: formatSeconds(MAX_RECORDING_SECONDS),
                  })}
                {busy && !recording && t('talk.working')}
                {!recording && !busy && flow.state.turns.length === 0 && t('talk.prompt')}
              </p>
              {recorder.hitLimit && <p className="text-slate-700">{t('talk.hitLimit')}</p>}
            </div>
          )}

          <form onSubmit={onType} className="flex flex-col gap-2">
            <label htmlFor="talk-typed" className="font-semibold">
              {t('talk.typeLabel')}
            </label>
            <textarea
              id="talk-typed"
              lang={language}
              dir={direction}
              rows={3}
              maxLength={5000}
              value={typed}
              onChange={(event) => {
                setTyped(event.target.value);
              }}
              className="rounded-lg border-2 border-slate-400 bg-white p-3 text-lg"
            />
            <button
              type="submit"
              disabled={busy || !typed.trim()}
              className="min-h-12 self-end rounded-xl bg-slate-900 px-6 font-semibold text-white hover:bg-slate-700 disabled:opacity-60"
            >
              {t('talk.send')}
            </button>
          </form>

          <LocationButton
            onFound={(found) => {
              flow.setLocation(found);
              const line = t('location.problemLine', { place: found.place || found.address });
              setTyped((current) =>
                current.trim()
                  ? `${current.trim()}
${line}`
                  : line,
              );
            }}
          />

          <label className="flex min-h-12 items-center gap-3">
            <input
              type="checkbox"
              checked={readAloud}
              onChange={(event) => {
                setReadAloud(event.target.checked);
              }}
              className="size-6"
            />
            {t('talk.readAloud')}
          </label>
        </>
      )}

      {(flow.state.turns.length > 0 || shownProblem) && (
        <button
          type="button"
          onClick={startOver}
          className="min-h-12 self-start rounded-xl border-2 border-slate-400 px-4 font-semibold hover:bg-slate-100"
        >
          {t('talk.startOver')}
        </button>
      )}
    </section>
  );
}
