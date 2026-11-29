// Contract-bound stub gateway for the web checks (no real T-I2-07 gateway needed): session login
// (user "owner", password from MOCK_PASSWORD), candles for M1/M3/M5/M15, runs (start/stop/latest with 409),
// paged events and /ws with the subscribe protocol. A started run turns running after 1 s and
// publishes a MARKER every 10 s. Data is synthetic and lives in memory.
import { createServer } from 'node:http';
import { randomUUID } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { WebSocketServer } from 'ws';

const PORT = Number(process.env.PORT ?? 8080);
const PASSWORD = process.env.MOCK_PASSWORD ?? 'mock-password';
const MARKER_INTERVAL_MS = Number(process.env.MARKER_INTERVAL_MS ?? 10000);
const COOKIE = 'ta_session';
const MINUTES = { M1: 1, M3: 3, M5: 5, M15: 15 };
const history = JSON.parse(
  readFileSync(new URL('../fixtures/history.json', import.meta.url), 'utf8'),
).items;
const lastM1 = Date.parse(history.at(-1).open_time);

const sessions = new Set();
const runs = [];
const events = [];
const sockets = new Set();

const candlesFor = (timeframe) => {
  const step = MINUTES[timeframe] * 60000;
  const end = Math.floor(lastM1 / step) * step;
  return Array.from({ length: 300 }, (_, index) => {
    const base = history[index % history.length];
    return {
      ...base,
      timeframe,
      open_time: new Date(end - (299 - index) * step).toISOString().replace('.000Z', 'Z'),
      is_closed: true,
      sequence: index + 1,
    };
  });
};

const problem = (response, status, code) => {
  response.writeHead(status, { 'Content-Type': 'application/problem+json' });
  response.end(
    JSON.stringify({
      type: 'about:blank',
      title: code,
      status,
      code,
      retryable: status === 502,
      correlation_id: randomUUID(),
    }),
  );
};

const json = (response, status, body) => {
  response.writeHead(status, { 'Content-Type': 'application/json' });
  response.end(JSON.stringify(body));
};

const readBody = (request) =>
  new Promise((resolve) => {
    let data = '';
    request.on('data', (chunk) => (data += chunk));
    request.on('end', () => resolve(data === '' ? {} : JSON.parse(data)));
  });

const sessionOf = (request) => {
  const match = new RegExp(`${COOKIE}=([^;]+)`).exec(request.headers.cookie ?? '');
  return match !== null && sessions.has(match[1]) ? match[1] : null;
};

const publish = (type, payload) => {
  for (const socket of sockets) {
    socket.send(JSON.stringify({ type, payload }));
  }
};

const setState = (run, state, reason) => {
  const next = {
    ...run,
    state,
    state_version: run.state_version + 1,
    updated_at: new Date().toISOString().replace(/\.\d+Z/, 'Z'),
  };
  if (reason) next.state_reason = reason;
  runs[runs.indexOf(run)] = next;
  publish('run', next);
  return next;
};

const startMarkers = (runId) => {
  let sequence = 0;
  const timer = setInterval(() => {
    const run = runs.find((candidate) => candidate.run_id === runId);
    if (run === undefined || run.state !== 'running') {
      clearInterval(timer);
      return;
    }
    sequence += 1;
    const slot = Math.floor(Date.now() / 300000) * 300000;
    const event = {
      event_id: randomUUID(),
      run_id: runId,
      strategy_id: run.strategy_id,
      sequence,
      event_time: new Date(Math.min(slot, lastM1)).toISOString().replace('.000Z', 'Z'),
      type: 'MARKER',
      content: { text: `candle ${sequence * 5}` },
      details: { instrument: 'EURUSD', timeframe: 'M5' },
    };
    events.push(event);
    publish('strategy_event', event);
  }, MARKER_INTERVAL_MS);
};

const server = createServer(async (request, response) => {
  const url = new URL(request.url ?? '/', 'http://mock');
  const path = url.pathname;
  if (path.startsWith('/health/')) return json(response, 200, { status: 'ok' });
  if (path === '/api/v1/session') {
    if (request.method === 'POST') {
      const body = await readBody(request);
      if (body.username !== 'owner' || body.password !== PASSWORD)
        return problem(response, 401, 'UNAUTHORIZED');
      const id = randomUUID();
      sessions.add(id);
      response.setHeader('Set-Cookie', `${COOKIE}=${id}; HttpOnly; SameSite=Strict; Path=/`);
      return json(response, 200, { username: 'owner', idle_timeout_seconds: 1800 });
    }
    if (request.method === 'DELETE') {
      sessions.delete(sessionOf(request));
      response.writeHead(204).end();
      return undefined;
    }
    return sessionOf(request) === null
      ? problem(response, 401, 'UNAUTHORIZED')
      : json(response, 200, { username: 'owner', idle_timeout_seconds: 1800 });
  }
  if (sessionOf(request) === null) return problem(response, 401, 'UNAUTHORIZED');
  const parts = path.split('/').filter(Boolean);
  if (path === '/api/v1/candles') {
    const timeframe = url.searchParams.get('timeframe') ?? '';
    if (url.searchParams.get('instrument') !== 'EURUSD' || !(timeframe in MINUTES))
      return problem(response, 404, 'NOT_FOUND');
    return json(response, 200, { items: candlesFor(timeframe) });
  }
  if (path === '/api/v1/source') {
    return json(response, 200, {
      mode: 'generator',
      source: 'synthetic',
      instrument: 'EURUSD',
      state: 'running',
    });
  }
  if (path === '/api/v1/runs/latest') return json(response, 200, { run: runs.at(-1) ?? null });
  if (path === '/api/v1/runs' && request.method === 'POST') {
    const body = await readBody(request);
    if (typeof body.instrument !== 'string' || Object.keys(body).length !== 1)
      return problem(response, 400, 'VALIDATION_FAILED');
    if (body.instrument !== 'EURUSD') return problem(response, 404, 'NOT_FOUND');
    if (runs.some((run) => ['starting', 'running', 'stopping'].includes(run.state)))
      return problem(response, 409, 'CONFLICT');
    const now = new Date().toISOString().replace(/\.\d+Z/, 'Z');
    const run = {
      run_id: randomUUID(),
      strategy_id: 'every-fifth-candle',
      instrument: 'EURUSD',
      timeframe: 'M5',
      mode: 'live',
      state: 'starting',
      state_version: 1,
      created_at: now,
      updated_at: now,
    };
    runs.push(run);
    events.length = 0;
    publish('run', run);
    setTimeout(() => {
      const current = runs.find((candidate) => candidate.run_id === run.run_id);
      if (current?.state === 'starting') {
        setState(current, 'running');
        startMarkers(run.run_id);
      }
    }, 1000);
    return json(response, 202, run);
  }
  if (parts[3] !== undefined && parts[4] === 'stop' && request.method === 'POST') {
    const run = runs.find((candidate) => candidate.run_id === parts[3]);
    if (run === undefined) return problem(response, 404, 'NOT_FOUND');
    if (run.state === 'starting' || run.state === 'running') {
      const stopping = setState(run, 'stopping');
      setTimeout(() => setState(stopping, 'stopped', 'user_request'), 1000);
      return json(response, 202, stopping);
    }
    return json(response, 202, run);
  }
  if (parts[3] !== undefined && parts[4] === 'events') {
    const after = Number(url.searchParams.get('after_sequence') ?? 0);
    const rest = events.filter((event) => event.run_id === parts[3] && event.sequence > after);
    const items = rest.slice(0, 500);
    return json(response, 200, {
      items,
      next_after_sequence: rest.length > items.length ? items.at(-1).sequence : null,
    });
  }
  return problem(response, 404, 'NOT_FOUND');
});

const wss = new WebSocketServer({ noServer: true });
server.on('upgrade', (request, socket, head) => {
  if (new URL(request.url ?? '/', 'http://mock').pathname !== '/ws') return socket.destroy();
  if (sessionOf(request) === null) {
    socket.write('HTTP/1.1 401 Unauthorized\r\nContent-Length: 0\r\n\r\n');
    return socket.destroy();
  }
  wss.handleUpgrade(request, socket, head, (ws) => {
    sockets.add(ws);
    ws.on('close', () => sockets.delete(ws));
    ws.on('message', (data) => {
      const frame = JSON.parse(data.toString());
      ws.send(
        JSON.stringify({
          type: frame.action === 'subscribe' ? 'subscribed' : 'unsubscribed',
          subscription: frame.subscription,
        }),
      );
    });
  });
});

server.listen(PORT, '0.0.0.0', () => {
  console.log(JSON.stringify({ level: 'info', message: `mock gateway on ${PORT}` }));
});
