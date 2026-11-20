import { GatewayMetrics } from '../../../src/application/ports';

/** Test double of the GatewayMetrics port that keeps what was counted. */
export class RecordingMetrics implements GatewayMetrics {
  readonly logins: string[] = [];
  readonly framesSent: string[] = [];
  opened = 0;
  closed = 0;
  overflows = 0;

  loginAttempt(result: 'success' | 'failure'): void {
    this.logins.push(result);
  }

  connectionOpened(): void {
    this.opened += 1;
  }

  connectionClosed(): void {
    this.closed += 1;
  }

  frameSent(type: string): void {
    this.framesSent.push(type);
  }

  bufferOverflowed(): void {
    this.overflows += 1;
  }
}
