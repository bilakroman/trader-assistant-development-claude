/** Handle of a scheduled call. */
export interface ScheduledCall {
  cancel(): void;
}

/** Port for delayed calls; tests run them by hand. */
export interface Scheduler {
  schedule(action: () => void, delayMs: number): ScheduledCall;
}

/** Scheduler backed by the browser timers. */
export class BrowserScheduler implements Scheduler {
  schedule(action: () => void, delayMs: number): ScheduledCall {
    const timer = setTimeout(action, delayMs);
    return {
      cancel: (): void => {
        clearTimeout(timer);
      },
    };
  }
}
