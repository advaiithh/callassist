import { useState, type JSX } from 'react';
import { useTranslation } from 'react-i18next';

import {
  detectAddress,
  LocationError,
  type DetectedAddress,
  type LocationDeps,
} from '../lib/location';

interface LocationButtonProps {
  /** Called with the address OpenStreetMap found for the phone's position. */
  onFound: (found: DetectedAddress) => void;
  /** For tests: a fake position and lookup. */
  deps?: LocationDeps;
}

type Status =
  | { kind: 'idle' }
  | { kind: 'finding' }
  | { kind: 'found'; place: string }
  | { kind: 'failed'; problem: LocationError['problem'] };

/**
 * "Use my current location", with a just-in-time notice of where the
 * position goes. It runs only when the citizen taps it, and the phone asks
 * for permission the first time.
 */
export function LocationButton({ onFound, deps }: LocationButtonProps): JSX.Element {
  const { t } = useTranslation();
  const [status, setStatus] = useState<Status>({ kind: 'idle' });

  const locate = async (): Promise<void> => {
    setStatus({ kind: 'finding' });
    try {
      const found = await detectAddress(deps);
      onFound(found);
      setStatus({ kind: 'found', place: found.place || found.address });
    } catch (error) {
      setStatus({
        kind: 'failed',
        problem: error instanceof LocationError ? error.problem : 'lookupFailed',
      });
    }
  };

  return (
    <div className="flex flex-col gap-2 rounded-xl border-2 border-sky-700 bg-sky-50 p-3">
      <button
        type="button"
        disabled={status.kind === 'finding'}
        onClick={() => void locate()}
        className="min-h-12 rounded-xl bg-sky-800 px-5 font-semibold text-white hover:bg-sky-700 disabled:opacity-60"
      >
        <span aria-hidden="true">📍 </span>
        {status.kind === 'finding' ? t('location.finding') : t('location.use')}
      </button>
      <p className="text-sm text-slate-800">{t('location.notice')}</p>
      {status.kind === 'found' && (
        <p role="status" className="font-semibold text-emerald-900">
          {t('location.found', { place: status.place })}{' '}
          <span className="font-normal text-slate-700">{t('location.attribution')}</span>
        </p>
      )}
      {status.kind === 'failed' && (
        <p role="alert" className="font-semibold text-red-800">
          {t(status.problem === 'denied' ? 'location.denied' : 'location.failed')}
        </p>
      )}
    </div>
  );
}
