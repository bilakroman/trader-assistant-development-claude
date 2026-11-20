const DEFAULT_CAPACITY = 1000;

/**
 * The highest state_version seen per run. A consumer of strategy.runs.v1 drops a message whose version
 * is not higher than the one it already forwarded (contracts/streams.md). Bounded: the oldest run is forgotten first.
 */
export class RunVersions {
  private readonly highest = new Map<string, number>();

  constructor(private readonly capacity: number = DEFAULT_CAPACITY) {
    if (!Number.isInteger(capacity) || capacity < 1) {
      throw new RangeError('capacity must be a positive integer');
    }
  }

  /** True, and remembers the version, when it is higher than every version seen for the run. */
  accept(runId: string, version: number): boolean {
    const known = this.highest.get(runId);
    if (known !== undefined && known >= version) {
      return false;
    }
    this.highest.delete(runId);
    this.highest.set(runId, version);
    if (this.highest.size > this.capacity) {
      const oldest = this.highest.keys().next().value;
      if (oldest !== undefined) {
        this.highest.delete(oldest);
      }
    }
    return true;
  }
}
