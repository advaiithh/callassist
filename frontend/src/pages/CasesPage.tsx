import { useState, type FormEvent, type JSX } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';

import { apiRequest } from '../lib/api';
import { useAuth } from '../lib/AuthProvider';
import {
  useCases,
  useCreateCase,
  useDeleteCase,
  useRecordEvent,
  type Case,
  type CaseAction,
  type DeadlineDetail,
  type NextStep,
  type Stage,
} from '../lib/cases';
import { ReplyCheckPanel, SolvedPrompt, WriteDraftButton } from '../components/ReplyPanels';
import { useFlow } from '../lib/flow';
import { formatIsoDate, todayInIndia } from '../lib/languages';
import { documentFor } from '../lib/replies';

const GRIEVANCE_LADDER: readonly Stage[] = [
  'DRAFT',
  'GRIEVANCE_FILED',
  'CLOSURE_CHECKED',
  'CPGRAMS_APPEAL_FILED',
  'RTI_FILED',
  'FIRST_APPEAL_FILED',
  'SECOND_APPEAL_FILED',
  'DONE',
];
const RTI_LADDER: readonly Stage[] = [
  'DRAFT',
  'RTI_FILED',
  'FIRST_APPEAL_FILED',
  'SECOND_APPEAL_FILED',
  'DONE',
];

const KNOWN_DEADLINES = [
  'resolution_due',
  'appeal_last_day',
  'appeal_decision_due',
  'transfer_due',
  'reply_due',
  'first_appeal_last_day',
  'faa_decision_due',
  'faa_decision_max',
  'second_appeal_earliest_without_order',
  'second_appeal_last_day',
] as const;
type KnownDeadline = (typeof KNOWN_DEADLINES)[number];

function isKnownDeadline(key: string): key is KnownDeadline {
  return (KNOWN_DEADLINES as readonly string[]).includes(key);
}

/** Which rungs this case climbs: grievances start lower than RTIs. */
function ladderFor(item: Case): readonly Stage[] {
  const startedAsGrievance =
    item.kind === 'grievance' ||
    item.kind === 'cpgrams_appeal' ||
    item.events.some((event) => event.action === 'file_grievance');
  return startedAsGrievance ? GRIEVANCE_LADDER : RTI_LADDER;
}

/** The dashboard: every case with its ladder, next step, countdown and dates. */
export function CasesPage(): JSX.Element {
  const { t } = useTranslation();
  const cases = useCases();
  const createCase = useCreateCase();
  const { client } = useAuth();

  return (
    <section aria-labelledby="cases-heading" className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 id="cases-heading" className="text-2xl font-bold">
          {t('cases.heading')}
        </h1>
        <div className="flex flex-wrap gap-2">
          <Link
            to="/"
            className="inline-flex min-h-12 items-center rounded-xl bg-slate-900 px-5 font-semibold text-white hover:bg-slate-700"
          >
            {t('nav.start')}
          </Link>
          {client?.mode === 'fake' && (
            <button
              type="button"
              disabled={createCase.isPending}
              onClick={() => {
                createCase.mutate({
                  kind: 'rti_application',
                  title: t('cases.sampleTitle'),
                  language: 'en',
                });
              }}
              className="min-h-12 rounded-xl border-2 border-slate-400 px-5 font-semibold hover:bg-slate-100 disabled:opacity-60"
            >
              {t('cases.addSample')}
            </button>
          )}
        </div>
      </div>

      {createCase.isError && (
        <p role="alert" className="text-red-800">
          {t('cases.createFailed')}
        </p>
      )}

      <CaseList query={cases} />
      <DeleteEverything />
    </section>
  );
}

function CaseList({ query }: { query: ReturnType<typeof useCases> }): JSX.Element {
  const { t } = useTranslation();

  if (query.isPending) {
    return <p role="status">{t('common.loading')}</p>;
  }
  if (query.isError) {
    return (
      <p role="alert" className="text-red-800">
        {t('cases.loadFailed')}
      </p>
    );
  }
  if (query.data.length === 0) {
    return <p className="text-slate-700">{t('cases.empty')}</p>;
  }
  return (
    <ul className="flex flex-col gap-4">
      {query.data.map((item) => (
        <CaseCard key={item.id} item={item} />
      ))}
    </ul>
  );
}

const CLOSURE_STAGES: readonly Stage[] = [
  'GRIEVANCE_FILED',
  'CLOSURE_CHECKED',
  'CPGRAMS_APPEAL_FILED',
];

function CaseCard({ item }: { item: Case }): JSX.Element {
  const { t, i18n } = useTranslation();
  const deleteCase = useDeleteCase();
  const [confirming, setConfirming] = useState(false);
  const [checking, setChecking] = useState(false);
  const ladder = ladderFor(item) === GRIEVANCE_LADDER ? 'grievance' : 'rti';
  const resolution = item.deadline_details.find((deadline) => deadline.key === 'resolution_due');
  const timeUp =
    item.status === 'GRIEVANCE_FILED' && resolution?.days_left != null && resolution.days_left < 0;
  const checkKind = CLOSURE_STAGES.includes(item.status)
    ? 'closure'
    : item.status === 'RTI_FILED'
      ? 'rti'
      : null;
  const created = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium' }).format(
    new Date(item.created_at),
  );
  const headingId = `case-${item.id}`;

  return (
    <li
      aria-labelledby={headingId}
      className="flex flex-col gap-4 rounded-2xl border-2 border-slate-300 bg-white p-4 shadow-sm"
    >
      <div>
        <h2 id={headingId} className="text-lg font-bold">
          {item.title}
        </h2>
        <p className="text-slate-700">
          {t(`caseKind.${item.kind}`)} · {t(`stage.${item.status}`)} ·{' '}
          {t('cases.created', { date: created })}
        </p>
        {item.registration_no && (
          <p className="text-slate-700">
            {t('cases.registrationNo')}: <span lang="en">{item.registration_no}</span>
          </p>
        )}
      </div>

      <Ladder item={item} />
      {timeUp && !checking && (
        <SolvedPrompt
          item={item}
          onNo={() => {
            setChecking(true);
          }}
        />
      )}
      {item.next_steps.length > 0 ? (
        item.next_steps.map((step) => (
          <NextStepCard key={step.action} step={step} caseId={item.id} ladder={ladder} />
        ))
      ) : (
        <p className="text-slate-700">{t('cases.noSteps')}</p>
      )}
      {checkKind && (
        <ReplyCheckPanel
          key={checking ? 'open' : 'closed'}
          item={item}
          kind={checkKind}
          ladder={ladder}
          startOpen={checking}
        />
      )}
      {item.deadline_details.length > 0 && <Deadlines deadlines={item.deadline_details} />}
      {item.allowed_actions.length > 0 && <RecordEvent item={item} />}

      <div className="flex flex-wrap gap-2 border-t border-slate-200 pt-3">
        {confirming ? (
          <>
            <span className="self-center font-semibold">{t('cases.confirmDelete')}</span>
            <button
              type="button"
              disabled={deleteCase.isPending}
              onClick={() => {
                deleteCase.mutate(item.id);
              }}
              className="min-h-12 rounded-xl bg-red-800 px-4 font-semibold text-white hover:bg-red-700"
            >
              {t('cases.confirmYes')}
            </button>
            <button
              type="button"
              onClick={() => {
                setConfirming(false);
              }}
              className="min-h-12 rounded-xl border-2 border-slate-400 px-4 font-semibold"
            >
              {t('cases.confirmNo')}
            </button>
          </>
        ) : (
          <button
            type="button"
            onClick={() => {
              setConfirming(true);
            }}
            aria-label={t('cases.deleteNamed', { title: item.title })}
            className="min-h-12 rounded-xl border-2 border-slate-400 px-4 font-semibold hover:bg-slate-100"
          >
            {t('cases.delete')}
          </button>
        )}
      </div>
    </li>
  );
}

/** The escalation ladder as a list: every rung says Done, Now or Later in words. */
function Ladder({ item }: { item: Case }): JSX.Element {
  const { t } = useTranslation();
  const ladder = ladderFor(item);
  const position = ladder.indexOf(item.status);

  return (
    <div>
      <h3 className="font-semibold">{t('cases.ladder')}</h3>
      <ol className="mt-2 flex flex-col gap-1">
        {ladder.map((stage, index) => {
          const state =
            item.status === 'DONE' || index < position
              ? 'done'
              : index === position
                ? 'now'
                : 'later';
          return (
            <li
              key={stage}
              aria-current={state === 'now' ? 'step' : undefined}
              className={`flex items-center gap-2 ${state === 'later' ? 'text-slate-600' : ''} ${
                state === 'now' ? 'font-bold' : ''
              }`}
            >
              <span aria-hidden="true" className="w-5 text-center">
                {state === 'done' ? '✓' : state === 'now' ? '●' : '○'}
              </span>
              <span>{t(`stage.${stage}`)}</span>
              <span className="text-sm">({t(`cases.${state}`)})</span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

function Countdown({
  daysLeft,
  missed,
}: {
  daysLeft: number | null;
  missed: boolean;
}): JSX.Element | null {
  const { t } = useTranslation();
  if (daysLeft === null) {
    return null;
  }
  if (missed || daysLeft < 0) {
    return (
      <p className="font-bold text-red-800">
        <span aria-hidden="true">⚠ </span>
        {t('cases.missed', { count: Math.abs(daysLeft) })}
      </p>
    );
  }
  if (daysLeft === 0) {
    return (
      <p className="font-bold text-red-800">
        <span aria-hidden="true">⚠ </span>
        {t('cases.today')}
      </p>
    );
  }
  return <p className="font-bold">{t('cases.daysLeft', { count: daysLeft })}</p>;
}

function NextStepCard({
  step,
  caseId,
  ladder,
}: {
  step: NextStep;
  caseId: string;
  ladder: 'grievance' | 'rti';
}): JSX.Element {
  const { t, i18n } = useTranslation();
  const document = documentFor(step.action, ladder);
  return (
    <div className="rounded-xl border-2 border-slate-900 bg-slate-50 p-3">
      <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-700">
        {t('cases.nextStep')}
      </h3>
      <p className="text-lg font-bold">{t(`nextAction.${step.action}`)}</p>
      <p lang="en" className="text-slate-700">
        {step.rule}
      </p>
      {step.earliest && (
        <p>{t('cases.notBefore', { date: formatIsoDate(step.earliest, i18n.language) })}</p>
      )}
      {step.last_day && (
        <p>{t('cases.lastDay', { date: formatIsoDate(step.last_day, i18n.language) })}</p>
      )}
      <Countdown daysLeft={step.days_left} missed={step.missed} />
      {!step.verified && (
        <p className="mt-1 text-amber-900">
          <span aria-hidden="true">⚠ </span>
          {t('cases.unverified')}
        </p>
      )}
      {document && (
        <div className="mt-2">
          <WriteDraftButton caseId={caseId} document={document} />
        </div>
      )}
    </div>
  );
}

function Deadlines({ deadlines }: { deadlines: DeadlineDetail[] }): JSX.Element {
  const { t, i18n } = useTranslation();
  return (
    <details className="rounded-xl border border-slate-200 p-3">
      <summary className="min-h-12 cursor-pointer content-center font-semibold">
        {t('cases.deadlines')}
      </summary>
      <dl className="mt-2 flex flex-col gap-3">
        {deadlines.map((deadline) => (
          <div key={deadline.key}>
            <dt className="font-semibold">
              {isKnownDeadline(deadline.key) ? t(`deadline.${deadline.key}`) : deadline.key}
            </dt>
            <dd>
              {deadline.actor === 'authority' ? t('cases.authorityActs') : t('cases.youAct')}{' '}
              {formatIsoDate(deadline.due, i18n.language)}
              {!deadline.verified && (
                <span className="text-amber-900"> · {t('cases.unverified')}</span>
              )}
              <span lang="en" className="block text-sm text-slate-700">
                {deadline.section}
              </span>
            </dd>
          </div>
        ))}
      </dl>
    </details>
  );
}

const FILING_ACTIONS: readonly CaseAction[] = [
  'file_grievance',
  'file_cpgrams_appeal',
  'file_rti',
  'file_first_appeal',
  'file_second_appeal',
];

function RecordEvent({ item }: { item: Case }): JSX.Element {
  const { t } = useTranslation();
  const record = useRecordEvent(item.id);
  const today = todayInIndia();
  const [action, setAction] = useState<CaseAction>(item.allowed_actions[0] ?? 'close');
  const [on, setOn] = useState(today);
  const [registrationNo, setRegistrationNo] = useState('');
  const prefix = `record-${item.id}`;
  const filing = FILING_ACTIONS.includes(action);

  const onSubmit = (event: FormEvent<HTMLFormElement>): void => {
    event.preventDefault();
    record.mutate(
      {
        action,
        on,
        ...(filing && registrationNo.trim() ? { registration_no: registrationNo.trim() } : {}),
      },
      {
        onSuccess: (updated) => {
          setRegistrationNo('');
          setAction(updated.allowed_actions[0] ?? 'close');
        },
      },
    );
  };

  return (
    <details className="rounded-xl border border-slate-200 p-3">
      <summary className="min-h-12 cursor-pointer content-center font-semibold">
        {t('cases.record')}
      </summary>
      <form onSubmit={onSubmit} className="mt-2 flex flex-col gap-3">
        <div>
          <label htmlFor={`${prefix}-action`} className="block font-semibold">
            {t('cases.action')}
          </label>
          <select
            id={`${prefix}-action`}
            value={action}
            onChange={(event) => {
              setAction(event.target.value as CaseAction);
            }}
            className="mt-1 min-h-12 w-full rounded-lg border-2 border-slate-400 bg-white px-3"
          >
            {item.allowed_actions.map((allowed) => (
              <option key={allowed} value={allowed}>
                {t(`action.${allowed}`)}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor={`${prefix}-on`} className="block font-semibold">
            {t('cases.on')}
          </label>
          <input
            id={`${prefix}-on`}
            type="date"
            required
            max={today}
            value={on}
            onChange={(event) => {
              setOn(event.target.value);
            }}
            className="mt-1 min-h-12 w-full rounded-lg border-2 border-slate-400 bg-white px-3"
          />
        </div>
        {filing && (
          <div>
            <label htmlFor={`${prefix}-reg`} className="block font-semibold">
              {t('cases.registrationNo')}{' '}
              <span className="font-normal text-slate-700">({t('common.optional')})</span>
            </label>
            <input
              id={`${prefix}-reg`}
              lang="en"
              maxLength={60}
              value={registrationNo}
              onChange={(event) => {
                setRegistrationNo(event.target.value);
              }}
              className="mt-1 min-h-12 w-full rounded-lg border-2 border-slate-400 bg-white px-3"
            />
          </div>
        )}
        {record.isError && (
          <p role="alert" className="text-red-800">
            {t('cases.recordFailed')}
          </p>
        )}
        <button
          type="submit"
          disabled={record.isPending}
          className="min-h-12 self-start rounded-xl bg-slate-900 px-6 font-semibold text-white hover:bg-slate-700 disabled:opacity-60"
        >
          {t('cases.recordSubmit')}
        </button>
      </form>
    </details>
  );
}

/** "Delete my data": erases everything stored for the user, then signs out. */
function DeleteEverything(): JSX.Element {
  const { t } = useTranslation();
  const { client } = useAuth();
  const flow = useFlow();
  const navigate = useNavigate();
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  const erase = async (): Promise<void> => {
    setBusy(true);
    setFailed(false);
    try {
      await apiRequest('/api/me/', null, { method: 'DELETE' });
      flow.reset();
      await client?.signOut();
      void navigate('/');
    } catch {
      setFailed(true);
      setBusy(false);
    }
  };

  return (
    <div className="border-t border-slate-200 pt-4">
      {confirming ? (
        <div role="group" aria-label={t('cases.deleteAll')} className="flex flex-col gap-3">
          <p className="font-semibold">{t('cases.confirmDeleteAll')}</p>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => void erase()}
              className="min-h-12 rounded-xl bg-red-800 px-4 font-semibold text-white hover:bg-red-700 disabled:opacity-60"
            >
              {t('cases.deleteAllYes')}
            </button>
            <button
              type="button"
              onClick={() => {
                setConfirming(false);
              }}
              className="min-h-12 rounded-xl border-2 border-slate-400 px-4 font-semibold"
            >
              {t('cases.confirmNo')}
            </button>
          </div>
        </div>
      ) : (
        <button
          type="button"
          onClick={() => {
            setConfirming(true);
          }}
          className="min-h-12 rounded-xl border-2 border-red-800 px-4 font-semibold text-red-800 hover:bg-red-50"
        >
          {t('cases.deleteAll')}
        </button>
      )}
      {failed && (
        <p role="alert" className="mt-2 text-red-800">
          {t('cases.deleteAllFailed')}
        </p>
      )}
    </div>
  );
}
