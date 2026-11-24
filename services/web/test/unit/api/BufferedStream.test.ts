import { describe, expect, it } from 'vitest';
import { BufferedStream } from '../../../src/api/BufferedStream';

const setup = () => {
  const applied: number[] = [];
  return { applied, stream: new BufferedStream<number>((message) => applied.push(message)) };
};

describe('BufferedStream', () => {
  it('holds messages until released', () => {
    const { applied, stream } = setup();

    stream.receive(1);
    stream.receive(2);

    expect(applied).toEqual([]);
  });

  it('applies the held messages in order on release, then later ones at once', () => {
    const { applied, stream } = setup();
    stream.receive(1);
    stream.receive(2);

    stream.release();
    stream.receive(3);

    expect(applied).toEqual([1, 2, 3]);
  });

  it('buffers again after hold and forgets what was held', () => {
    const { applied, stream } = setup();
    stream.receive(1);
    stream.release();

    stream.hold();
    stream.receive(2);
    stream.hold();
    stream.release();

    expect(applied).toEqual([1]);
  });

  it('stops applying the held messages when one of them holds the stream again (rewind)', () => {
    const applied: number[] = [];
    const stream: BufferedStream<number> = new BufferedStream<number>((message) => {
      applied.push(message);
      if (message === 2) {
        stream.hold();
      }
    });
    stream.receive(1);
    stream.receive(2);
    stream.receive(3);

    stream.release();

    expect(applied).toEqual([1, 2]);
  });
});
