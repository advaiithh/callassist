import type { JSX } from 'react';
import { useTranslation } from 'react-i18next';

interface MicButtonProps {
  recording: boolean;
  disabled?: boolean;
  onPress: () => void;
}

/** A large, high-contrast record/stop button (well over the 48 px tap target). */
export function MicButton({ recording, disabled = false, onPress }: MicButtonProps): JSX.Element {
  const { t } = useTranslation();
  const label = recording ? t('talk.stop') : t('talk.record');
  return (
    <button
      type="button"
      onClick={onPress}
      disabled={disabled}
      aria-pressed={recording}
      className={`flex size-28 items-center justify-center rounded-full text-white shadow-lg focus-visible:outline-4 focus-visible:outline-offset-4 focus-visible:outline-slate-900 disabled:opacity-50 ${
        recording ? 'bg-red-700 hover:bg-red-800' : 'bg-slate-900 hover:bg-slate-700'
      }`}
    >
      <svg aria-hidden="true" viewBox="0 0 24 24" className="size-12" fill="currentColor">
        {recording ? (
          <rect x="6" y="6" width="12" height="12" rx="2" />
        ) : (
          <path d="M12 15a3 3 0 0 0 3-3V6a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3Zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.92V21h2v-2.08A7 7 0 0 0 19 12h-2Z" />
        )}
      </svg>
      <span className="sr-only">{label}</span>
    </button>
  );
}

/** A visual loudness bar. Purely decorative: the timer text carries the information. */
export function LevelMeter({ level }: { level: number }): JSX.Element {
  return (
    <div aria-hidden="true" className="h-3 w-48 overflow-hidden rounded-full bg-slate-200">
      <div
        className="h-full rounded-full bg-emerald-600 transition-[width] duration-100"
        style={{ width: `${Math.round(Math.min(1, Math.max(0, level)) * 100)}%` }}
      />
    </div>
  );
}
