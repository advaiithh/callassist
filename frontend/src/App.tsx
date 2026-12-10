import type { JSX, ReactNode } from 'react';
import { Route, Routes } from 'react-router';

import { AppLayout } from './components/AppLayout';
import { RequireStep } from './components/FlowParts';
import { RequireAuth } from './components/RequireAuth';
import type { FlowStep } from './lib/flowState';
import { CasesPage } from './pages/CasesPage';
import { ConsentPage } from './pages/ConsentPage';
import { ConversationPage } from './pages/ConversationPage';
import { DetailsPage } from './pages/DetailsPage';
import { LanguagePage } from './pages/LanguagePage';
import { OutputPage } from './pages/OutputPage';
import { ReviewPage } from './pages/ReviewPage';
import { SignInPage } from './pages/SignInPage';

/** A journey step that needs a signed-in (or guest) user and the earlier steps done. */
function Step({ step, children }: { step: FlowStep; children: ReactNode }): JSX.Element {
  return (
    <RequireAuth>
      <RequireStep step={step}>{children}</RequireStep>
    </RequireAuth>
  );
}

/** Route table. The router and providers are set up in `main.tsx`. */
export function App(): JSX.Element {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<LanguagePage />} />
        <Route
          path="consent"
          element={
            <RequireStep step="consent">
              <ConsentPage />
            </RequireStep>
          }
        />
        <Route
          path="talk"
          element={
            <Step step="talk">
              <ConversationPage />
            </Step>
          }
        />
        <Route
          path="details"
          element={
            <Step step="details">
              <DetailsPage />
            </Step>
          }
        />
        <Route
          path="review"
          element={
            <Step step="review">
              <ReviewPage />
            </Step>
          }
        />
        <Route
          path="output"
          element={
            <Step step="output">
              <OutputPage />
            </Step>
          }
        />
        <Route path="signin" element={<SignInPage />} />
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
