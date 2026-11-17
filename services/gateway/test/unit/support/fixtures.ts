import { LogFields, Logger } from '../../../src/application/ports';

export const CANDLE_PAYLOAD = {
  instrument: 'EURUSD',
  timeframe: 'M1',
  open_time: '2026-01-05T00:00:00Z',
  open: '1.08000',
  high: '1.08100',
  low: '1.07900',
  close: '1.08050',
  is_closed: false,
  source: 'synthetic',
  sequence: 7,
};

export const EVENT_PAYLOAD = {
  event_id: '6f1c0f5e-52f4-5a7b-9b52-1d0f6d6f3a11',
  run_id: '0b7e3a8c-1d6e-4c0e-8f53-2a0f9c1d4e77',
  strategy_id: 'every-fifth-candle',
  sequence: 1,
  event_time: '2026-01-05T00:04:00Z',
  type: 'MARKER',
  content: { text: '5' },
  details: { instrument: 'EURUSD', timeframe: 'M1', price: '1.08050' },
};

export const RUN_PAYLOAD = {
  run_id: '6f1c2a9e-3b7d-4c55-9a51-2d0f8e4b7c11',
  strategy_id: 'every-fifth-candle',
  instrument: 'EURUSD',
  timeframe: 'M5',
  mode: 'live',
  state: 'running',
  state_version: 2,
  created_at: '2026-11-20T10:00:00.120Z',
  started_at: '2026-11-20T10:00:01.480Z',
  updated_at: '2026-11-20T10:00:01.480Z',
};

export function runMessage(payload: Record<string, unknown> = {}): string {
  return JSON.stringify({
    message_id: '0b9f1e8e-56a1-5d6c-8f0e-2c1a9f6d3e21',
    type: 'run.state_changed',
    schema_version: 1,
    produced_at: '2026-11-20T10:00:01.510Z',
    producer: 'strategy-management',
    payload: { ...RUN_PAYLOAD, ...payload },
  });
}

export function candleMessage(
  overrides: Record<string, unknown> = {},
  type = 'candle.updated',
): string {
  return JSON.stringify({
    message_id: '1f1c0f5e-52f4-4a7b-9b52-1d0f6d6f3a11',
    type,
    schema_version: 1,
    produced_at: '2026-01-05T00:00:01Z',
    producer: 'market-data',
    ...overrides,
    payload: {
      ...CANDLE_PAYLOAD,
      is_closed: type === 'candle.closed',
      ...(overrides['payload'] as object | undefined),
    },
  });
}

export function eventMessage(payload: Record<string, unknown> = {}): string {
  return JSON.stringify({
    message_id: EVENT_PAYLOAD.event_id,
    type: 'strategy.event',
    schema_version: 1,
    produced_at: '2026-01-05T00:04:01Z',
    producer: 'strategy-execution',
    payload: { ...EVENT_PAYLOAD, ...payload },
  });
}

export interface LoggedLine {
  readonly level: string;
  readonly message: string;
  readonly fields: LogFields;
}

/** Test double of the Logger port that keeps what was logged. */
export class RecordingLogger implements Logger {
  readonly lines: LoggedLine[] = [];

  debug(message: string, fields: LogFields = {}): void {
    this.lines.push({ level: 'debug', message, fields });
  }

  info(message: string, fields: LogFields = {}): void {
    this.lines.push({ level: 'info', message, fields });
  }

  warn(message: string, fields: LogFields = {}): void {
    this.lines.push({ level: 'warn', message, fields });
  }

  error(message: string, fields: LogFields = {}): void {
    this.lines.push({ level: 'error', message, fields });
  }
}
