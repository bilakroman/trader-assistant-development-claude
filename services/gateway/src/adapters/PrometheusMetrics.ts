import { Counter, Gauge, Histogram, Registry, collectDefaultMetrics } from 'prom-client';
import { GatewayMetrics } from '../application/ports';

const HTTP_BUCKETS_SECONDS = [0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5];

/** The metrics of docs/design.md in Prometheus text format, with the runtime's default metrics. */
export class PrometheusMetrics implements GatewayMetrics {
  private readonly registry = new Registry();
  private readonly connections: Gauge;
  private readonly framesSent: Counter<'type'>;
  private readonly overflows: Counter;
  private readonly logins: Counter<'result'>;
  private readonly httpRequests: Counter<'method' | 'route' | 'status'>;
  private readonly httpDuration: Histogram<'method' | 'route' | 'status'>;

  constructor() {
    collectDefaultMetrics({ register: this.registry });
    this.connections = new Gauge({
      name: 'ws_connections',
      help: 'Open WebSocket connections',
      registers: [this.registry],
    });
    this.framesSent = new Counter({
      name: 'ws_messages_sent_total',
      help: 'Frames handed to WebSocket connections',
      labelNames: ['type'],
      registers: [this.registry],
    });
    this.overflows = new Counter({
      name: 'ws_buffer_overflow_total',
      help: 'Connections closed because their outgoing buffer overflowed',
      registers: [this.registry],
    });
    this.logins = new Counter({
      name: 'login_attempts_total',
      help: 'Login attempts by result',
      labelNames: ['result'],
      registers: [this.registry],
    });
    this.httpRequests = new Counter({
      name: 'http_requests_total',
      help: 'HTTP requests',
      labelNames: ['method', 'route', 'status'],
      registers: [this.registry],
    });
    this.httpDuration = new Histogram({
      name: 'http_request_duration_seconds',
      help: 'HTTP request duration',
      labelNames: ['method', 'route', 'status'],
      buckets: HTTP_BUCKETS_SECONDS,
      registers: [this.registry],
    });
  }

  loginAttempt(result: 'success' | 'failure'): void {
    this.logins.inc({ result });
  }

  connectionOpened(): void {
    this.connections.inc();
  }

  connectionClosed(): void {
    this.connections.dec();
  }

  frameSent(type: string): void {
    this.framesSent.inc({ type });
  }

  bufferOverflowed(): void {
    this.overflows.inc();
  }

  /** `route` is the route template, never the concrete path: labels carry no identifiers. */
  httpRequest(method: string, route: string, status: number, seconds: number): void {
    const labels = { method, route, status: String(status) };
    this.httpRequests.inc(labels);
    this.httpDuration.observe(labels, seconds);
  }

  render(): Promise<string> {
    return this.registry.metrics();
  }

  contentType(): string {
    return this.registry.contentType;
  }
}
