import { FrameSink, GatewayMetrics } from './ports';

export const CLOSE_TRY_AGAIN_LATER = 1013;

/**
 * Outgoing frames of one connection. At most `capacity` frames wait for the network;
 * one more closes the connection with code 1013 instead of growing without bound.
 */
export class BoundedOutbox {
  private readonly waiting: { frame: string; type: string }[] = [];
  private draining = false;
  private overflowed = false;

  constructor(
    private readonly sink: FrameSink,
    private readonly capacity: number,
    private readonly metrics: GatewayMetrics,
  ) {
    if (!Number.isInteger(capacity) || capacity < 1) {
      throw new RangeError('outbox capacity must be a positive integer');
    }
  }

  /** `type` is the frame type, counted in ws_messages_sent_total once the frame has been handed to the network. */
  enqueue(frame: string, type: string): void {
    if (this.overflowed) {
      return;
    }
    if (this.waiting.length >= this.capacity) {
      this.overflowed = true;
      this.waiting.length = 0;
      this.metrics.bufferOverflowed();
      this.sink.close(CLOSE_TRY_AGAIN_LATER, 'outgoing buffer overflow');
      return;
    }
    this.waiting.push({ frame, type });
    if (!this.draining) {
      this.draining = true;
      void this.drain();
    }
  }

  private async drain(): Promise<void> {
    for (let next = this.waiting.shift(); next !== undefined; next = this.waiting.shift()) {
      try {
        await this.sink.send(next.frame);
        this.metrics.frameSent(next.type);
      } catch {
        // The socket is gone; the close handler of the connection releases everything else.
        this.waiting.length = 0;
      }
    }
    this.draining = false;
  }
}
