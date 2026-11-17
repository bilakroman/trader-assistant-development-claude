import { useState } from 'react';
import { SessionClient } from '../api/SessionClient';
import { TimeframeMemory } from '../api/TimeframeMemory';
import { WorkspaceFactory } from '../api/Workspace';
import { ChartFactory } from './chart/ChartAdapter';
import { LoginScreen } from './LoginScreen';
import { useAuth } from './useAuth';
import { WorkspaceScreen } from './WorkspaceScreen';

export interface AppServices {
  readonly session: SessionClient;
  readonly workspaces: WorkspaceFactory;
  readonly chartFactory: ChartFactory;
  readonly timeframes: TimeframeMemory;
  readonly timeZone: string;
}

interface AppProps {
  readonly services: AppServices;
}

/** Login screen until there is a session, then the workspace. Every login gets a fresh workspace. */
export function App({ services }: AppProps) {
  const auth = useAuth(services.session);

  if (auth.status === 'checking') {
    return <main className="login" aria-busy="true" />;
  }
  if (auth.status === 'loggedOut') {
    return <LoginScreen error={auth.loginError} busy={auth.busy} onSubmit={auth.login} />;
  }
  return <LoggedIn services={services} onLogout={auth.logout} onSessionEnded={auth.sessionEnded} />;
}

interface LoggedInProps {
  readonly services: AppServices;
  readonly onLogout: () => Promise<void>;
  readonly onSessionEnded: () => void;
}

function LoggedIn({ services, onLogout, onSessionEnded }: LoggedInProps) {
  const [workspace] = useState(() =>
    services.workspaces.create(services.timeframes.restore()),
  );

  return (
    <WorkspaceScreen
      workspace={workspace}
      chartFactory={services.chartFactory}
      timeframes={services.timeframes}
      timeZone={services.timeZone}
      onLogout={() => {
        void onLogout();
      }}
      onSessionEnded={onSessionEnded}
    />
  );
}
