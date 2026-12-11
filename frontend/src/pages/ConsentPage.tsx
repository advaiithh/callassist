import { useState, type JSX } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';

import { ListenButton, StepHeader } from '../components/FlowParts';
import { acceptNotice } from '../lib/account';
import { useAuth } from '../lib/AuthProvider';
import { useFlow } from '../lib/flow';

const POINTS = ['what', 'who', 'why', 'voice', 'free', 'send', 'delete'] as const;

/**
 * The privacy notice in plain words, in the chosen language, read aloud on
 * request. Agreeing records the notice version and language (DPDP readiness).
 */
export function ConsentPage(): JSX.Element {
  const { t, i18n } = useTranslation();
  const flow = useFlow();
  const { status, client } = useAuth();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const shownIn = i18n.language;
  const notice = [t('consent.intro'), ...POINTS.map((point) => t(`consent.${point}`))].join(' ');

  const agree = async (): Promise<void> => {
    setBusy(true);
    setFailed(false);
    try {
      if (status !== 'signedIn') {
        if (!client) {
          throw new Error('Sign-in is not ready yet');
        }
        await client.signInAsGuest();
      }
      flow.acceptNotice(await acceptNotice(shownIn));
      void navigate('/talk');
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section aria-labelledby="consent-heading" className="flex flex-col gap-5">
      <StepHeader step="consent" />
      <h1 id="consent-heading" className="text-2xl font-bold">
        {t('consent.heading')}
      </h1>
      <p className="text-lg">{t('consent.intro')}</p>
      <ListenButton text={notice} language={shownIn} />

      <ul className="space-y-3">
        {POINTS.map((point) => (
          <li key={point} className="rounded-xl border border-slate-200 bg-white p-4 text-lg">
            {t(`consent.${point}`)}
          </li>
        ))}
      </ul>

      {status !== 'signedIn' && (
        <div className="rounded-xl border-2 border-amber-600 bg-amber-50 p-4 text-amber-950">
          <p>{t('consent.signedOut')}</p>
          <Link
            to="/signin"
            state={{ from: '/consent' }}
            className="mt-2 inline-flex min-h-12 items-center font-semibold underline underline-offset-4"
          >
            {t('consent.signIn')}
          </Link>
        </div>
      )}

      {failed && (
        <p role="alert" className="rounded-lg border-2 border-red-700 bg-red-50 p-3 text-red-900">
          {t('consent.failed')}
        </p>
      )}

      <button
        type="button"
        disabled={busy || status === 'loading'}
        onClick={() => void agree()}
        className="min-h-14 rounded-xl bg-slate-900 px-5 text-lg font-semibold text-white hover:bg-slate-700 disabled:opacity-60"
      >
        {busy ? t('consent.agreeing') : t('consent.agree')}
      </button>
    </section>
  );
}
