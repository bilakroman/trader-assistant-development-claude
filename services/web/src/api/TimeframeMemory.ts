import { Timeframe } from '../domain/Timeframe';

const STORAGE_KEY = 'trader-assistant.timeframe';

/** Port to the browser's local storage; any call may fail (blocked, private window, quota). */
export interface KeyValueStore {
  read(key: string): string | null;
  write(key: string, value: string): void;
}

/** Key-value store backed by window.localStorage. */
export class BrowserKeyValueStore implements KeyValueStore {
  read(key: string): string | null {
    return window.localStorage.getItem(key);
  }

  write(key: string, value: string): void {
    window.localStorage.setItem(key, value);
  }
}

/** The selected timeframe, remembered across reloads; an unreadable value means M1 (D-048). */
export class TimeframeMemory {
  constructor(private readonly store: KeyValueStore) {}

  restore(): Timeframe {
    try {
      const stored = this.store.read(STORAGE_KEY);
      return stored === null ? Timeframe.M1 : Timeframe.parse(stored);
    } catch {
      // The store is unreadable or holds a value that is no timeframe: the default is the answer.
      return Timeframe.M1;
    }
  }

  remember(timeframe: Timeframe): void {
    try {
      this.store.write(STORAGE_KEY, timeframe.name);
    } catch {
      // Remembering is a convenience; a blocked store must not break switching.
    }
  }
}
