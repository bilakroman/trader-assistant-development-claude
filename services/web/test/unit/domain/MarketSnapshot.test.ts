import { describe, expect, it } from 'vitest';
import { Candle } from '../../../src/domain/Candle';
import { CandleSeries } from '../../../src/domain/CandleSeries';
import { EventLog } from '../../../src/domain/EventLog';
import { MarketSnapshot } from '../../../src/domain/MarketSnapshot';
import { StrategyEvent } from '../../../src/domain/StrategyEvent';
import { Fixtures } from '../../support/fixtures';

describe('MarketSnapshot', () => {
  it('is empty before any data arrived', () => {
    const snapshot = MarketSnapshot.empty();

    expect(snapshot.candleCount).toBe(0);
    expect(snapshot.markerCount).toBe(0);
    expect(snapshot.lastOpenTime()).toBe('');
    expect(snapshot.lastClose()).toBe('');
    expect(snapshot.isSynthetic()).toBe(false);
    expect(snapshot.markerTimes()).toBe('');
  });

  it('describes the last candle and the drawn markers', () => {
    const series = new CandleSeries('EURUSD', 'M1');
    series.apply(new Candle(Fixtures.candle({ open_time: '2026-01-05T00:00:00Z', sequence: 1 })));
    series.apply(
      new Candle(
        Fixtures.candle({ open_time: '2026-01-05T00:01:00Z', sequence: 2, close: '1.09000' }),
      ),
    );
    const log = new EventLog();
    log.add(new StrategyEvent(Fixtures.event({ event_time: '2026-01-05T00:00:00Z' })));

    const snapshot = MarketSnapshot.of(series, log);

    expect(snapshot.candleCount).toBe(2);
    expect(snapshot.lastOpenTime()).toBe('2026-01-05T00:01:00Z');
    expect(snapshot.lastClose()).toBe('1.09000');
    expect(snapshot.isSynthetic()).toBe(true);
    expect(snapshot.markerCount).toBe(1);
    expect(snapshot.markerTimes()).toBe('2026-01-05T00:00:00Z');
  });

  it('joins several marker times with commas', () => {
    const series = new CandleSeries('EURUSD', 'M1');
    series.apply(new Candle(Fixtures.candle({ open_time: '2026-01-05T00:00:00Z', sequence: 1 })));
    series.apply(new Candle(Fixtures.candle({ open_time: '2026-01-05T00:05:00Z', sequence: 2 })));
    const log = new EventLog();
    log.add(
      new StrategyEvent(Fixtures.event({ event_id: 'b', event_time: '2026-01-05T00:05:00Z' })),
    );
    log.add(
      new StrategyEvent(Fixtures.event({ event_id: 'a', event_time: '2026-01-05T00:00:00Z' })),
    );

    expect(MarketSnapshot.of(series, log).markerTimes()).toBe(
      '2026-01-05T00:00:00Z,2026-01-05T00:05:00Z',
    );
  });
});
