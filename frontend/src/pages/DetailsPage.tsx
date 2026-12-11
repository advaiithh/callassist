import { useQuery } from '@tanstack/react-query';
import { useState, type FormEvent, type JSX } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';

import { StepHeader } from '../components/FlowParts';
import { LocationButton } from '../components/LocationButton';
import {
  getPersonal,
  savePersonal,
  type PersonalDetails,
  type PersonalRecord,
} from '../lib/account';
import { ApiError } from '../lib/api';
import { requestDrafts } from '../lib/conversation';
import { useFlow } from '../lib/flow';
import type { FlowState } from '../lib/flowState';

type FlowLocation = FlowState['location'];

/** Same rules as `backend/accounts/personal.py`. */
const PIN_CODE = /^[1-9][0-9]{5}$/;
const MOBILE = /^(\+91[\s-]?)?[6-9][0-9]{9}$/;
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

type Field = 'full_name' | 'address' | 'pin_code' | 'phone' | 'email';

interface FormValues {
  full_name: string;
  address: string;
  pin_code: string;
  phone: string;
  email: string;
  is_bpl: boolean;
}

function validate(values: FormValues): Field[] {
  const problems: Field[] = [];
  if (!values.full_name.trim()) problems.push('full_name');
  if (!values.address.trim()) problems.push('address');
  if (values.pin_code.trim() && !PIN_CODE.test(values.pin_code.trim())) problems.push('pin_code');
  if (values.phone.trim() && !MOBILE.test(values.phone.trim())) problems.push('phone');
  if (values.email.trim() && !EMAIL.test(values.email.trim())) problems.push('email');
  return problems;
}

function toDetails(values: FormValues): PersonalDetails {
  const optional = (value: string): string | null => value.trim() || null;
  return {
    full_name: values.full_name.trim(),
    address: values.address.trim(),
    pin_code: optional(values.pin_code),
    phone: optional(values.phone),
    email: optional(values.email),
    is_bpl: values.is_bpl,
  };
}

function fromRecord(record: PersonalRecord | undefined): FormValues {
  return {
    full_name: record?.full_name ?? '',
    address: record?.address ?? '',
    pin_code: record?.pin_code ?? '',
    phone: record?.phone ?? '',
    email: record?.email ?? '',
    is_bpl: record?.is_bpl ?? false,
  };
}

/** Fill an empty address (and PIN code) from "Use my current location". */
function withLocation(values: FormValues, location: FlowLocation): FormValues {
  if (!location || values.address.trim()) {
    return values;
  }
  return { ...values, address: location.address, pin_code: location.pinCode ?? values.pin_code };
}

/**
 * The typed form for name and address. These go to the server's personal
 * store only and are merged into the letter after every AI call.
 */
export function DetailsPage(): JSX.Element {
  const { t } = useTranslation();
  const { state } = useFlow();
  const saved = useQuery({
    queryKey: ['personal', state.personalRef],
    queryFn: () => getPersonal(state.personalRef ?? ''),
    enabled: state.personalRef !== null,
    retry: false,
  });

  return (
    <section aria-labelledby="details-heading" className="flex flex-col gap-5">
      <StepHeader step="details" />
      <h1 id="details-heading" className="text-2xl font-bold">
        {t('details.heading')}
      </h1>
      <p className="flex gap-3 rounded-xl border-2 border-emerald-700 bg-emerald-50 p-4 text-emerald-950">
        <span aria-hidden="true">🔒</span>
        <span>{t('details.notShared')}</span>
      </p>
      <p>{t('details.intro')}</p>
      {state.personalRef !== null && saved.isPending ? (
        <p role="status">{t('common.loading')}</p>
      ) : (
        <DetailsForm
          key={saved.data?.id ?? 'new'}
          initial={withLocation(fromRecord(saved.data), saved.data ? null : state.location)}
        />
      )}
    </section>
  );
}

function DetailsForm({ initial }: { initial: FormValues }): JSX.Element {
  const { t } = useTranslation();
  const flow = useFlow();
  const navigate = useNavigate();
  const [values, setValues] = useState(initial);
  const [problems, setProblems] = useState<Field[]>([]);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<'failed' | 'draftFailed' | null>(null);
  const sessionId = flow.state.analysis?.session.id ?? '';

  const makeLetter = async (personalRef: string | null): Promise<void> => {
    try {
      const drafts = await requestDrafts({
        session_id: sessionId,
        ...(personalRef ? { personal_ref: personalRef } : {}),
      });
      flow.setDrafts(drafts);
      void navigate('/review');
    } catch {
      setFailure('draftFailed');
    }
  };

  const save = async (details: PersonalDetails): Promise<string | null> => {
    const known = flow.state.personalRef ?? undefined;
    try {
      return (await savePersonal(details, known)).id;
    } catch (error) {
      if (known && error instanceof ApiError && error.status === 404) {
        return (await savePersonal(details)).id; // the old record was deleted
      }
      throw error;
    }
  };

  const onSubmit = async (event: FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    const found = validate(values);
    setProblems(found);
    if (found.length > 0) {
      document.getElementById(`details-${found[0] ?? 'full_name'}`)?.focus();
      return;
    }
    setBusy(true);
    setFailure(null);
    let id: string | null;
    try {
      id = await save(toDetails(values));
    } catch {
      setFailure('failed');
      setBusy(false);
      return;
    }
    if (id) {
      flow.setPersonalRef(id);
    }
    await makeLetter(id);
    setBusy(false);
  };

  const skip = async (): Promise<void> => {
    setBusy(true);
    setFailure(null);
    await makeLetter(null);
    setBusy(false);
  };

  const field = (
    name: Field,
    options: {
      type?: string;
      autoComplete: string;
      inputMode?: 'numeric' | 'tel' | 'email';
      help?: string;
    },
    optional = false,
  ): JSX.Element => {
    const invalid = problems.includes(name);
    const id = `details-${name}`;
    const describedBy = [options.help ? `${id}-help` : '', invalid ? `${id}-error` : '']
      .filter(Boolean)
      .join(' ');
    const common = {
      id,
      name,
      value: values[name],
      autoComplete: options.autoComplete,
      'aria-invalid': invalid,
      'aria-describedby': describedBy || undefined,
      className: `mt-1 w-full rounded-lg border-2 bg-white px-3 text-lg ${
        invalid ? 'border-red-700' : 'border-slate-400'
      }`,
      onChange: (event: { target: { value: string } }) => {
        setValues((current) => ({ ...current, [name]: event.target.value }));
      },
    };
    return (
      <div>
        <label htmlFor={id} className="block font-semibold">
          {t(`details.${name === 'full_name' ? 'name' : name === 'pin_code' ? 'pin' : name}`)}
          {optional && (
            <span className="font-normal text-slate-700"> ({t('common.optional')})</span>
          )}
        </label>
        {name === 'address' ? (
          <textarea {...common} rows={3} required className={`${common.className} py-2`} />
        ) : (
          <input
            {...common}
            type={options.type ?? 'text'}
            required={!optional}
            {...(options.inputMode ? { inputMode: options.inputMode } : {})}
            className={`${common.className} min-h-12`}
          />
        )}
        {options.help && (
          <p id={`${id}-help`} className="mt-1 text-sm text-slate-700">
            {options.help}
          </p>
        )}
        {invalid && (
          <p id={`${id}-error`} className="mt-1 font-semibold text-red-800">
            <span aria-hidden="true">⚠ </span>
            {t(`details.invalid.${name}`)}
          </p>
        )}
      </div>
    );
  };

  return (
    <form noValidate onSubmit={(event) => void onSubmit(event)} className="flex flex-col gap-4">
      {field('full_name', { autoComplete: 'name' })}
      <LocationButton
        onFound={(found) => {
          flow.setLocation(found);
          setValues((current) => ({
            ...current,
            address: found.address,
            pin_code: found.pinCode ?? current.pin_code,
          }));
        }}
      />
      {field('address', { autoComplete: 'street-address' })}
      {field('pin_code', { autoComplete: 'postal-code', inputMode: 'numeric' }, true)}
      {field('phone', { type: 'tel', autoComplete: 'tel', inputMode: 'tel' }, true)}
      {field(
        'email',
        { type: 'email', autoComplete: 'email', inputMode: 'email', help: t('details.emailHelp') },
        true,
      )}
      <label className="flex min-h-12 items-start gap-3">
        <input
          type="checkbox"
          checked={values.is_bpl}
          onChange={(event) => {
            setValues((current) => ({ ...current, is_bpl: event.target.checked }));
          }}
          aria-describedby="details-bpl-help"
          className="mt-1 size-6 shrink-0"
        />
        <span>
          <span className="font-semibold">{t('details.bpl')}</span>
          <span id="details-bpl-help" className="block text-slate-700">
            {t('details.bplHelp')}
          </span>
        </span>
      </label>

      {failure && (
        <p role="alert" className="rounded-lg border-2 border-red-700 bg-red-50 p-3 text-red-900">
          {t(`details.${failure}`)}
        </p>
      )}

      <button
        type="submit"
        disabled={busy}
        className="min-h-14 rounded-xl bg-slate-900 px-5 text-lg font-semibold text-white hover:bg-slate-700 disabled:opacity-60"
      >
        {busy ? t('details.saving') : t('details.save')}
      </button>
      <button
        type="button"
        disabled={busy}
        onClick={() => void skip()}
        className="min-h-12 rounded-xl border-2 border-slate-400 px-5 font-semibold hover:bg-slate-100 disabled:opacity-60"
      >
        {t('details.skip')}
      </button>
    </form>
  );
}
