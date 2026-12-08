import { useState, type FormEvent, type JSX } from 'react';
import { useTranslation } from 'react-i18next';
import { Navigate, useLocation } from 'react-router';

import { useAuth } from '../lib/AuthProvider';

const buttonClass =
  'min-h-12 w-full rounded-xl px-5 text-base font-semibold focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-slate-900 disabled:opacity-60';

/** Sign in with Google or email, or continue as a guest ("draft without an account"). */
export function SignInPage(): JSX.Element {
  const { t } = useTranslation();
  const { status, client } = useAuth();
  const location = useLocation();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  const target = (location.state as { from?: string } | null)?.from ?? '/cases';
  if (status === 'signedIn') {
    return <Navigate to={target} replace />;
  }

  const run = async (action: () => Promise<void>): Promise<void> => {
    setBusy(true);
    setFailed(false);
    try {
      await action();
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  };

  const onEmailSubmit = (event: FormEvent<HTMLFormElement>): void => {
    event.preventDefault();
    if (client) {
      void run(() => client.signInWithEmail(email, password));
    }
  };

  const disabled = busy || !client;

  return (
    <section aria-labelledby="signin-heading" className="mx-auto max-w-md">
      <h1 id="signin-heading" className="text-2xl font-bold">
        {t('signin.heading')}
      </h1>
      <p className="mt-2 text-slate-700">{t('signin.intro')}</p>
      {client?.mode === 'fake' && (
        <p className="mt-4 rounded-lg border border-amber-300 bg-amber-50 p-3 text-amber-900">
          {t('signin.demoNotice')}
        </p>
      )}

      {failed && (
        <p
          role="alert"
          className="mt-4 rounded-lg border border-red-300 bg-red-50 p-3 text-red-900"
        >
          {t('signin.failed')}
        </p>
      )}

      <div className="mt-6 space-y-3">
        <button
          type="button"
          disabled={disabled}
          onClick={() => client && void run(() => client.signInWithGoogle())}
          className={`${buttonClass} bg-slate-900 text-white hover:bg-slate-700`}
        >
          {client?.mode === 'fake' ? t('signin.demo') : t('signin.google')}
        </button>
        <button
          type="button"
          disabled={disabled}
          onClick={() => client && void run(() => client.signInAsGuest())}
          className={`${buttonClass} border border-slate-300 bg-white hover:bg-slate-100`}
        >
          {t('signin.guest')}
        </button>
        <p className="text-sm text-slate-600">{t('signin.guestNote')}</p>
      </div>

      <form onSubmit={onEmailSubmit} className="mt-8 space-y-4 border-t border-slate-200 pt-6">
        <h2 className="text-lg font-semibold">{t('signin.emailHeading')}</h2>
        <div>
          <label htmlFor="signin-email" className="block font-medium">
            {t('signin.email')}
          </label>
          <input
            id="signin-email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(event) => {
              setEmail(event.target.value);
            }}
            className="mt-1 min-h-12 w-full rounded-lg border border-slate-400 px-3"
          />
        </div>
        <div>
          <label htmlFor="signin-password" className="block font-medium">
            {t('signin.password')}
          </label>
          <input
            id="signin-password"
            type="password"
            autoComplete="current-password"
            required
            minLength={6}
            value={password}
            onChange={(event) => {
              setPassword(event.target.value);
            }}
            className="mt-1 min-h-12 w-full rounded-lg border border-slate-400 px-3"
          />
        </div>
        <div className="flex flex-col gap-3 sm:flex-row">
          <button
            type="submit"
            disabled={disabled}
            className={`${buttonClass} bg-slate-900 text-white hover:bg-slate-700`}
          >
            {t('signin.emailSubmit')}
          </button>
          <button
            type="button"
            disabled={disabled || !email || password.length < 6}
            onClick={() => client && void run(() => client.registerWithEmail(email, password))}
            className={`${buttonClass} border border-slate-300 bg-white hover:bg-slate-100`}
          >
            {t('signin.register')}
          </button>
        </div>
      </form>
    </section>
  );
}
