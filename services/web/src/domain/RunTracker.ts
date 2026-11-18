import { RunState } from './RunState';

/** Holds the latest run (decision D-044): the active run if there is one, otherwise the last one. */
export class RunTracker {
  private latest: RunState | null = null;

  /**
   * Applies one representation of a run; returns true when the latest run changed. A run other than
   * the latest one takes its place only when it was created later; older runs are ignored.
   */
  apply(run: RunState): boolean {
    if (this.latest === null || run.isNewerRunThan(this.latest) || run.supersedes(this.latest)) {
      this.latest = run;
      return true;
    }
    return false;
  }

  reset(): void {
    this.latest = null;
  }

  current(): RunState | null {
    return this.latest;
  }
}
