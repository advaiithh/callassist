import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useState,
  type JSX,
  type ReactNode,
} from 'react';

import { setTokenProvider } from './api';
import { createAuthClient, type AppUser, type AuthClient } from './auth';

export type AuthStatus = 'loading' | 'signedIn' | 'signedOut';

export interface AuthState {
  status: AuthStatus;
  user: AppUser | null;
  client: AuthClient | null;
}

const AuthContext = createContext<AuthState>({ status: 'loading', user: null, client: null });

interface AuthProviderProps {
  children: ReactNode;
  /** Inject a client (tests); otherwise one is created for the configured mode. */
  client?: AuthClient;
}

/** Tracks the signed-in user and hands the API client a token provider. */
export function AuthProvider({ children, client: injected }: AuthProviderProps): JSX.Element {
  const [client, setClient] = useState<AuthClient | null>(injected ?? null);
  const [user, setUser] = useState<AppUser | null>(null);
  const [status, setStatus] = useState<AuthStatus>('loading');

  useEffect(() => {
    if (client) {
      return;
    }
    let cancelled = false;
    void createAuthClient().then((created) => {
      if (!cancelled) {
        setClient(created);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [client]);

  useEffect(() => {
    if (!client) {
      return;
    }
    setTokenProvider(() => client.getIdToken());
    return client.subscribe((next) => {
      setUser(next);
      setStatus(next ? 'signedIn' : 'signedOut');
    });
  }, [client]);

  const value = useMemo(() => ({ status, user, client }), [status, user, client]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

/** The current sign-in state. */
// eslint-disable-next-line react-refresh/only-export-components -- hook belongs with its provider
export function useAuth(): AuthState {
  return useContext(AuthContext);
}
