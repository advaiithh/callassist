import type { JSX } from 'react';
import { Route, Routes } from 'react-router';

import { AppLayout } from './components/AppLayout';
import { RequireAuth } from './components/RequireAuth';
import { CasesPage } from './pages/CasesPage';
import { HomePage } from './pages/HomePage';
import { SignInPage } from './pages/SignInPage';
import { TalkPage } from './pages/TalkPage';

/** Route table. The router and providers are set up in `main.tsx`. */
export function App(): JSX.Element {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<HomePage />} />
        <Route path="signin" element={<SignInPage />} />
        <Route
          path="talk"
          element={
            <RequireAuth>
              <TalkPage />
            </RequireAuth>
          }
        />
        <Route
          path="cases"
          element={
            <RequireAuth>
              <CasesPage />
            </RequireAuth>
          }
        />
      </Route>
    </Routes>
  );
}
