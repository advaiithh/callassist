import type { JSX } from 'react';
import { useTranslation } from 'react-i18next';

import { useHealth } from '../lib/health';

/** Landing page: the product promise plus a live backend status check. */
export function HomePage(): JSX.Element {
  const { t } = useTranslation();

  return (
    <div className="flex flex-col gap-8">
      <header>
        <h1 className="text-3xl font-bold tracking-tight">{t('app.name')}</h1>
        <p className="mt-3 text-lg leading-relaxed text-slate-700">{t('app.tagline')}</p>
      </header>

      <section
        aria-labelledby="status-heading"
        className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
      >
        <h2
          id="status-heading"
          className="text-sm font-semibold uppercase tracking-wide text-slate-600"
        >
          {t('home.statusHeading')}
        </h2>
        <BackendStatus />
      </section>
      <p className="text-slate-700">{t('home.earlyBuild')}</p>
    </div>
  );
}

function BackendStatus(): JSX.Element {
  const { t } = useTranslation();
  const health = useHealth();

  if (health.isPending || (health.isError && health.isFetching)) {
    return (
      <p role="status" className="mt-3 text-lg">
        {t('home.backendChecking')}
      </p>
    );
  }

  if (health.isError) {
    return (
      <div className="mt-3">
        <p role="status" className="text-lg font-semibold text-red-800">
          {t('home.backendUnreachable')}
        </p>
        <button
          type="button"
          onClick={() => void health.refetch()}
          className="mt-4 min-h-12 rounded-xl bg-slate-900 px-5 text-base font-semibold text-white hover:bg-slate-700 focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-slate-900"
        >
          {t('home.retry')}
        </button>
      </div>
    );
  }

  return (
    <div className="mt-3">
      <p role="status" className="text-lg font-semibold text-emerald-800">
        {t('home.backendStatus', { status: health.data.status })}
      </p>
      <ul className="mt-2 space-y-1 text-slate-700">
        <li>{t('home.aiMode', { mode: health.data.ai_mode })}</li>
        <li>{t('home.version', { version: health.data.version })}</li>
      </ul>
    </div>
  );
}
