import { ReplayProxy } from '../../../src/application/ReplayProxy';
import { UpstreamUnavailableError } from '../../../src/application/errors';
import { RecordingLogger } from '../support/fixtures';
import { StubUpstream } from '../support/fakes';

const CORRELATION_ID = '8a3c1c0e-2f55-4a5e-9d3e-5f6f5f0f9a01';
const PAUSED = {
  status: 200,
  contentType: 'application/json',
  body: '{"mode":"replay","state":"paused"}',
};
const CONFLICT = {
  status: 409,
  contentType: 'application/problem+json',
  body: '{"code":"CONFLICT"}',
};

describe('ReplayProxy', () => {
  it.each(['pause', 'resume'] as const)(
    'forwards %s to market-data with the correlation id and returns the answer unchanged',
    async (command) => {
      const upstream = new StubUpstream(PAUSED);
      const logger = new RecordingLogger();

      const result = await new ReplayProxy(upstream, logger)[command](CORRELATION_ID);

      expect(result).toEqual(PAUSED);
      expect(upstream.requests).toEqual([
        {
          method: 'POST',
          path: `/api/v1/source/${command}`,
          query: '',
          correlationId: CORRELATION_ID,
        },
      ]);
      expect(logger.lines[0]?.fields['correlation_id']).toBe(CORRELATION_ID);
    },
  );

  it.each(['pause', 'resume'] as const)('passes a 409 of %s on unchanged', async (command) => {
    const proxy = new ReplayProxy(new StubUpstream(CONFLICT), new RecordingLogger());

    const result = await proxy[command](CORRELATION_ID);

    expect(result).toEqual(CONFLICT);
  });

  it.each(['pause', 'resume'] as const)(
    'logs and rethrows an upstream failure of %s so that it is answered 502',
    async (command) => {
      const logger = new RecordingLogger();
      const failing = new StubUpstream(
        new UpstreamUnavailableError('market-data', 'connection refused'),
      );

      await expect(
        new ReplayProxy(failing, logger)[command](CORRELATION_ID),
      ).rejects.toBeInstanceOf(UpstreamUnavailableError);
      expect(logger.lines[0]).toMatchObject({
        level: 'error',
        fields: { correlation_id: CORRELATION_ID },
      });
    },
  );
});
