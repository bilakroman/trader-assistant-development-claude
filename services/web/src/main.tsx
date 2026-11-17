import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserFetcher } from './api/Fetcher';
import { GatewayHttp } from './api/GatewayHttp';
import { BrowserScheduler } from './api/Scheduler';
import { SessionClient } from './api/SessionClient';
import { BrowserSocketFactory } from './api/SocketPort';
import { MathRandomSource, SystemClock } from './api/SystemSources';
import { BrowserKeyValueStore, TimeframeMemory } from './api/TimeframeMemory';
import { DefaultWorkspaceFactory } from './api/Workspace';
import { App } from './ui/App';
import { LocalTimeZone } from './ui/chart/LocalTimeZone';
import { LightweightChartAdapter } from './ui/chart/LightweightChartAdapter';
import './ui/styles.css';

const INSTRUMENT = 'EURUSD';
const SOCKET_SCHEME = window.location.protocol === 'https:' ? 'wss' : 'ws';
// Build-time copies of GENERATOR_CANDLE_INTERVAL_MS and GENERATOR_UPDATES_PER_CANDLE (compose build args).
const CANDLE_INTERVAL_MS = Number(import.meta.env.VITE_GENERATOR_CANDLE_INTERVAL_MS ?? '2000');
const UPDATES_PER_CANDLE = Number(import.meta.env.VITE_GENERATOR_UPDATES_PER_CANDLE ?? '4');

const fetcher = new BrowserFetcher();
const session = new SessionClient(new GatewayHttp(fetcher));
const zone = new LocalTimeZone();

const services = {
  session,
  workspaces: new DefaultWorkspaceFactory(
    {
      instrument: INSTRUMENT,
      socketUrl: `${SOCKET_SCHEME}://${window.location.host}/ws`,
      updateIntervalMs: CANDLE_INTERVAL_MS / UPDATES_PER_CANDLE,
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
};

const root = document.getElementById('root');
if (root === null) {
  throw new Error('index.html has no #root element');
}
createRoot(root).render(
  <StrictMode>
    <App services={services} />
  </StrictMode>,
);
