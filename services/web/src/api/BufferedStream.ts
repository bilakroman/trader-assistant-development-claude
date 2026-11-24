/**
 * Holds the messages of a live stream while its REST data is being loaded (ws-protocol.md, page
 * loading order) and passes them on, in order, once the data is in place.
 */
export class BufferedStream<T> {
  private buffer: T[] = [];
  private flowing = false;

  constructor(private readonly apply: (message: T) => void) {}

  /** Applies the message at once when the stream flows; buffers it otherwise. */
  receive(message: T): void {
    if (this.flowing) {
      this.apply(message);
      return;
    }
    this.buffer.push(message);
  }

  /** Applies the buffered messages, then every later one as it arrives. */
  release(): void {
    this.flowing = true;
    const held = this.buffer;
    this.buffer = [];
    for (const message of held) {
      // An applied message may start a new load (rewind), which holds the stream again.
      if (!this.isFlowing()) {
        return;
      }
      this.apply(message);
    }
  }

  /** Starts buffering again and forgets what was held. */
  hold(): void {
    this.flowing = false;
    this.buffer = [];
  }

  private isFlowing(): boolean {
    return this.flowing;
  }
}
