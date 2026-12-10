import { useState, type JSX, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Navigate } from 'react-router';

import { useDevices } from '../lib/devices';
import { useFlow } from '../lib/flow';
import { FLOW_STEPS, type FlowStep } from '../lib/flowState';
import { speak } from '../lib/speech';

/** "Step 3 of 6: Your problem", in text (never colour alone) plus a simple bar. */
export function StepHeader({ step }: { step: FlowStep }): JSX.Element {
  const { t } = useTranslation();
  const current = FLOW_STEPS.indexOf(step) + 1;
  return (
    <div className="mb-4">
      <p className="text-sm font-semibold text-slate-700">
        {t('steps.label', { current, total: FLOW_STEPS.length, name: t(`steps.${step}`) })}
      </p>
      <div aria-hidden="true" className="mt-1 flex gap-1">
        {FLOW_STEPS.map((name, index) => (
          <span
            key={name}
            className={`h-1.5 flex-1 rounded-full ${index < current ? 'bg-slate-900' : 'bg-slate-300'} forced-colors:border`}
          />
        ))}
      </div>
    </div>
  );
}

/** The notice every output carries. */
export function Disclaimer(): JSX.Element {
  const { t } = useTranslation();
  return (
    <p
      role="note"
      className="rounded-xl border-2 border-slate-400 bg-white p-3 text-slate-800 print:border-slate-900"
    >
      <span aria-hidden="true">⚖️ </span>
      {t('disclaimer')}
    </p>
  );
}

interface ListenButtonProps {
  text: string;
  language: string;
  label?: string;
}

/** Reads `text` aloud: server voice where supported, else the phone's own voice. */
export function ListenButton({ text, language, label }: ListenButtonProps): JSX.Element {
  const { t } = useTranslation();
  const { speechOutput } = useDevices();
  const [busy, setBusy] = useState(false);
  return (
    <button
      type="button"
      disabled={busy || !text}
      onClick={() => {
        setBusy(true);
        speak(text, language, speechOutput)
          .catch(() => speechOutput.speakWithBrowser(text, language))
          .finally(() => {
            setBusy(false);
          });
      }}
      className="inline-flex min-h-12 items-center gap-2 rounded-xl border-2 border-slate-400 bg-white px-4 font-semibold hover:bg-slate-100 disabled:opacity-60 print:hidden"
    >
      <svg aria-hidden="true" viewBox="0 0 24 24" className="size-6" fill="currentColor">
        <path d="M3 9v6h4l5 5V4L7 9H3Zm13.5 3A4.5 4.5 0 0 0 14 8v8a4.47 4.47 0 0 0 2.5-4ZM14 3.23v2.06a7 7 0 0 1 0 13.42v2.06A9 9 0 0 0 14 3.23Z" />
      </svg>
      {label ?? t('common.listen')}
    </button>
  );
}

/**
 * Keep the journey in order: no talking before a language and consent, no
 * review before a confirmed conversation, and so on.
 */
export function RequireStep({
  step,
  children,
}: {
  step: FlowStep;
  children: ReactNode;
}): JSX.Element {
  const { state } = useFlow();
  if (step !== 'language' && !state.language) {
    return <Navigate to="/" replace />;
  }
  if (step !== 'language' && step !== 'consent' && !state.noticeVersion) {
    return <Navigate to="/consent" replace />;
  }
  const confirmed = state.analysis?.session.state === 'CONFIRMING' && !state.analysis.excluded;
  if ((step === 'details' || step === 'review') && !confirmed && !state.drafts) {
    return <Navigate to="/talk" replace />;
  }
  if ((step === 'review' || step === 'output') && !state.drafts) {
    return <Navigate to={confirmed ? '/details' : '/talk'} replace />;
  }
  return <>{children}</>;
}
