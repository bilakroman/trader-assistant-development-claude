import { SourceState } from '../domain/SourceState';
import { ApiProblemError, UnauthorizedError } from './errors';
import { SourceClient } from './SourceClient';

/** What the pause control needs from the page: the new state and the way back to the login screen. */
export interface ReplaySink {
  applySource(source: SourceState): void;
  endSession(): void;
}

/**
 * The Pause and Resume button of the replay. The page takes the state from the answer of its own
 * request; after a refused or failed request it stays as it is until the source is read again.
 */
export class ReplayControl {
  constructor(
    private readonly sources: SourceClient,
    private readonly sink: ReplaySink,
  ) {}

  /** Returns null on success, otherwise the message to show next to the button. */
  async pause(): Promise<string | null> {
    return this.send(() => this.sources.pause(), 'The replay could not be paused.');
  }

  /** Returns null on success, otherwise the message to show next to the button. */
  async resume(): Promise<string | null> {
    return this.send(() => this.sources.resume(), 'The replay could not be resumed.');
  }

  private async send(request: () => Promise<SourceState>, failure: string): Promise<string | null> {
    try {
      this.sink.applySource(await request());
      return null;
    } catch (error) {
      if (error instanceof UnauthorizedError) {
        this.sink.endSession();
        return failure;
      }
      return error instanceof ApiProblemError && error.retryable
        ? `${failure} The service is temporarily unavailable; try again.`
        : failure;
    }
  }
}
