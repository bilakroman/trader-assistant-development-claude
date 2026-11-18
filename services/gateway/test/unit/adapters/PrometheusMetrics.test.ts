import { PrometheusMetrics } from '../../../src/adapters/PrometheusMetrics';

describe('PrometheusMetrics', () => {
  it('exposes the metrics of docs/design.md and the runtime defaults', async () => {
    const metrics = new PrometheusMetrics();
    metrics.connectionOpened();
    metrics.connectionOpened();
    metrics.connectionClosed();
    metrics.frameSent('candle');
    metrics.bufferOverflowed();
    metrics.loginAttempt('failure');
    metrics.httpRequest('GET', '/api/v1/runs/:runId', 200, 0.01);

    const text = await metrics.render();

    expect(text).toContain('ws_connections 1');
    expect(text).toContain('ws_messages_sent_total{type="candle"} 1');
    expect(text).toContain('ws_buffer_overflow_total 1');
    expect(text).toContain('login_attempts_total{result="failure"} 1');
    expect(text).toContain(
      'http_requests_total{method="GET",route="/api/v1/runs/:runId",status="200"} 1',
    );
    expect(text).toContain('http_request_duration_seconds_count');
    expect(text).toContain('process_cpu_user_seconds_total');
    expect(metrics.contentType()).toContain('text/plain');
  });

  it('keeps separate counts per instance', async () => {
    const first = new PrometheusMetrics();
    new PrometheusMetrics().bufferOverflowed();

    expect(await first.render()).toContain('ws_buffer_overflow_total 0');
  });
});
