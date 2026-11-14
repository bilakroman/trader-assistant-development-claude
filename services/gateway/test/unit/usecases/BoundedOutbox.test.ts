import { BoundedOutbox, CLOSE_TRY_AGAIN_LATER } from '../../../src/application/BoundedOutbox';
import { RecordingSink } from '../support/RecordingSink';

const flush = (): Promise<void> => new Promise((resolve) => setImmediate(resolve));

describe('BoundedOutbox', () => {
  it('sends frames in order', async () => {
    const sink = new RecordingSink();
    const outbox = new BoundedOutbox(sink, 10);

    outbox.enqueue('a');
    outbox.enqueue('b');
    await flush();

    expect(sink.frames).toEqual(['a', 'b']);
  });

  it('closes with 1013 when more than capacity frames wait, and sends nothing afterwards', async () => {
    const sink = new RecordingSink(true);
    const outbox = new BoundedOutbox(sink, 2);

    outbox.enqueue('in-flight');
    outbox.enqueue('w1');
    outbox.enqueue('w2');
    outbox.enqueue('overflow');
    sink.releaseOne();
    await flush();

    expect(sink.closes).toEqual([
      { code: CLOSE_TRY_AGAIN_LATER, reason: 'outgoing buffer overflow' },
    ]);
    expect(sink.frames).toEqual(['in-flight']);
  });

  it('keeps draining after the network took a frame', async () => {
    const sink = new RecordingSink(true);
    const outbox = new BoundedOutbox(sink, 1);

    outbox.enqueue('a');
    outbox.enqueue('b');
    sink.releaseOne();
    await flush();
    sink.releaseOne();
    await flush();

    expect(sink.frames).toEqual(['a', 'b']);
    expect(sink.closes).toEqual([]);
  });

  it('rejects a capacity below one', () => {
    expect(() => new BoundedOutbox(new RecordingSink(), 0)).toThrow(RangeError);
  });
});
