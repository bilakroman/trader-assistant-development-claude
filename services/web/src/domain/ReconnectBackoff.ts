import { RandomSource } from './Clock';

const BASE_DELAY_MS = 1000;
const MAX_DELAY_MS = 15_000;
const MAX_JITTER_RATIO = 0.2;

/** Exponential backoff of ws-protocol.md: 1 s, 2 s, 4 s, ... plus up to 20 % jitter, never above 15 s. */
export class ReconnectBackoff {
  constructor(private readonly random: RandomSource) {}

  /** Delay before the next attempt, given how many attempts in a row have failed. */
  delayMs(failedAttempts: number): number {
    const base = BASE_DELAY_MS * 2 ** failedAttempts;
    // The cap is applied after the jitter so that no delay ever exceeds 15 s, the stricter reading.
    return Math.min(Math.round(base * (1 + MAX_JITTER_RATIO * this.random.next())), MAX_DELAY_MS);
  }
}
