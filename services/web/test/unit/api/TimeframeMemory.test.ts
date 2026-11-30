import { describe, expect, it } from 'vitest';
import { KeyValueStore, TimeframeMemory } from '../../../src/api/TimeframeMemory';
import { Timeframe } from '../../../src/domain/Timeframe';

class MemoryStore implements KeyValueStore {
  readonly values = new Map<string, string>();
  read(key: string): string | null {
    return this.values.get(key) ?? null;
  }
  write(key: string, value: string): void {
    this.values.set(key, value);
  }
}

class BrokenStore implements KeyValueStore {
  read(): string | null {
    throw new Error('storage is blocked');
  }
  write(): void {
    throw new Error('storage is blocked');
  }
}

describe('TimeframeMemory', () => {
  it('opens on M1 when nothing was remembered', () => {
    expect(new TimeframeMemory(new MemoryStore()).restore()).toBe(Timeframe.M1);
  });

  it('restores the remembered timeframe', () => {
    const memory = new TimeframeMemory(new MemoryStore());

    memory.remember(Timeframe.M15);

    expect(memory.restore()).toBe(Timeframe.M15);
  });

  it('restores M3 when it was remembered', () => {
    const memory = new TimeframeMemory(new MemoryStore());

    memory.remember(Timeframe.M3);

    expect(memory.restore()).toBe(Timeframe.M3);
  });

  it('falls back to M1 when the stored value is no timeframe', () => {
    const store = new MemoryStore();
    store.write('trader-assistant.timeframe', 'H4');

    expect(new TimeframeMemory(store).restore()).toBe(Timeframe.M1);
  });

  it('falls back to M1 when the store cannot be read', () => {
    expect(new TimeframeMemory(new BrokenStore()).restore()).toBe(Timeframe.M1);
  });

  it('does not fail when the store cannot be written', () => {
    expect(() => {
      new TimeframeMemory(new BrokenStore()).remember(Timeframe.M5);
    }).not.toThrow();
  });
});
