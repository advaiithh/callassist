import { useState, type JSX } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';

import { Disclaimer, StepHeader } from '../components/FlowParts';
import { DocumentView } from '../components/Letters';
import { SendNow } from '../components/SendNow';
import { createCase } from '../lib/cases';
import { useFlow } from '../lib/flow';

/**
 * Hand-over: copy the portal text, open the official portal, print or save a
 * PDF, and save the case for deadline tracking. A local complaint (no water,
 * ...) gets one-tap sending to the office first. The citizen sends it personally.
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
            points: document.items,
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

      {drafts.local && drafts.drafts[0] && (
        <SendNow
          local={drafts.local}
          document={drafts.drafts[0]}
          {...(saved || saving ? {} : { onSent: () => void save() })}
        />
      )}

      {drafts.drafts.map((document, index) => (
        <DocumentView
          key={document.title}
          document={document}
          language={drafts.language}
          // A local complaint goes to the office above, not to a grievance portal.
          portalUrl={drafts.local ? null : (drafts.deep_link ?? drafts.channel.portal_url)}
          idPrefix={`output-${index}`}
        />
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
