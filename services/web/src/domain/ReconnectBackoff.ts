import { RandomSource } from './Clock';

const BASE_DELAY_MS = 1000;
const MAX_DELAY_MS = 15_000;
const MAX_JITTER_RATIO = 0.2;

/** Exponential backoff of ws-protocol.md: 1 s, 2 s, 4 s, ... capped at 15 s, plus up to 20 % jitter. */
export class ReconnectBackoff {
  constructor(private readonly random: RandomSource) {}

  /** Delay before the next attempt, given how many attempts in a row have failed. */
  delayMs(failedAttempts: number): number {
    const base = Math.min(BASE_DELAY_MS * 2 ** failedAttempts, MAX_DELAY_MS);
    return Math.round(base * (1 + MAX_JITTER_RATIO * this.random.next()));
  }
}
