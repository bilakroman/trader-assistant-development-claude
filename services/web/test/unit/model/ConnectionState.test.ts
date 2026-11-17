import { describe, expect, it } from 'vitest';
import { ConnectionState } from '../../../src/domain/ConnectionState';

describe('ConnectionState', () => {
  it('is disconnected before any attempt', () => {
    expect(ConnectionState.idle().label).toBe('disconnected');
  });

  it('is connected once the socket is open', () => {
    const state = ConnectionState.connected();

    expect(state.label).toBe('connected');
    expect(state.isConnected()).toBe(true);
  });

  it('is reconnecting while an attempt is pending', () => {
    expect(ConnectionState.connecting().label).toBe('reconnecting');
    expect(ConnectionState.connecting().isConnected()).toBe(false);
  });

  it('stays reconnecting for two failed attempts and is disconnected after the third', () => {
    const labels: string[] = [];
    let state = ConnectionState.connecting();
    for (let attempt = 0; attempt < 5; attempt += 1) {
      state = state.afterFailedAttempt();
      labels.push(state.label);
    }

    expect(labels).toEqual([
      'reconnecting',
      'reconnecting',
      'disconnected',
      'disconnected',
      'disconnected',
    ]);
  });

  it('compares by label and failed attempts', () => {
    expect(ConnectionState.connecting().equals(ConnectionState.connecting())).toBe(true);
    expect(ConnectionState.connecting().equals(ConnectionState.connected())).toBe(false);
  });
});
