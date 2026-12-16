import { describe, expect, it } from 'vitest';
import { InvalidModelError } from '../../../src/domain/errors';
import { SourceRecord, SourceState } from '../../../src/domain/SourceState';

const generator: SourceRecord = {
  mode: 'generator',
  source: 'synthetic',
  instrument: 'EURUSD',
  state: 'running',
};
const replay: SourceRecord = {
  mode: 'replay',
  source: 'histdata',
  instrument: 'GBPUSD',
  state: 'running',
  cursor_time: '2025-01-02T08:01:00Z',
  data_first_time: '2025-01-01T22:00:00Z',
  data_last_time: '2026-11-13T21:58:00Z',
};

describe('SourceState', () => {
  it('describes the generator as synthetic data', () => {
    const source = SourceState.fromRecord(generator);

    expect(source.text).toBe('Synthetic data');
    expect(source.isSynthetic()).toBe(true);
    expect(source.isReplay()).toBe(false);
    expect(source.isFinished()).toBe(false);
  });

  it('describes a replay as historical data with the instrument and the position in UTC', () => {
    const source = SourceState.fromRecord(replay);

    expect(source.text).toBe('Historical data (histdata)');
    expect(source.instrument).toBe('GBPUSD');
    expect(source.isSynthetic()).toBe(false);
    expect(source.isReplay()).toBe(true);
    expect(source.cursorTime).toBe('2025-01-02T08:01:00Z');
    expect(source.cursorText()).toBe('2025-01-02 08:01 UTC');
  });

  it('knows a finished replay, which may have no cursor', () => {
    const source = SourceState.fromRecord({ ...replay, state: 'finished', cursor_time: undefined });

    expect(source.isFinished()).toBe(true);
    expect(source.cursorTime).toBeNull();
    expect(source.cursorText()).toBe('');
  });

  it('knows a paused replay, which can still be resumed', () => {
    const source = SourceState.fromRecord({ ...replay, state: 'paused' });

    expect(source.isPaused()).toBe(true);
    expect(source.isFinished()).toBe(false);
    expect(source.isPausable()).toBe(true);
  });

  it.each([
    { record: replay, pausable: true },
    { record: { ...replay, state: 'finished' }, pausable: false },
    { record: generator, pausable: false },
  ])('offers the pause only to a replay that has not finished: %#', ({ record, pausable }) => {
    expect(SourceState.fromRecord(record).isPausable()).toBe(pausable);
  });

  it('is inferred from the source of the candles before the endpoint answered', () => {
    const source = SourceState.inferred('histdata', 'EURUSD');

    expect(source.text).toBe('Historical data (histdata)');
    expect(source.isFinished()).toBe(false);
  });

  it.each([
    { mode: 'other' },
    { state: 'stopped' },
    { source: 'imaginary' },
    { cursor_time: 'yesterday' },
  ])('rejects a value the contract does not define: %j', (override) => {
    expect(() => SourceState.fromRecord({ ...replay, ...override })).toThrow(InvalidModelError);
  });
});
