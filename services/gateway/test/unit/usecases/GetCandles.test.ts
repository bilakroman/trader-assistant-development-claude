import { GetCandles } from '../../../src/application/GetCandles';
import { UpstreamUnavailableError } from '../../../src/application/errors';
import { ValidationError } from '../../../src/domain/errors';
import { RecordingLogger } from '../support/fixtures';
import { StubUpstream } from '../support/fakes';

const CORRELATION_ID = '8a3c1c0e-2f55-4a5e-9d3e-5f6f5f0f9a01';
const RAW = { instrument: 'EURUSD', timeframe: 'M1' };
const OK = { status: 200, contentType: 'application/json', body: '{"items": []}' };

describe('GetCandles', () => {
  it('forwards the query with the correlation id and returns the upstream answer unchanged', async () => {
    const upstream = new StubUpstream(OK);
    const logger = new RecordingLogger();

    const result = await new GetCandles(upstream, logger).execute(RAW, CORRELATION_ID);

    expect(result).toEqual(OK);
    expect(upstream.requests).toEqual([
      {
        method: 'GET',
        path: '/api/v1/candles',
        query: 'instrument=EURUSD&timeframe=M1',
        correlationId: CORRELATION_ID,
      },
    ]);
    expect(logger.lines[0]?.fields['correlation_id']).toBe(CORRELATION_ID);
  });

  it('returns a problem body of market-data unchanged', async () => {
    const problem = {
      status: 404,
      contentType: 'application/problem+json',
      body: '{"code":"NOT_FOUND"}',
    };

    const result = await new GetCandles(new StubUpstream(problem), new RecordingLogger()).execute(
      RAW,
      CORRELATION_ID,
    );

    expect(result).toEqual(problem);
  });

  it('rejects an invalid query without calling market-data', async () => {
    const upstream = new StubUpstream(OK);

    await expect(
      new GetCandles(upstream, new RecordingLogger()).execute({}, CORRELATION_ID),
    ).rejects.toBeInstanceOf(ValidationError);
    expect(upstream.requests).toHaveLength(0);
  });

  it('logs and rethrows an upstream failure', async () => {
    const logger = new RecordingLogger();
    const failing = new StubUpstream(
      new UpstreamUnavailableError('market-data', 'connection refused'),
    );

    await expect(
      new GetCandles(failing, logger).execute(RAW, CORRELATION_ID),
    ).rejects.toBeInstanceOf(UpstreamUnavailableError);
    expect(logger.lines[0]).toMatchObject({
      level: 'error',
      fields: { correlation_id: CORRELATION_ID },
    });
  });
});
