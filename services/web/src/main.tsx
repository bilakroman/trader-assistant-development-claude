import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserFetcher } from './api/Fetcher';
import { MarketFeed } from './api/MarketFeed';
import { RestClient } from './api/RestClient';
import { ServerMessageParser } from './api/ServerMessage';
import { BrowserSocketFactory } from './api/SocketPort';
import { WebSocketClient } from './api/WebSocketClient';
import { App } from './ui/App';
import { LightweightChartAdapter } from './ui/chart/LightweightChartAdapter';
import './ui/styles.css';

const INSTRUMENT = 'EURUSD';
const TIMEFRAME = 'M1';
const SOCKET_SCHEME = window.location.protocol === 'https:' ? 'wss' : 'ws';

const feed = new MarketFeed(
  new RestClient(new BrowserFetcher()),
  new WebSocketClient(
    new BrowserSocketFactory(),
    `${SOCKET_SCHEME}://${window.location.host}/ws`,
    new ServerMessageParser(),
  ),
  { instrument: INSTRUMENT, timeframe: TIMEFRAME },
);

const root = document.getElementById('root');
if (root === null) {
  throw new Error('index.html has no #root element');
}
createRoot(root).render(
  <StrictMode>
    <App feed={feed} chartFactory={(container) => new LightweightChartAdapter(container)} />
  </StrictMode>,
);
