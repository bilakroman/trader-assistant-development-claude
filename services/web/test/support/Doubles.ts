import { Clock, RandomSource } from '../../src/domain/Clock';
import { ScheduledCall, Scheduler } from '../../src/api/Scheduler';

/** A clock the test moves by hand. */
export class FakeClock implements Clock {
  constructor(private now = Date.parse('2026-01-05T05:00:00Z')) {}

  nowMs(): number {
    return this.now;
  }

  advance(milliseconds: number): void {
    this.now += milliseconds;
  }
}

/** A random source that returns a fixed value. */
export class FixedRandom implements RandomSource {
  constructor(private readonly value = 0) {}

  next(): number {
    return this.value;
  }
}

interface Entry {
  readonly action: () => void;
  readonly delayMs: number;
  cancelled: boolean;
  done: boolean;
}

/** A scheduler whose calls run only when the test says so. */
export class ManualScheduler implements Scheduler {
  private readonly entries: Entry[] = [];

  schedule(action: () => void, delayMs: number): ScheduledCall {
    const entry: Entry = { action, delayMs, cancelled: false, done: false };
    this.entries.push(entry);
    return {
      cancel: (): void => {
        entry.cancelled = true;
      },
    };
  }

  /** Delays of the calls that are still waiting, in the order they were scheduled. */
  get pendingDelays(): number[] {
    return this.entries.filter((e) => !e.cancelled && !e.done).map((e) => e.delayMs);
  }

  /** Runs the oldest waiting call; returns its delay. */
  runNext(): number {
    const entry = this.entries.find((e) => !e.cancelled && !e.done);
    if (entry === undefined) {
      throw new Error('nothing is scheduled');
    }
    entry.done = true;
    entry.action();
    return entry.delayMs;
  }
}

/** Lets promise callbacks run: a macrotask turn is enough for the fakes, which resolve at once. */
export const flushPromises = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));
