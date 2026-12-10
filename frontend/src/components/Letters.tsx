import { useState, type JSX } from 'react';
import { useTranslation } from 'react-i18next';

import type { DraftDocument } from '../lib/conversation';
import { ListenButton } from './FlowParts';

/** The portal limit (RTI Online accepts 3,000 characters). */
const PORTAL_LIMIT = 3000;

interface DocumentViewProps {
  document: DraftDocument;
  /** The citizen's language: the native letter is shown when it is not English. */
  language: string;
  portalUrl: string | null;
  idPrefix: string;
}

/** One document: portal text to copy, the official portal, and the letters to print. */
export function DocumentView({
  document,
  language,
  portalUrl,
  idPrefix: prefix,
}: DocumentViewProps): JSX.Element {
  const { t } = useTranslation();
  const [copy, setCopy] = useState<'idle' | 'copied' | 'failed'>('idle');
  const native = language !== 'en';

  const copyText = async (): Promise<void> => {
    try {
      await navigator.clipboard.writeText(document.english_portal);
      setCopy('copied');
    } catch {
      setCopy('failed');
    }
  };

  return (
    <article aria-labelledby={`${prefix}-title`} className="flex flex-col gap-4">
      <h2 id={`${prefix}-title`} className="text-xl font-bold print:hidden">
        {t(`caseKind.${document.kind}`)}
        <span lang="en" className="block text-base font-normal text-slate-700">
          {document.title}
        </span>
      </h2>

      <div className="rounded-2xl border-2 border-slate-300 bg-white p-4 print:hidden">
        <label htmlFor={`${prefix}-portal`} className="block font-semibold">
          {t('output.portalText')}
        </label>
        <textarea
          id={`${prefix}-portal`}
          readOnly
          lang="en"
          rows={8}
          value={document.english_portal}
          aria-describedby={`${prefix}-count`}
          className="mt-1 w-full rounded-lg border-2 border-slate-400 p-2"
        />
        <p id={`${prefix}-count`} className="text-sm text-slate-700">
          {t('output.characters', { count: document.portal_length })}
          {document.portal_length > PORTAL_LIMIT && ' ⚠'}
        </p>
        {document.needs_pdf_attachment && (
          <p className="mt-2 rounded-lg border-2 border-amber-600 bg-amber-50 p-2 text-amber-950">
            <span aria-hidden="true">⚠ </span>
            {t('output.attachPdf')}
          </p>
        )}
        <div className="mt-3 flex flex-col gap-2 sm:flex-row">
          <button
            type="button"
            onClick={() => void copyText()}
            className="min-h-12 rounded-xl bg-slate-900 px-5 font-semibold text-white hover:bg-slate-700"
          >
            {copy === 'copied' ? `✓ ${t('output.copied')}` : t('output.copy')}
          </button>
          {portalUrl && (
            <a
              href={portalUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex min-h-12 items-center justify-center rounded-xl border-2 border-slate-900 px-5 font-semibold hover:bg-slate-100"
            >
              {t('output.openPortal')}
              <span aria-hidden="true"> ↗</span>
            </a>
          )}
        </div>
        <p role="status" className="mt-1 min-h-6 text-sm">
          {copy === 'failed' && t('output.copyFailed')}
        </p>
      </div>

      {native && (
        <Letter heading={t('output.native')} text={document.native_full} language={language} />
      )}
      <Letter heading={t('output.english')} text={document.english_full} language="en" />
    </article>
  );
}

function Letter({
  heading,
  text,
  language,
}: {
  heading: string;
  text: string;
  language: string;
}): JSX.Element {
  const { t } = useTranslation();
  return (
    <section className="letter rounded-2xl border-2 border-slate-300 bg-white p-4 print:border-0 print:p-0">
      <div className="flex flex-wrap items-center justify-between gap-2 print:hidden">
        <h3 className="text-lg font-bold">{heading}</h3>
        <ListenButton text={text} language={language} />
      </div>
      <pre lang={language} className="mt-3 font-sans text-base whitespace-pre-wrap">
        {text}
      </pre>
      <div className="signature mt-12 hidden w-64 border-t-2 border-slate-900 pt-1 print:block">
        {t('output.signature')}
      </div>
    </section>
  );
}
