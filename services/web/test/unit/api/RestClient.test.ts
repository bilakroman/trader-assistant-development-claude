import { describe, expect, it } from 'vitest';
import { InvalidPayloadError, RestRequestError } from '../../../src/api/errors';
import { RestClient } from '../../../src/api/RestClient';
import { ContractSchemas } from '../../support/ContractSchemas';
import { FakeFetcher } from '../../support/FakeFetcher';
import { Fixtures } from '../../support/fixtures';

describe('RestClient', () => {
  it('requests the history of the instrument and timeframe', async () => {
    const fetcher = new FakeFetcher();
    const client = new RestClient(fetcher);

    const pending = client.fetchCandles('EURUSD', 'M1');
    fetcher.respond(200, { items: [] });
    await pending;

    expect(fetcher.requests).toEqual(['/api/v1/candles?instrument=EURUSD&timeframe=M1']);
  });

  it('returns the candles of the response in order', async () => {
    const fetcher = new FakeFetcher();
    const client = new RestClient(fetcher);

    const pending = client.fetchCandles('EURUSD', 'M1');
    fetcher.respond(200, Fixtures.history());
    const candles = await pending;

    expect(candles).toHaveLength(Fixtures.history().items.length);
    expect(candles[0]?.openTime).toBe('2026-01-05T00:00:00Z');
  });

  it('serves fixture history that satisfies the candle schema', () => {
    const isCandle = new ContractSchemas().candle();

    expect(Fixtures.history().items.every((item) => isCandle(item))).toBe(true);
  });

  it('fails on a non-200 status', async () => {
    const fetcher = new FakeFetcher();
    const pending = new RestClient(fetcher).fetchCandles('EURUSD', 'M1');
    fetcher.respond(502, {});

    await expect(pending).rejects.toBeInstanceOf(RestRequestError);
  });

  it('fails on a body without items', async () => {
    const fetcher = new FakeFetcher();
    const pending = new RestClient(fetcher).fetchCandles('EURUSD', 'M1');
    fetcher.respond(200, { candles: [] });

    await expect(pending).rejects.toBeInstanceOf(InvalidPayloadError);
  });
});
