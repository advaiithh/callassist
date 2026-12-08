import type { JSX } from 'react';
import { useTranslation } from 'react-i18next';
import { NavLink, Outlet } from 'react-router';

import { useAuth } from '../lib/AuthProvider';

const linkClass = ({ isActive }: { isActive: boolean }): string =>
  `inline-flex min-h-12 items-center rounded-lg px-3 font-medium underline-offset-4 ${
    isActive ? 'text-slate-900 underline' : 'text-slate-700 hover:underline'
  }`;

/** Page frame: skip link, header with navigation, the page, and the disclaimer footer. */
export function AppLayout(): JSX.Element {
  const { t } = useTranslation();
  const { status, client } = useAuth();

  return (
    <div className="mx-auto flex min-h-dvh max-w-2xl flex-col px-4">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:rounded focus:bg-white focus:p-2"
      >
        {t('nav.skip')}
      </a>
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 py-2">
        <NavLink to="/" className="min-h-12 py-3 text-lg font-bold">
          {t('app.name')}
        </NavLink>
        <nav aria-label={t('nav.label')} className="flex flex-wrap items-center gap-1">
          <NavLink to="/talk" className={linkClass}>
            {t('nav.talk')}
          </NavLink>
          <NavLink to="/cases" className={linkClass}>
            {t('nav.cases')}
          </NavLink>
          {status === 'signedIn' && client ? (
            <button
              type="button"
              onClick={() => void client.signOut()}
              className="min-h-12 rounded-lg px-3 font-medium text-slate-700 hover:underline"
            >
              {t('nav.signOut')}
            </button>
          ) : (
            <NavLink to="/signin" className={linkClass}>
              {t('nav.signIn')}
            </NavLink>
          )}
        </nav>
      </header>

      <main id="main" className="flex-1 py-8">
        <Outlet />
      </main>

      <footer className="border-t border-slate-200 py-4 text-sm text-slate-600">
        {t('footer.disclaimer')}
      </footer>
    </div>
  );
}
