import { Clock, RandomSource } from '../domain/Clock';

/** The wall clock. */
export class SystemClock implements Clock {
  nowMs(): number {
    return Date.now();
  }
}

/** Math.random as a random source. */
export class MathRandomSource implements RandomSource {
  next(): number {
    return Math.random();
  }
}
