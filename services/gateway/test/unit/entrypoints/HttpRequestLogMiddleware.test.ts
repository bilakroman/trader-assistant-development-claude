import { EventEmitter } from 'node:events';
import type { NextFunction, Request, Response } from 'express';
import { HttpRequestLogMiddleware } from '../../../src/entrypoints/HttpRequestLogMiddleware';
import { RecordingLogger } from '../support/fixtures';

const CORRELATION_ID = '11111111-1111-4111-8111-111111111111';

function serve(
  logger: RecordingLogger,
  route: string | undefined,
  concretePath: string,
  status: number,
): void {
  const response = Object.assign(new EventEmitter(), {
    statusCode: status,
    locals: { correlationId: CORRELATION_ID },
  });
  const request = {
    method: 'GET',
    url: concretePath,
    route: route === undefined ? undefined : { path: route },
  };
  const next: NextFunction = () => undefined;
  new HttpRequestLogMiddleware(logger).use(
    request as unknown as Request,
    response as unknown as Response,
    next,
  );
  response.emit('finish');
}

describe('HttpRequestLogMiddleware', () => {
  it('logs a served request at info level with method, path template, status, duration and correlation id', () => {
    const logger = new RecordingLogger();

    serve(logger, '/api/v1/candles', '/api/v1/candles?instrument=EURUSD', 200);

    expect(logger.lines).toHaveLength(1);
    const [line] = logger.lines;
    expect(line?.level).toBe('info');
    expect(line?.message).toBe('request served');
    expect(Object.keys(line?.fields ?? {}).sort()).toEqual(
      ['correlation_id', 'duration_seconds', 'method', 'path_template', 'status'].sort(),
    );
    expect(line?.fields).toMatchObject({
      correlation_id: CORRELATION_ID,
      method: 'GET',
      path_template: '/api/v1/candles',
      status: 200,
    });
  });

  it.each(['/health/live', '/health/ready', '/metrics'])('logs %s at debug level only', (route) => {
    const logger = new RecordingLogger();

    serve(logger, route, route, 200);

    expect(logger.lines.map((line) => line.level)).toEqual(['debug']);
  });

  it('logs a request that matched no route as unmatched, never with its concrete path', () => {
    const logger = new RecordingLogger();

    serve(logger, undefined, '/wp-admin/secret', 404);

    expect(logger.lines[0]?.fields).toMatchObject({ path_template: 'unmatched', status: 404 });
    expect(JSON.stringify(logger.lines)).not.toContain('wp-admin');
  });
});
