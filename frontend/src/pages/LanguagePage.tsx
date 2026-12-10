import { useState, type JSX } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';

import { StepHeader } from '../components/FlowParts';
import { isUiLanguage, setUiLanguage } from '../i18n';
import { useDevices } from '../lib/devices';
import { useFlow } from '../lib/flow';
import { useHealth } from '../lib/health';
import { UI_LANGUAGES } from '../lib/languages';
import { useLanguages } from '../lib/speech';

/** Start here: pick a language by its own script, hear a greeting, then go on. */
export function LanguagePage(): JSX.Element {
  const { t } = useTranslation();
  const flow = useFlow();
  const navigate = useNavigate();
  const { speechOutput } = useDevices();
  const languages = useLanguages();
  const [other, setOther] = useState('');
  const others = (languages.data ?? []).filter((language) => !isUiLanguage(language.code));

  const choose = (code: string): void => {
    flow.chooseLanguage(code);
    void setUiLanguage(code);
    void navigate('/consent');
  };

  return (
    <div className="flex flex-col gap-8">
      <header>
        <h1 className="text-3xl font-bold tracking-tight">{t('app.name')}</h1>
        <p className="mt-3 text-lg leading-relaxed text-slate-700">{t('app.tagline')}</p>
      </header>

      <section aria-labelledby="language-heading">
        <StepHeader step="language" />
        <h2 id="language-heading" className="text-2xl font-bold">
          {t('language.heading')}
        </h2>
        <p className="mt-1 text-slate-700">{t('language.intro')}</p>

        <ul className="mt-4 grid grid-cols-1 gap-3 min-[400px]:grid-cols-2">
          {UI_LANGUAGES.map((language) => (
            <li
              key={language.code}
              className="flex items-stretch overflow-hidden rounded-2xl border-2 border-slate-300 bg-white shadow-sm focus-within:border-slate-900"
            >
              <button
                type="button"
                onClick={() => {
                  choose(language.code);
                }}
                className="flex min-h-16 flex-1 flex-col items-start justify-center px-4 py-2 text-left hover:bg-slate-100"
              >
                <span lang={language.code} className="text-2xl font-bold">
                  {language.nativeName}
                </span>
                {language.code !== 'en' && (
                  <span lang="en" className="text-sm text-slate-700">
                    {language.name}
                  </span>
                )}
              </button>
              <button
                type="button"
                aria-label={t('language.hear', { name: language.name })}
                onClick={() => {
                  speechOutput.speakWithBrowser(language.greeting, language.code);
                }}
                className="flex min-h-16 w-14 items-center justify-center border-l-2 border-slate-200 hover:bg-slate-100"
              >
                <svg aria-hidden="true" viewBox="0 0 24 24" className="size-6" fill="currentColor">
                  <path d="M3 9v6h4l5 5V4L7 9H3Zm13.5 3A4.5 4.5 0 0 0 14 8v8a4.47 4.47 0 0 0 2.5-4ZM14 3.23v2.06a7 7 0 0 1 0 13.42v2.06A9 9 0 0 0 14 3.23Z" />
                </svg>
              </button>
            </li>
          ))}
        </ul>

        {others.length > 0 && (
          <div className="mt-6 rounded-2xl border border-slate-200 bg-white p-4">
            <label htmlFor="other-language" className="block font-semibold">
              {t('language.other')}
            </label>
            <p id="other-language-hint" className="text-sm text-slate-700">
              {t('language.otherHint')}
            </p>
            <div className="mt-2 flex flex-col gap-2 sm:flex-row">
              <select
                id="other-language"
                aria-describedby="other-language-hint"
                value={other}
                onChange={(event) => {
                  setOther(event.target.value);
                }}
                className="min-h-12 flex-1 rounded-lg border-2 border-slate-400 bg-white px-3 text-lg"
              >
                <option value="">—</option>
                {others.map((language) => (
                  <option key={language.code} value={language.code}>
                    {language.native_name} ({language.name})
                  </option>
                ))}
              </select>
              <button
                type="button"
                disabled={!other}
                onClick={() => {
                  choose(other);
                }}
                className="min-h-12 rounded-xl bg-slate-900 px-5 font-semibold text-white hover:bg-slate-700 disabled:opacity-60"
              >
                {t('language.useOther')}
              </button>
            </div>
          </div>
        )}
      </section>

      <BackendStatus />
    </div>
  );
}

/** A small live status line: useful to the owner, harmless to citizens. */
function BackendStatus(): JSX.Element {
  const { t } = useTranslation();
  const health = useHealth();

  let body: JSX.Element;
  if (health.isPending || (health.isError && health.isFetching)) {
    body = <p role="status">{t('home.backendChecking')}</p>;
  } else if (health.isError) {
    body = (
      <div className="flex flex-wrap items-center gap-3">
        <p role="status" className="font-semibold text-red-800">
          {t('home.backendUnreachable')}
        </p>
        <button
          type="button"
          onClick={() => void health.refetch()}
          className="min-h-12 rounded-xl border-2 border-slate-400 px-4 font-semibold hover:bg-slate-100"
        >
          {t('home.retry')}
        </button>
      </div>
    );
  } else {
    body = (
      <p role="status">
        <span className="font-semibold text-emerald-800">
          {t('home.backendStatus', { status: health.data.status })}
        </span>
        {' · '}
        {t('home.aiMode', { mode: health.data.ai_mode })}
        {' · '}
        {t('home.version', { version: health.data.version })}
      </p>
    );
  }

  return (
    <section aria-labelledby="status-heading" className="text-sm text-slate-700">
      <h2 id="status-heading" className="font-semibold uppercase tracking-wide">
        {t('home.statusHeading')}
      </h2>
      {body}
    </section>
  );
}
