import { HttpUpstreamService } from '../../../src/adapters/HttpUpstreamService';
import { UpstreamUnavailableError } from '../../../src/application/errors';

const REQUEST = {
  method: 'GET',
  path: '/api/v1/runs/latest',
  query: '',
  correlationId: '8a3c1c0e-2f55-4a5e-9d3e-5f6f5f0f9a01',
} as const;

function answer(status: number, contentType: string, body: string): void {
  jest
    .spyOn(globalThis, 'fetch')
    .mockResolvedValue(new Response(body, { status, headers: { 'content-type': contentType } }));
}

describe('HttpUpstreamService', () => {
  const service = new HttpUpstreamService('strategy-management', 'http://sm:8080');

  afterEach(() => {
    jest.restoreAllMocks();
  });

  it('sends the method, the query, the body and the correlation id to the service', async () => {
    answer(202, 'application/json', '{"run_id":"x"}');

    const result = await service.forward({
      method: 'POST',
      path: '/api/v1/runs',
      query: 'a=1',
      body: '{"instrument":"EURUSD"}',
      correlationId: REQUEST.correlationId,
    });

    const [url, init] = jest.mocked(fetch).mock.calls[0] ?? [];
    expect(url).toBe('http://sm:8080/api/v1/runs?a=1');
    expect(init).toMatchObject({
      method: 'POST',
      body: '{"instrument":"EURUSD"}',
      headers: { 'X-Correlation-Id': REQUEST.correlationId, 'Content-Type': 'application/json' },
    });
    expect(result).toEqual({
      status: 202,
      contentType: 'application/json',
      body: '{"run_id":"x"}',
    });
  });

  it('passes a 4xx problem body through unchanged', async () => {
    answer(409, 'application/problem+json; charset=utf-8', '{"code":"CONFLICT"}');

    expect(await service.forward(REQUEST)).toEqual({
      status: 409,
      contentType: 'application/problem+json',
      body: '{"code":"CONFLICT"}',
    });
  });

  it.each([
    [500, 'application/problem+json'],
    [503, 'text/plain'],
    [404, 'text/html'],
    [401, 'application/problem+json'],
    [403, 'application/problem+json'],
    [302, 'application/json'],
  ])('treats the answer %i (%s) as the service being unavailable', async (status, type) => {
    answer(status, type, 'x');

    await expect(service.forward(REQUEST)).rejects.toMatchObject({
      name: 'UpstreamUnavailableError',
      service: 'strategy-management',
    });
  });

  it('treats a failed request as the service being unavailable', async () => {
    jest.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('fetch failed'));

    await expect(service.forward(REQUEST)).rejects.toBeInstanceOf(UpstreamUnavailableError);
  });
});
