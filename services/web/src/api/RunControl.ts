import { RunState } from '../domain/RunState';
import { ApiProblemError, UnauthorizedError } from './errors';
import { RunsClient } from './RunsClient';

const CODE_CONFLICT = 'CONFLICT';

/** What run control needs from the page: the state and the way back to the login screen. */
export interface RunSink {
  applyRun(run: RunState): void;
  reloadLatestRun(): void;
  endSession(): void;
}

/** The Start and Stop buttons of the run panel. */
export class RunControl {
  constructor(
    private readonly runs: RunsClient,
    private readonly sink: RunSink,
    private readonly instrument: string,
  ) {}

  /** Returns null on success, otherwise the message to show next to the buttons. */
  async start(): Promise<string | null> {
    try {
      this.sink.applyRun(await this.runs.start(this.instrument));
      return null;
    } catch (error) {
      if (error instanceof ApiProblemError && error.hasCode(CODE_CONFLICT)) {
        this.sink.reloadLatestRun();
        return 'A run is already active.';
      }
      return this.describe(error, 'The run could not be started.');
    }
  }

  async stop(runId: string): Promise<string | null> {
    try {
      this.sink.applyRun(await this.runs.stop(runId));
      return null;
    } catch (error) {
      return this.describe(error, 'The run could not be stopped.');
    }
  }

  private describe(error: unknown, message: string): string {
    if (error instanceof UnauthorizedError) {
      this.sink.endSession();
      return message;
    }
    return error instanceof ApiProblemError && error.retryable
      ? `${message} The service is temporarily unavailable; try again.`
      : message;
  }
}
