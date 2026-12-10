import './i18n';
import './styles/fonts';
import './styles/index.css';

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router';
import { registerSW } from 'virtual:pwa-register';

import { App } from './App';
import { AuthProvider } from './lib/AuthProvider';
import { DevicesProvider } from './lib/devices';
import { FlowProvider } from './lib/flow';
import { healthQueryKey } from './lib/health';

const rootElement = document.getElementById('root');
if (!rootElement) {
  throw new Error('index.html is missing the #root element');
}

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 2 } },
});
// A sleeping free-tier backend takes about a minute to wake: keep checking for 90 s.
queryClient.setQueryDefaults(healthQueryKey, { retry: 17, retryDelay: 5_000 });

// Offline shell: the service worker caches the app so it opens without a connection.
registerSW({ immediate: true });

createRoot(rootElement).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <FlowProvider>
          <DevicesProvider>
            <BrowserRouter>
              <App />
            </BrowserRouter>
          </DevicesProvider>
        </FlowProvider>
      </AuthProvider>
    </QueryClientProvider>
  </StrictMode>,
);
