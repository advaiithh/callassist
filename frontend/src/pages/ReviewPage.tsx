import { useState, type JSX } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';

import { ListenButton, StepHeader } from '../components/FlowParts';
import {
  requestDrafts,
  type DraftDocument,
  type DraftEdit,
  type DraftResponse,
} from '../lib/conversation';
import { useFlow } from '../lib/flow';

const MAX_ITEMS = 20;

function editsFrom(drafts: DraftResponse): DraftEdit[] {
  return drafts.drafts.map((document) => ({
    items: [...document.items],
    subject: document.subject,
    relief: document.relief,
  }));
}

/** Check the letter: the authority, every numbered point, and the warnings. */
export function ReviewPage(): JSX.Element {
  const { state } = useFlow();
  // ReviewEditor starts from the current drafts; a new version resets it.
  const drafts = state.drafts;
  if (!drafts) {
    return <></>;
  }
  const version = drafts.drafts.map((document) => document.english_full).join('\u0000');
  return <ReviewEditor key={`${drafts.authority}:${version}`} drafts={drafts} />;
}

function ReviewEditor({ drafts }: { drafts: DraftResponse }): JSX.Element {
  const { t } = useTranslation();
  const flow = useFlow();
  const navigate = useNavigate();
  const [edits, setEdits] = useState<DraftEdit[]>(() => editsFrom(drafts));
  const [authority, setAuthority] = useState(drafts.authority);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const candidates = flow.state.analysis?.extraction.authority_candidates ?? [];
  const dirty =
    authority !== drafts.authority || JSON.stringify(edits) !== JSON.stringify(editsFrom(drafts));

  const update = async (): Promise<boolean> => {
    setBusy(true);
    setFailed(false);
    try {
      const next = await requestDrafts({
        session_id: flow.state.analysis?.session.id ?? '',
        authority,
        edits: edits.map((edit) => ({
          ...edit,
          items: edit.items.map((item) => item.trim()).filter(Boolean),
        })),
        ...(flow.state.personalRef ? { personal_ref: flow.state.personalRef } : {}),
      });
      flow.setDrafts(next);
      return true;
    } catch {
      setFailed(true);
      return false;
    } finally {
      setBusy(false);
    }
  };

  const change = (index: number, patch: Partial<DraftEdit>): void => {
    setEdits((current) =>
      current.map((edit, position) => (position === index ? { ...edit, ...patch } : edit)),
    );
  };

  return (
    <section aria-labelledby="review-heading" className="flex flex-col gap-5">
      <StepHeader step="review" />
      <h1 id="review-heading" className="text-2xl font-bold">
        {t('review.heading')}
      </h1>
      <p>{t('review.intro')}</p>

      {candidates.length > 1 && (
        <fieldset className="rounded-2xl border-2 border-slate-300 bg-white p-4">
          <legend className="px-1 text-lg font-bold">{t('review.authority')}</legend>
          <div className="flex flex-col gap-2">
            {candidates.map((candidate) => (
              <label
                key={candidate.name}
                className="flex min-h-12 cursor-pointer items-start gap-3 rounded-xl border-2 border-slate-200 p-3 has-checked:border-slate-900"
              >
                <input
                  type="radio"
                  name="authority"
                  value={candidate.name}
                  checked={authority === candidate.name}
                  onChange={() => {
                    setAuthority(candidate.name);
                  }}
                  className="mt-1 size-5 shrink-0"
                />
                <span>
                  <span lang="en" className="block font-semibold">
                    {candidate.name}
                  </span>
                  <span className="block text-sm text-slate-700">
                    {t('review.match', { percent: Math.round(candidate.score * 100) })}
                    {' · '}
                    <span lang="en">{candidate.reason}</span>
                  </span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>
      )}

      {drafts.drafts.map((document, index) => (
        <DraftEditor
          key={document.title}
          document={document}
          edit={edits[index] ?? { items: [], subject: '', relief: '' }}
          index={index}
          total={drafts.drafts.length}
          language={drafts.language}
          onChange={(patch) => {
            change(index, patch);
          }}
        />
      ))}

      {failed && (
        <p role="alert" className="rounded-lg border-2 border-red-700 bg-red-50 p-3 text-red-900">
          {t('review.failed')}
        </p>
      )}

      <div className="flex flex-col gap-3">
        <button
          type="button"
          disabled={busy || !dirty}
          onClick={() => void update()}
          className="min-h-12 rounded-xl border-2 border-slate-900 px-5 font-semibold hover:bg-slate-100 disabled:opacity-60"
        >
          {busy ? t('review.updating') : t('review.update')}
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => {
            void (async () => {
              if (!dirty || (await update())) {
                void navigate('/output');
              }
            })();
          }}
          className="min-h-14 rounded-xl bg-slate-900 px-5 text-lg font-semibold text-white hover:bg-slate-700 disabled:opacity-60"
        >
          {t('review.looksRight')}
        </button>
      </div>
    </section>
  );
}

interface DraftEditorProps {
  document: DraftDocument;
  edit: DraftEdit;
  index: number;
  total: number;
  language: string;
  onChange: (patch: Partial<DraftEdit>) => void;
}

function DraftEditor({
  document,
  edit,
  index,
  total,
  language,
  onChange,
}: DraftEditorProps): JSX.Element {
  const { t } = useTranslation();
  const prefix = `draft-${index}`;
  const showSubject = document.kind !== 'rti_application';

  return (
    <article
      aria-labelledby={`${prefix}-title`}
      className="flex flex-col gap-4 rounded-2xl border-2 border-slate-300 bg-white p-4"
    >
      <header>
        {total > 1 && (
          <p className="text-sm font-semibold text-slate-700">
            {t('review.draftOf', { current: index + 1, total })}
          </p>
        )}
        <h2 id={`${prefix}-title`} className="text-xl font-bold">
          {t(`caseKind.${document.kind}`)}
        </h2>
        <p lang="en" className="text-slate-700">
          {document.title}
        </p>
      </header>

      {showSubject && (
        <div>
          <label htmlFor={`${prefix}-subject`} className="block font-semibold">
            {t('review.subject')}
          </label>
          <input
            id={`${prefix}-subject`}
            lang="en"
            maxLength={200}
            value={edit.subject}
            onChange={(event) => {
              onChange({ subject: event.target.value });
            }}
            className="mt-1 min-h-12 w-full rounded-lg border-2 border-slate-400 px-3"
          />
        </div>
      )}

      <fieldset>
        <legend className="font-semibold">{t('review.items')}</legend>
        <ol className="mt-2 flex flex-col gap-3">
          {edit.items.map((item, position) => (
            <li key={position} className="flex flex-col gap-1">
              <label htmlFor={`${prefix}-item-${position}`} className="text-sm font-semibold">
                {t('review.item', { number: position + 1 })}
              </label>
              <div className="flex gap-2">
                <textarea
                  id={`${prefix}-item-${position}`}
                  lang="en"
                  rows={2}
                  maxLength={500}
                  value={item}
                  onChange={(event) => {
                    onChange({
                      items: edit.items.map((value, at) =>
                        at === position ? event.target.value : value,
                      ),
                    });
                  }}
                  className="flex-1 rounded-lg border-2 border-slate-400 p-2"
                />
                <button
                  type="button"
                  disabled={edit.items.length <= 1}
                  aria-label={t('review.removeItem', { number: position + 1 })}
                  onClick={() => {
                    onChange({ items: edit.items.filter((_, at) => at !== position) });
                  }}
                  className="flex size-12 shrink-0 items-center justify-center rounded-xl border-2 border-slate-400 text-xl hover:bg-slate-100 disabled:opacity-40"
                >
                  <span aria-hidden="true">✕</span>
                </button>
              </div>
            </li>
          ))}
        </ol>
        <button
          type="button"
          disabled={edit.items.length >= MAX_ITEMS}
          onClick={() => {
            onChange({ items: [...edit.items, ''] });
          }}
          className="mt-3 min-h-12 rounded-xl border-2 border-slate-400 px-4 font-semibold hover:bg-slate-100 disabled:opacity-60"
        >
          <span aria-hidden="true">＋ </span>
          {t('review.addItem')}
        </button>
      </fieldset>

      {showSubject && (
        <div>
          <label htmlFor={`${prefix}-relief`} className="block font-semibold">
            {t('review.relief')}
          </label>
          <textarea
            id={`${prefix}-relief`}
            lang="en"
            rows={2}
            maxLength={600}
            value={edit.relief}
            onChange={(event) => {
              onChange({ relief: event.target.value });
            }}
            className="mt-1 w-full rounded-lg border-2 border-slate-400 p-2"
          />
        </div>
      )}

      {document.warnings.length > 0 && (
        <div className="rounded-xl border-2 border-amber-600 bg-amber-50 p-3 text-amber-950">
          <h3 className="font-bold">
            <span aria-hidden="true">⚠ </span>
            {t('review.warnings')}
          </h3>
          <ul lang="en" className="mt-1 list-disc pl-5">
            {document.warnings.map((warning) => (
              <li key={warning}>{warning}</li>
            ))}
          </ul>
        </div>
      )}

      <details className="rounded-xl border border-slate-200 p-3">
        <summary className="min-h-12 cursor-pointer content-center font-semibold">
          {t('review.letter')}
        </summary>
        <div className="mt-2 flex flex-col gap-3">
          <ListenButton text={document.native_full} language={language} />
          <pre lang={language} className="font-sans whitespace-pre-wrap">
            {document.native_full}
          </pre>
        </div>
      </details>
    </article>
  );
}
