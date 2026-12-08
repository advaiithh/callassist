import { useState, type JSX } from 'react';
import { useTranslation } from 'react-i18next';

import { useCases, useCreateCase, useDeleteCase, type Case } from '../lib/cases';

/** The signed-in user's cases: list, add a sample case, delete. */
export function CasesPage(): JSX.Element {
  const { t } = useTranslation();
  const cases = useCases();
  const createCase = useCreateCase();

  return (
    <section aria-labelledby="cases-heading">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 id="cases-heading" className="text-2xl font-bold">
          {t('cases.heading')}
        </h1>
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
          className="min-h-12 rounded-xl bg-slate-900 px-5 font-semibold text-white hover:bg-slate-700 disabled:opacity-60"
        >
          {t('cases.addSample')}
        </button>
      </div>

      {createCase.isError && (
        <p role="alert" className="mt-4 text-red-800">
          {t('cases.createFailed')}
        </p>
      )}

      <CaseList query={cases} />
    </section>
  );
}

function CaseList({ query }: { query: ReturnType<typeof useCases> }): JSX.Element {
  const { t } = useTranslation();

  if (query.isPending) {
    return (
      <p role="status" className="mt-6">
        {t('common.loading')}
      </p>
    );
  }
  if (query.isError) {
    return (
      <p role="alert" className="mt-6 text-red-800">
        {t('cases.loadFailed')}
      </p>
    );
  }
  if (query.data.length === 0) {
    return <p className="mt-6 text-slate-700">{t('cases.empty')}</p>;
  }
  return (
    <ul className="mt-6 space-y-3">
      {query.data.map((item) => (
        <CaseItem key={item.id} item={item} />
      ))}
    </ul>
  );
}

function CaseItem({ item }: { item: Case }): JSX.Element {
  const { t, i18n } = useTranslation();
  const deleteCase = useDeleteCase();
  const [confirming, setConfirming] = useState(false);
  const created = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium' }).format(
    new Date(item.created_at),
  );

  return (
    <li className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
      <h2 className="text-lg font-semibold">{item.title}</h2>
      <p className="mt-1 text-slate-700">
        {t(`caseKind.${item.kind}`)} · {t('cases.created', { date: created })}
      </p>
      <div className="mt-3 flex flex-wrap gap-2">
        {confirming ? (
          <>
            <span className="self-center font-medium">{t('cases.confirmDelete')}</span>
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
              className="min-h-12 rounded-xl border border-slate-300 px-4 font-semibold"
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
            className="min-h-12 rounded-xl border border-slate-300 px-4 font-semibold hover:bg-slate-100"
          >
            {t('cases.delete')}
          </button>
        )}
      </div>
    </li>
  );
}
