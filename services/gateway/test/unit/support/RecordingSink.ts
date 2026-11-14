import { FrameSink } from '../../../src/application/ports';

/** FrameSink double: records frames; sending completes only when the test releases it. */
export class RecordingSink implements FrameSink {
  readonly frames: string[] = [];
  readonly closes: { code: number; reason: string }[] = [];
  private readonly pending: (() => void)[] = [];

  constructor(private readonly manual = false) {}

  send(frame: string): Promise<void> {
    this.frames.push(frame);
    if (!this.manual) {
      return Promise.resolve();
    }
    return new Promise<void>((resolve) => {
      this.pending.push(resolve);
    });
  }

  close(code: number, reason: string): void {
    this.closes.push({ code, reason });
  }

  releaseOne(): void {
    this.pending.shift()?.();
  }
}
