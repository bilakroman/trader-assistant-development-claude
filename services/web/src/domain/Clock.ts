/** Source of the current time; injected so that rules stay testable. */
export interface Clock {
  nowMs(): number;
}

/** Source of random numbers in [0, 1); injected so that jitter stays testable. */
export interface RandomSource {
  next(): number;
}
