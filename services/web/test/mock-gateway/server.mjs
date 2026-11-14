// Mock gateway for the web checks: serves fixture history on /api/v1/candles and, on /ws, answers
// subscriptions and pushes the fixture live frames once both channels are subscribed.
import { createServer } from 'node:http';
import { readFileSync } from 'node:fs';
import { WebSocketServer } from 'ws';

const PORT = Number(process.env.PORT ?? 8080);
const PUSH_DELAY_MS = Number(process.env.PUSH_DELAY_MS ?? 1500);
const fixture = (name) => readFileSync(new URL(`../fixtures/${name}`, import.meta.url), 'utf8');
const history = fixture('history.json');
const liveFrames = JSON.parse(fixture('live-frames.json'));

const server = createServer((request, response) => {
  const path = new URL(request.url ?? '/', 'http://mock').pathname;
  if (path === '/api/v1/candles') {
    response.writeHead(200, { 'Content-Type': 'application/json' });
    response.end(history);
  } else if (path.startsWith('/health/')) {
    response.writeHead(200, { 'Content-Type': 'application/json' });
    response.end('{"status":"ok"}');
  } else {
    response.writeHead(404).end();
  }
});

const sockets = new WebSocketServer({ server, path: '/ws' });
sockets.on('connection', (socket) => {
  let subscribed = 0;
  socket.on('message', (data) => {
    const frame = JSON.parse(data.toString());
    socket.send(JSON.stringify({ type: 'subscribed', subscription: frame.subscription }));
    subscribed += 1;
    if (subscribed === 2) {
      setTimeout(() => {
        for (const live of liveFrames) {
          socket.send(JSON.stringify(live));
        }
      }, PUSH_DELAY_MS);
    }
  });
});

server.listen(PORT, '0.0.0.0', () => {
  console.log(JSON.stringify({ level: 'info', message: `mock gateway on ${PORT}` }));
});
