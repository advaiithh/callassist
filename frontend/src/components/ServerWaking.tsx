import { useEffect, useState, type JSX } from 'react';
import { useTranslation } from 'react-i18next';

import { useHealth } from '../lib/health';

/** A free Render backend sleeps when idle and takes about a minute to wake. */
export const EXPECTED_WAKE_MS = 60_000;

interface ServerWakingProps {
  /** Show the notice once the first health check has taken this long. */
  slowAfterMs?: number;
}

/**
 * "Starting the server, about a minute", with progress, while the backend
 * wakes. Retrying is automatic (see the health query defaults in `main.tsx`);
 * nothing shows when the server answers quickly.
 */
export function ServerWaking({ slowAfterMs = 2500 }: ServerWakingProps): JSX.Element | null {
  const { t } = useTranslation();
  const health = useHealth();
  const [elapsed, setElapsed] = useState(0);
  const waiting = health.isPending;

  useEffect(() => {
    if (!waiting) {
      return;
    }
    const started = Date.now();
    const timer = setInterval(() => {
      setElapsed(Date.now() - started);
    }, 500);
    return () => {
      clearInterval(timer);
    };
  }, [waiting]);

  if (health.isError && !health.isFetching) {
    return (
      <div
        role="alert"
        className="my-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border-2 border-red-700 bg-red-50 p-3 text-red-900"
      >
        <span>{t('server.down')}</span>
        <button
          type="button"
          onClick={() => void health.refetch()}
          className="min-h-12 rounded-xl bg-red-800 px-4 font-semibold text-white hover:bg-red-700"
        >
          {t('server.retry')}
        </button>
      </div>
    );
  }

  if (!waiting || (elapsed < slowAfterMs && health.failureCount === 0)) {
    return null;
  }

  const percent = Math.round(Math.min(0.95, elapsed / EXPECTED_WAKE_MS) * 100);
  return (
    <div
      role="status"
      className="my-3 rounded-xl border-2 border-amber-600 bg-amber-50 p-3 text-amber-950"
    >
      <p className="font-semibold">{t('server.waking')}</p>
      <progress
        value={percent}
        max={100}
        aria-label={t('server.progress')}
        className="mt-2 h-3 w-full accent-amber-700"
      />
    </div>
  );
}
