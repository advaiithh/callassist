import { useQueryClient } from '@tanstack/react-query';
import { useId, useRef, useState, type FormEvent, type JSX } from 'react';
import { useTranslation } from 'react-i18next';

import { casesQueryKey, useRecordEvent, useSaveCaseDrafts, type Case } from '../lib/cases';
import { formatIsoDate, todayInIndia } from '../lib/languages';
import {
  checkClosure,
  checkRtiReply,
  documentFor,
  writeNextDraft,
  type ClosureCheck,
  type NextDocument,
  type NextDraft,
  type PointCheck,
  type ReplyCheck,
} from '../lib/replies';
import { Disclaimer } from './FlowParts';
import { DocumentView } from './Letters';

/** Print only this element (the rest of the dashboard stays off the paper). */
function printOnly(element: HTMLElement | null): void {
  if (!element) return;
  element.classList.add('print-target');
  document.body.classList.add('print-one');
  try {
    window.print();
  } finally {
    document.body.classList.remove('print-one');
    element.classList.remove('print-target');
  }
}

/** A freshly written document for a case: copy, print, and keep it as the case's letter. */
export function DraftPanel({
  caseId,
  draft,
  onClose,
}: {
  caseId: string;
  draft: NextDraft;
  onClose: () => void;
}): JSX.Element {
  const { t } = useTranslation();
  const save = useSaveCaseDrafts(caseId);
  const root = useRef<HTMLDivElement>(null);
  const id = useId();

  return (
    <div
      ref={root}
      role="region"
      aria-labelledby={`${id}-title`}
      className="flex flex-col gap-3 rounded-2xl border-2 border-slate-900 bg-slate-50 p-3"
    >
      {draft.warnings.length > 0 && (
        <ul lang="en" className="list-disc pl-5 text-amber-950 print:hidden">
          {draft.warnings.map((warning) => (
            <li key={warning}>{warning}</li>
          ))}
        </ul>
      )}
      <DocumentView document={draft} language={draft.language} portalUrl={null} idPrefix={id} />
      <Disclaimer />
      <div className="flex flex-wrap gap-2 print:hidden">
        <button
          type="button"
          onClick={() => {
            printOnly(root.current);
          }}
          className="min-h-12 rounded-xl border-2 border-slate-900 px-4 font-semibold hover:bg-slate-100"
        >
          {t('output.print')}
        </button>
        <button
          type="button"
          disabled={save.isPending || save.isSuccess}
          onClick={() => {
            save.mutate({
              english_portal: draft.english_portal,
              english_full: draft.english_full,
              native_full: draft.native_full,
            });
          }}
          className="min-h-12 rounded-xl bg-slate-900 px-4 font-semibold text-white hover:bg-slate-700 disabled:opacity-60"
        >
          {save.isSuccess ? `✓ ${t('draft.saved')}` : t('draft.save')}
        </button>
        <button
          type="button"
          onClick={onClose}
          className="min-h-12 rounded-xl border-2 border-slate-400 px-4 font-semibold hover:bg-slate-100"
        >
          {t('draft.close')}
        </button>
      </div>
      {save.isError && (
        <p role="alert" className="text-red-800">
          {t('output.saveFailed')}
        </p>
      )}
    </div>
  );
}

/** "Write it for me": the next document up the ladder, from the case's own dates. */
export function WriteDraftButton({
  caseId,
  document,
  reasons = [],
}: {
  caseId: string;
  document: NextDocument;
  reasons?: string[];
}): JSX.Element {
  const { t } = useTranslation();
  const [draft, setDraft] = useState<NextDraft | null>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  if (draft) {
    return (
      <DraftPanel
        caseId={caseId}
        draft={draft}
        onClose={() => {
          setDraft(null);
        }}
      />
    );
  }
  return (
    <div className="print:hidden">
      <button
        type="button"
        disabled={busy}
        onClick={() => {
          setBusy(true);
          setFailed(false);
          writeNextDraft(caseId, document, reasons)
            .then(setDraft)
            .catch(() => {
              setFailed(true);
            })
            .finally(() => {
              setBusy(false);
            });
        }}
        className="min-h-12 rounded-xl bg-slate-900 px-4 font-semibold text-white hover:bg-slate-700 disabled:opacity-60"
      >
        {busy ? t('draft.writing') : t('draft.write')}
      </button>
      {failed && (
        <p role="alert" className="mt-1 text-red-800">
          {t('draft.failed')}
        </p>
      )}
    </div>
  );
}

function PointList({ points }: { points: PointCheck[] }): JSX.Element | null {
  const { t } = useTranslation();
  if (points.length === 0) return null;
  return (
    <ul className="flex flex-col gap-1">
      {points.map((point, index) => (
        <li key={`${index}-${point.point}`} className="flex gap-2">
          <span aria-hidden="true" className="w-5 shrink-0 text-center font-bold">
            {point.addressed ? '✓' : '✗'}
          </span>
          <span>
            <span lang="en">{point.point}</span>{' '}
            <span className="font-semibold">
              ({point.addressed ? t('reply.answered') : t('reply.notAnswered')})
            </span>
          </span>
        </li>
      ))}
    </ul>
  );
}

function ClosureResult({
  result,
  ladder,
}: {
  result: ClosureCheck;
  ladder: 'grievance' | 'rti';
}): JSX.Element {
  const { t, i18n } = useTranslation();
  const { decision } = result;
  const document = decision.action ? documentFor(decision.action, ladder) : null;
  return (
    <div className="flex flex-col gap-3" aria-live="polite">
      <h4 className="font-bold">
        {t('reply.verdictHeading')}: {t(`verdict.${result.verdict}`)}
      </h4>
      <p>{t(`verdictHelp.${result.verdict}`)}</p>
      <PointList points={result.addresses_points} />
      {result.reasons.length > 0 && (
        <div>
          <p className="font-semibold">{t('reply.reasons')}</p>
          <ul lang="en" className="list-disc pl-5">
            {result.reasons.map((reason) => (
              <li key={reason}>{reason}</li>
            ))}
          </ul>
        </div>
      )}
      {decision.action && (
        <div className="rounded-xl border-2 border-slate-900 bg-white p-3">
          <p className="text-sm font-semibold uppercase tracking-wide text-slate-700">
            {t('cases.nextStep')}
          </p>
          <p className="font-bold">{t(`nextAction.${decision.action}`)}</p>
          <p lang="en" className="text-slate-700">
            {decision.rule}
          </p>
          {decision.last_day && (
            <p>{t('cases.lastDay', { date: formatIsoDate(decision.last_day, i18n.language) })}</p>
          )}
          {!decision.verified && (
            <p className="text-amber-900">
              <span aria-hidden="true">⚠ </span>
              {t('cases.unverified')}
            </p>
          )}
          {document && (
            <div className="mt-2">
              <WriteDraftButton
                caseId={result.case.id}
                document={document}
                reasons={result.reasons}
              />
            </div>
          )}
        </div>
      )}
      <p className="text-sm text-slate-700">{t('reply.aiNote')}</p>
    </div>
  );
}

function RtiResult({ result }: { result: ReplyCheck }): JSX.Element {
  const { t, i18n } = useTranslation();
  const [open, setOpen] = useState(true);
  return (
    <div className="flex flex-col gap-3" aria-live="polite">
      <h4 className="font-bold">{t('reply.problems')}</h4>
      <p lang="en">{result.summary}</p>
      <PointList points={result.addresses_items} />
      {result.flags.length === 0 ? (
        <p>
          <span aria-hidden="true">✓ </span>
          {t('reply.noProblems')}
        </p>
      ) : (
        <ol className="list-decimal pl-5">
          {result.flags.map((flag) => (
            <li key={flag.code}>
              <span lang="en">{flag.ground}</span>
              <span lang="en" className="block text-sm text-slate-700">
                {flag.section}
              </span>
            </li>
          ))}
        </ol>
      )}
      {result.first_appeal_last_day && result.appeal_advised && (
        <p className="font-bold">
          {t('reply.appealBy', {
            date: formatIsoDate(result.first_appeal_last_day, i18n.language),
          })}
        </p>
      )}
      {result.draft && open && (
        <DraftPanel
          caseId={result.case.id}
          draft={{ ...result.draft, language: result.case.language }}
          onClose={() => {
            setOpen(false);
          }}
        />
      )}
      <p className="text-sm text-slate-700">{t('reply.aiNote')}</p>
    </div>
  );
}

/** Paste or photograph a reply and see whether it really answers the case. */
export function ReplyCheckPanel({
  item,
  kind,
  ladder,
  startOpen = false,
}: {
  item: Case;
  kind: 'closure' | 'rti';
  ladder: 'grievance' | 'rti';
  startOpen?: boolean;
}): JSX.Element {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const id = useId();
  const today = todayInIndia();
  const [text, setText] = useState('');
  const [image, setImage] = useState<File | null>(null);
  const [on, setOn] = useState('');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<'needsInput' | 'failed' | null>(null);
  const [closure, setClosure] = useState<ClosureCheck | null>(null);
  const [rti, setRti] = useState<ReplyCheck | null>(null);

  const onSubmit = async (event: FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    if (!text.trim() && !image) {
      setProblem('needsInput');
      return;
    }
    setBusy(true);
    setProblem(null);
    const input = { caseId: item.id, text, image, on };
    try {
      if (kind === 'closure') {
        setClosure(await checkClosure(input));
      } else {
        setRti(await checkRtiReply(input));
      }
      await queryClient.invalidateQueries({ queryKey: casesQueryKey });
    } catch {
      setProblem('failed');
    } finally {
      setBusy(false);
    }
  };

  return (
    <details open={startOpen} className="rounded-xl border-2 border-slate-300 p-3 print:hidden">
      <summary className="min-h-12 cursor-pointer content-center font-semibold">
        {kind === 'closure' ? t('reply.checkClosure') : t('reply.checkRti')}
      </summary>
      <form onSubmit={(event) => void onSubmit(event)} className="mt-2 flex flex-col gap-3">
        <p>{t('reply.intro')}</p>
        <div>
          <label htmlFor={`${id}-text`} className="block font-semibold">
            {t('reply.text')}
          </label>
          <textarea
            id={`${id}-text`}
            rows={4}
            maxLength={20000}
            value={text}
            onChange={(event) => {
              setText(event.target.value);
            }}
            className="mt-1 w-full rounded-lg border-2 border-slate-400 bg-white p-2"
          />
        </div>
        <div>
          <label htmlFor={`${id}-photo`} className="block font-semibold">
            {t('reply.photo')}
          </label>
          <p id={`${id}-photo-hint`} className="text-sm text-slate-700">
            {t('reply.photoHint')}
          </p>
          <input
            id={`${id}-photo`}
            type="file"
            accept="image/jpeg,image/png,image/webp"
            capture="environment"
            aria-describedby={`${id}-photo-hint`}
            onChange={(event) => {
              setImage(event.target.files?.[0] ?? null);
            }}
            className="mt-1 block min-h-12 w-full rounded-lg border-2 border-slate-400 bg-white p-2"
          />
        </div>
        <div>
          <label htmlFor={`${id}-on`} className="block font-semibold">
            {t('reply.date')}{' '}
            <span className="font-normal text-slate-700">({t('common.optional')})</span>
          </label>
          <input
            id={`${id}-on`}
            type="date"
            max={today}
            value={on}
            onChange={(event) => {
              setOn(event.target.value);
            }}
            className="mt-1 min-h-12 w-full rounded-lg border-2 border-slate-400 bg-white px-3"
          />
        </div>
        {problem && (
          <p role="alert" className="text-red-800">
            {t(`reply.${problem}`)}
          </p>
        )}
        <button
          type="submit"
          disabled={busy}
          className="min-h-12 self-start rounded-xl bg-slate-900 px-5 font-semibold text-white hover:bg-slate-700 disabled:opacity-60"
        >
          {busy ? t('reply.checking') : t('reply.check')}
        </button>
      </form>
      {(closure?.text_read ?? rti?.text_read) && (
        <details className="mt-3">
          <summary className="min-h-12 cursor-pointer content-center">{t('reply.read')}</summary>
          <pre className="font-sans whitespace-pre-wrap">
            {closure?.text_read ?? rti?.text_read}
          </pre>
        </details>
      )}
      {closure && <ClosureResult result={closure} ladder={ladder} />}
      {rti && <RtiResult result={rti} />}
    </details>
  );
}

/** Once the grievance's time is up: "Is your problem solved?" */
export function SolvedPrompt({ item, onNo }: { item: Case; onNo: () => void }): JSX.Element {
  const { t } = useTranslation();
  const record = useRecordEvent(item.id);
  return (
    <div className="rounded-xl border-2 border-amber-600 bg-amber-50 p-3 text-amber-950 print:hidden">
      <p className="text-lg font-bold">{t('solved.question')}</p>
      <p>{t('solved.help')}</p>
      <div className="mt-2 flex flex-wrap gap-2">
        <button
          type="button"
          disabled={record.isPending}
          onClick={() => {
            record.mutate({ action: 'mark_resolved', on: todayInIndia() });
          }}
          className="min-h-12 rounded-xl bg-slate-900 px-4 font-semibold text-white hover:bg-slate-700 disabled:opacity-60"
        >
          {t('solved.yes')}
        </button>
        <button
          type="button"
          onClick={onNo}
          className="min-h-12 rounded-xl border-2 border-slate-900 bg-white px-4 font-semibold hover:bg-slate-100"
        >
          {t('solved.no')}
        </button>
      </div>
      {record.isError && (
        <p role="alert" className="mt-1 text-red-800">
          {t('cases.recordFailed')}
        </p>
      )}
    </div>
  );
}
