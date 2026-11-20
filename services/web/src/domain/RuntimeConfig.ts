import { InvalidModelError } from './errors';

export interface RuntimeConfigRecord {
  readonly instrument?: unknown;
  readonly update_interval_ms?: unknown;
  readonly freshness_floor_ms?: unknown;
}

/** What the container tells the page at start (design-i3.md, web): instrument and timing of the stack. */
export class RuntimeConfig {
  private constructor(
    readonly instrument: string,
    readonly updateIntervalMs: number,
    readonly freshnessFloorMs: number,
  ) {}

  /** Fails fast, naming every missing or invalid key, so the page can say what is wrong. */
  static parse(record: RuntimeConfigRecord): RuntimeConfig {
    const { instrument, update_interval_ms: interval, freshness_floor_ms: floor } = record;
    const problems: string[] = [];
    if (typeof instrument !== 'string' || instrument === '') {
      problems.push('instrument');
    }
    if (typeof interval !== 'number' || !(interval > 0)) {
      problems.push('update_interval_ms');
    }
    if (typeof floor !== 'number' || !(floor >= 0)) {
      problems.push('freshness_floor_ms');
    }
    if (
      typeof instrument !== 'string' ||
      typeof interval !== 'number' ||
      typeof floor !== 'number' ||
      problems.length > 0
    ) {
      throw new InvalidModelError(`configuration is missing or invalid: ${problems.join(', ')}`);
    }
    return new RuntimeConfig(instrument, interval, floor);
  }
}
