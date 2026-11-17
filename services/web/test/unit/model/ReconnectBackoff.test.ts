import { describe, expect, it } from 'vitest';
import { ReconnectBackoff } from '../../../src/domain/ReconnectBackoff';
import { FixedRandom } from '../../support/Doubles';

const delays = (random: number): number[] => {
  const backoff = new ReconnectBackoff(new FixedRandom(random));
  return [0, 1, 2, 3, 4, 5, 10].map((failed) => backoff.delayMs(failed));
};

describe('ReconnectBackoff', () => {
  it('doubles from 1 s and is capped at 15 s without jitter', () => {
    expect(delays(0)).toEqual([1000, 2000, 4000, 8000, 15000, 15000, 15000]);
  });

  it('adds at most 20 % jitter and never exceeds the 15 s cap', () => {
    const upper = delays(0.999999);

    expect(upper).toEqual([1200, 2400, 4800, 9600, 15000, 15000, 15000]);
  });

  it('scales the jitter with the random number', () => {
    expect(delays(0.5)).toEqual([1100, 2200, 4400, 8800, 15000, 15000, 15000]);
  });
});
