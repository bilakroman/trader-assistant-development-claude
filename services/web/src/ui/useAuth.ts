import { useCallback, useEffect, useState } from 'react';
import { ApiProblemError, UnauthorizedError } from '../api/errors';
import { SessionClient } from '../api/SessionClient';

export type AuthStatus = 'checking' | 'loggedOut' | 'loggedIn';

export interface AuthState {
  readonly status: AuthStatus;
  readonly loginError: string | null;
  readonly busy: boolean;
  readonly login: (username: string, password: string) => Promise<void>;
  readonly logout: () => Promise<void>;
  /** The session ended elsewhere (401, close code 4401). */
  readonly sessionEnded: () => void;
}

const WRONG_CREDENTIALS = 'Wrong user name or password.';
const LOGIN_UNAVAILABLE = 'Login is temporarily unavailable. Try again.';

/** Session lifecycle of the page: check on load, login, logout and loss of the session. */
export function useAuth(session: SessionClient): AuthState {
  const [status, setStatus] = useState<AuthStatus>('checking');
  const [loginError, setLoginError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    session
      .current()
      .then(() => {
        if (active) {
          setStatus('loggedIn');
        }
      })
      .catch(() => {
        // No valid session, or the gateway cannot tell: the login screen is the way forward.
        if (active) {
          setStatus('loggedOut');
        }
      });
    return () => {
      active = false;
    };
  }, [session]);

  const login = useCallback(
    async (username: string, password: string): Promise<void> => {
      setBusy(true);
      setLoginError(null);
      try {
        await session.login(username, password);
        setStatus('loggedIn');
      } catch (error) {
        const refused = error instanceof UnauthorizedError || error instanceof ApiProblemError;
        setLoginError(
          refused && !(error instanceof ApiProblemError && error.retryable)
            ? WRONG_CREDENTIALS
            : LOGIN_UNAVAILABLE,
        );
      } finally {
        setBusy(false);
      }
    },
    [session],
  );

  const logout = useCallback(async (): Promise<void> => {
    try {
      await session.logout();
    } catch {
      // Logout is idempotent on the server; the page leaves the session either way.
    }
    setStatus('loggedOut');
  }, [session]);

  const sessionEnded = useCallback((): void => {
    setStatus('loggedOut');
  }, []);

  return { status, loginError, busy, login, logout, sessionEnded };
}
