import { GetMarketSource } from '../../../src/application/GetMarketSource';
import { UpstreamUnavailableError } from '../../../src/application/errors';
import { RecordingLogger } from '../support/fixtures';
import { StubUpstream } from '../support/fakes';

const CORRELATION_ID = '8a3c1c0e-2f55-4a5e-9d3e-5f6f5f0f9a01';
const OK = {
  status: 200,
  contentType: 'application/json',
  body: '{"mode":"generator","state":"running"}',
};

describe('GetMarketSource', () => {
  it('forwards the request with the correlation id and returns the upstream answer unchanged', async () => {
    const upstream = new StubUpstream(OK);
    const logger = new RecordingLogger();

    const result = await new GetMarketSource(upstream, logger).execute(CORRELATION_ID);

    expect(result).toEqual(OK);
    expect(upstream.requests).toEqual([
      { method: 'GET', path: '/api/v1/source', query: '', correlationId: CORRELATION_ID },
    ]);
    expect(logger.lines[0]?.fields['correlation_id']).toBe(CORRELATION_ID);
  });

  it('logs and rethrows an upstream failure so that it is answered 502', async () => {
    const logger = new RecordingLogger();
    const failing = new StubUpstream(
      new UpstreamUnavailableError('market-data', 'connection refused'),
    );

    await expect(
      new GetMarketSource(failing, logger).execute(CORRELATION_ID),
    ).rejects.toBeInstanceOf(UpstreamUnavailableError);
    expect(logger.lines[0]).toMatchObject({
      level: 'error',
      fields: { correlation_id: CORRELATION_ID },
    });
  });
});
