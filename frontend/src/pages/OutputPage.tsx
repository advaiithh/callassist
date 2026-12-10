import { useState, type JSX } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';

import { Disclaimer, ListenButton, StepHeader } from '../components/FlowParts';
import { createCase } from '../lib/cases';
import type { DraftDocument, DraftResponse } from '../lib/conversation';
import { useFlow } from '../lib/flow';

/** The portal limit (RTI Online accepts 3,000 characters). */
const PORTAL_LIMIT = 3000;

/**
 * Hand-over: copy the portal text, open the official portal, print or save a
 * PDF, and save the case for deadline tracking. The citizen files it personally.
 */
export function OutputPage(): JSX.Element {
  const { t } = useTranslation();
  const flow = useFlow();
  const navigate = useNavigate();
  const drafts = flow.state.drafts;
  const [saving, setSaving] = useState(false);
  const [saveFailed, setSaveFailed] = useState(false);
  if (!drafts) {
    return <></>;
  }
  const saved = flow.state.savedCaseIds.length > 0;
  const extraction = flow.state.analysis?.extraction;

  const save = async (): Promise<void> => {
    setSaving(true);
    setSaveFailed(false);
    try {
      const created = await Promise.all(
        drafts.drafts.map((document) =>
          createCase({
            kind: document.kind,
            title: document.title.slice(0, 200),
            language: drafts.language,
            authority: drafts.authority,
            government_level: extraction?.government_level ?? 'unknown',
            state: extraction?.state ?? null,
            drafts: {
              english_portal: document.english_portal,
              english_full: document.english_full,
              native_full: document.native_full,
            },
            ...(flow.state.personalRef ? { personal_ref: flow.state.personalRef } : {}),
          }),
        ),
      );
      flow.markSaved(created.map((item) => item.id));
    } catch {
      setSaveFailed(true);
    } finally {
      setSaving(false);
    }
  };

  return (
    <section aria-labelledby="output-heading" className="flex flex-col gap-5">
      <div className="print:hidden">
        <StepHeader step="output" />
        <h1 id="output-heading" className="text-2xl font-bold">
          {t('output.heading')}
        </h1>
        <p className="mt-2">{t('output.intro')}</p>
      </div>

      {drafts.drafts.map((document, index) => (
        <DraftOutput key={document.title} document={document} drafts={drafts} index={index} />
      ))}

      <Disclaimer />

      <div className="flex flex-col gap-3 print:hidden">
        <button
          type="button"
          onClick={() => {
            window.print();
          }}
          className="min-h-12 rounded-xl border-2 border-slate-900 px-5 font-semibold hover:bg-slate-100"
        >
          {t('output.print')}
        </button>
        {saved ? (
          <p role="status" className="rounded-xl border-2 border-emerald-700 bg-emerald-50 p-3">
            <span aria-hidden="true">✓ </span>
            <Link to="/cases" className="font-semibold underline underline-offset-4">
              {t('output.saved')}
            </Link>
          </p>
        ) : (
          <button
            type="button"
            disabled={saving}
            onClick={() => void save()}
            className="min-h-14 rounded-xl bg-slate-900 px-5 text-lg font-semibold text-white hover:bg-slate-700 disabled:opacity-60"
          >
            {saving ? t('output.saving') : t('output.save')}
          </button>
        )}
        {saveFailed && (
          <p role="alert" className="rounded-lg border-2 border-red-700 bg-red-50 p-3 text-red-900">
            {t('output.saveFailed')}
          </p>
        )}
        <button
          type="button"
          onClick={() => {
            flow.restart();
            void navigate('/talk');
          }}
          className="min-h-12 rounded-xl border-2 border-slate-400 px-5 font-semibold hover:bg-slate-100"
        >
          {t('output.newProblem')}
        </button>
      </div>
    </section>
  );
}

interface DraftOutputProps {
  document: DraftDocument;
  drafts: DraftResponse;
  index: number;
}

function DraftOutput({ document, drafts, index }: DraftOutputProps): JSX.Element {
  const { t } = useTranslation();
  const [copy, setCopy] = useState<'idle' | 'copied' | 'failed'>('idle');
  const portalUrl = drafts.deep_link ?? drafts.channel.portal_url;
  const prefix = `output-${index}`;
  const native = drafts.language !== 'en';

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
        <Letter
          heading={t('output.native')}
          text={document.native_full}
          language={drafts.language}
        />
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
