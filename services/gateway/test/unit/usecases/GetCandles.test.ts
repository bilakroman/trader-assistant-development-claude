import { GetCandles } from '../../../src/application/GetCandles';
import { UpstreamUnavailableError } from '../../../src/application/errors';
import { CandleHistoryClient } from '../../../src/application/ports';
import { CandleQuery } from '../../../src/domain/CandleQuery';
import { ValidationError } from '../../../src/domain/errors';
import { RecordingLogger } from '../support/fixtures';

const CORRELATION_ID = '8a3c1c0e-2f55-4a5e-9d3e-5f6f5f0f9a01';
const RAW = { instrument: 'EURUSD', timeframe: 'M1' };

class FakeHistory implements CandleHistoryClient {
  readonly calls: { query: string; correlationId: string }[] = [];

  constructor(private readonly outcome: string | Error) {}

  fetchCandles(query: CandleQuery, correlationId: string): Promise<string> {
    this.calls.push({ query: query.toQueryString(), correlationId });
    return this.outcome instanceof Error
      ? Promise.reject(this.outcome)
      : Promise.resolve(this.outcome);
  }

  isReachable(): Promise<boolean> {
    return Promise.resolve(true);
  }
}

describe('GetCandles', () => {
  it('forwards the query with the correlation id and returns the upstream body unchanged', async () => {
    const history = new FakeHistory('{"items": []}');
    const logger = new RecordingLogger();

    const body = await new GetCandles(history, logger).execute(RAW, CORRELATION_ID);

    expect(body).toBe('{"items": []}');
    expect(history.calls).toEqual([
      { query: 'instrument=EURUSD&timeframe=M1', correlationId: CORRELATION_ID },
    ]);
    expect(logger.lines[0]?.fields['correlation_id']).toBe(CORRELATION_ID);
  });

  it('rejects an invalid query without calling market-data', async () => {
    const history = new FakeHistory('{}');

    await expect(
      new GetCandles(history, new RecordingLogger()).execute({}, CORRELATION_ID),
    ).rejects.toBeInstanceOf(ValidationError);
    expect(history.calls).toHaveLength(0);
  });

  it('logs and rethrows an upstream failure', async () => {
    const logger = new RecordingLogger();
    const failing = new FakeHistory(new UpstreamUnavailableError('connection refused'));

    await expect(
      new GetCandles(failing, logger).execute(RAW, CORRELATION_ID),
    ).rejects.toBeInstanceOf(UpstreamUnavailableError);
    expect(logger.lines[0]).toMatchObject({
      level: 'error',
      fields: { correlation_id: CORRELATION_ID },
    });
  });
});
