import type { JSX, ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Navigate, useLocation } from 'react-router';

import { useAuth } from '../lib/AuthProvider';

/** Render children for signed-in users; send everyone else to the sign-in page. */
export function RequireAuth({ children }: { children: ReactNode }): JSX.Element {
  const { t } = useTranslation();
  const { status } = useAuth();
  const location = useLocation();

  if (status === 'loading') {
    return <p role="status">{t('common.loading')}</p>;
  }
  if (status === 'signedOut') {
    return <Navigate to="/signin" replace state={{ from: location.pathname }} />;
  }
  return <>{children}</>;
}
