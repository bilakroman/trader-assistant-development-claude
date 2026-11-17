import { BoundedOutbox, CLOSE_TRY_AGAIN_LATER } from '../../../src/application/BoundedOutbox';
import { RecordingMetrics } from '../support/RecordingMetrics';
import { RecordingSink } from '../support/RecordingSink';

const flush = (): Promise<void> => new Promise((resolve) => setImmediate(resolve));

describe('BoundedOutbox', () => {
  let metrics: RecordingMetrics;

  beforeEach(() => {
    metrics = new RecordingMetrics();
  });

  it('sends frames in order', async () => {
    const sink = new RecordingSink();
    const outbox = new BoundedOutbox(sink, 10, metrics);

    outbox.enqueue('a', 'candle');
    outbox.enqueue('b', 'candle');
    await flush();

    expect(sink.frames).toEqual(['a', 'b']);
    expect(metrics.framesSent).toEqual(['candle', 'candle']);
  });

  it('closes with 1013 when more than capacity frames wait, and sends nothing afterwards', async () => {
    const sink = new RecordingSink(true);
    const outbox = new BoundedOutbox(sink, 2, metrics);

    outbox.enqueue('in-flight', 'candle');
    outbox.enqueue('w1', 'candle');
    outbox.enqueue('w2', 'candle');
    outbox.enqueue('overflow', 'candle');
    sink.releaseOne();
    await flush();

    expect(sink.closes).toEqual([
      { code: CLOSE_TRY_AGAIN_LATER, reason: 'outgoing buffer overflow' },
    ]);
    expect(sink.frames).toEqual(['in-flight']);
    expect(metrics.overflows).toBe(1);
  });

  it('keeps draining after the network took a frame', async () => {
    const sink = new RecordingSink(true);
    const outbox = new BoundedOutbox(sink, 1, metrics);

    outbox.enqueue('a', 'candle');
    outbox.enqueue('b', 'candle');
    sink.releaseOne();
    await flush();
    sink.releaseOne();
    await flush();

    expect(sink.frames).toEqual(['a', 'b']);
    expect(sink.closes).toEqual([]);
  });

  it('rejects a capacity below one', () => {
    expect(() => new BoundedOutbox(new RecordingSink(), 0, new RecordingMetrics())).toThrow(
      RangeError,
    );
  });
});
