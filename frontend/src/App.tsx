import type { JSX } from 'react';

import { HomePage } from './pages/HomePage';

/** App shell. Routing (React Router) arrives with the Cases page in Phase 1. */
export function App(): JSX.Element {
  return <HomePage />;
}
