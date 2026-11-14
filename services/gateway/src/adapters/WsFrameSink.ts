import type { WebSocket } from 'ws';
import { FrameSink } from '../application/ports';

/** FrameSink over a ws socket. */
export class WsFrameSink implements FrameSink {
  constructor(private readonly socket: WebSocket) {}

  send(frame: string): Promise<void> {
    return new Promise<void>((resolve, reject) => {
      this.socket.send(frame, (error) => {
        // ws reports success with undefined or null depending on the path; only an Error is a failure.
        if (error instanceof Error) {
          reject(error);
          return;
        }
        resolve();
      });
    });
  }

  close(code: number, reason: string): void {
    this.socket.close(code, reason);
  }
}
