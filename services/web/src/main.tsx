import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserFetcher } from './api/Fetcher';
import { GatewayHttp } from './api/GatewayHttp';
import { RuntimeConfigClient } from './api/RuntimeConfigClient';
import { BrowserScheduler } from './api/Scheduler';
import { SessionClient } from './api/SessionClient';
import { BrowserSocketFactory } from './api/SocketPort';
import { MathRandomSource, SystemClock } from './api/SystemSources';
import { BrowserKeyValueStore, TimeframeMemory } from './api/TimeframeMemory';
import { DefaultWorkspaceFactory } from './api/Workspace';
import { RuntimeConfig } from './domain/RuntimeConfig';
import { App, AppServices } from './ui/App';
import { ConfigurationError } from './ui/ConfigurationError';
import { LocalTimeZone } from './ui/chart/LocalTimeZone';
import { LightweightChartAdapter } from './ui/chart/LightweightChartAdapter';
import './ui/styles.css';

const SOCKET_SCHEME = window.location.protocol === 'https:' ? 'wss' : 'ws';

const fetcher = new BrowserFetcher();
const session = new SessionClient(new GatewayHttp(fetcher));
const zone = new LocalTimeZone();

const servicesFor = (config: RuntimeConfig): AppServices => ({
  session,
  workspaces: new DefaultWorkspaceFactory(
    {
      instrument: config.instrument,
      socketUrl: `${SOCKET_SCHEME}://${window.location.host}/ws`,
      updateIntervalMs: config.updateIntervalMs,
      freshnessFloorMs: config.freshnessFloorMs,
    },
    {
      fetcher,
      sockets: new BrowserSocketFactory(),
      scheduler: new BrowserScheduler(),
      clock: new SystemClock(),
      random: new MathRandomSource(),
    },
    session,
  ),
  chartFactory: (container: HTMLElement) => new LightweightChartAdapter(container, zone),
  timeframes: new TimeframeMemory(new BrowserKeyValueStore()),
  timeZone: zone.name,
});

const root = document.getElementById('root');
if (root === null) {
  throw new Error('index.html has no #root element');
}
const page = createRoot(root);
// The page reads its configuration before anything else and draws nothing without it.
new RuntimeConfigClient(fetcher).load().then(
  (config) => {
    page.render(
      <StrictMode>
        <App services={servicesFor(config)} />
      </StrictMode>,
    );
  },
  (error: unknown) => {
    page.render(<ConfigurationError reason={error instanceof Error ? error.message : 'unknown'} />);
  },
);
// Scratch T-I5-06 case b: a push of one service warms its toolchain image only.
