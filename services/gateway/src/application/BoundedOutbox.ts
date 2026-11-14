import { FrameSink } from './ports';

export const CLOSE_TRY_AGAIN_LATER = 1013;

/**
 * Outgoing frames of one connection. At most `capacity` frames wait for the network;
 * one more closes the connection with code 1013 instead of growing without bound.
 */
export class BoundedOutbox {
  private readonly waiting: string[] = [];
  private draining = false;
  private overflowed = false;

  constructor(
    private readonly sink: FrameSink,
    private readonly capacity: number,
  ) {
    if (!Number.isInteger(capacity) || capacity < 1) {
      throw new RangeError('outbox capacity must be a positive integer');
    }
  }

  enqueue(frame: string): void {
    if (this.overflowed) {
      return;
    }
    if (this.waiting.length >= this.capacity) {
      this.overflowed = true;
      this.waiting.length = 0;
      this.sink.close(CLOSE_TRY_AGAIN_LATER, 'outgoing buffer overflow');
      return;
    }
    this.waiting.push(frame);
    if (!this.draining) {
      this.draining = true;
      void this.drain();
    }
  }

  private async drain(): Promise<void> {
    for (let frame = this.waiting.shift(); frame !== undefined; frame = this.waiting.shift()) {
      try {
        await this.sink.send(frame);
      } catch {
        // The socket is gone; the close handler of the connection releases everything else.
        this.waiting.length = 0;
      }
    }
    this.draining = false;
  }
}
