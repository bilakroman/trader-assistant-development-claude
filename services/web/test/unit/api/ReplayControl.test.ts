import { describe, expect, it } from 'vitest';
import { GatewayHttp } from '../../../src/api/GatewayHttp';
import { ReplayControl, ReplaySink } from '../../../src/api/ReplayControl';
import { SourceClient } from '../../../src/api/SourceClient';
import { SourceState } from '../../../src/domain/SourceState';
import { MockGateway } from '../../support/MockGateway';

class RecordingSink implements ReplaySink {
  sources: SourceState[] = [];
  sessionEnds = 0;
  applySource(source: SourceState): void {
    this.sources.push(source);
  }
  endSession(): void {
    this.sessionEnds += 1;
  }
}

const setup = () => {
  const gateway = new MockGateway();
  gateway.source = { mode: 'replay', source: 'histdata', instrument: 'EURUSD', state: 'running' };
  const sink = new RecordingSink();
  const control = new ReplayControl(new SourceClient(new GatewayHttp(gateway)), sink);
  return { gateway, sink, control };
};

describe('ReplayControl', () => {
  it('pauses and hands the state of the answer to the page', async () => {
    const { sink, control } = setup();

    const message = await control.pause();

    expect(message).toBeNull();
    expect(sink.sources.map((source) => source.isPaused())).toEqual([true]);
  });

  it('resumes and hands the state of the answer to the page', async () => {
    const { sink, control } = setup();
    await control.pause();

    const message = await control.resume();

    expect(message).toBeNull();
    expect(sink.sources.at(-1)?.isPaused()).toBe(false);
  });

  it('leaves the page as it is and returns the error when the request is refused', async () => {
    const { gateway, sink, control } = setup();
    gateway.failNext('POST /api/v1/source/pause', 409, 'CONFLICT');

    const message = await control.pause();

    expect(message).toBe('The replay could not be paused.');
    expect(sink.sources).toEqual([]);
  });

  it('explains an unavailable service', async () => {
    const { gateway, sink, control } = setup();
    gateway.failNext('POST /api/v1/source/resume', 502, 'UPSTREAM_UNAVAILABLE');

    const message = await control.resume();

    expect(message).toContain('temporarily unavailable');
    expect(sink.sources).toEqual([]);
  });

  it('returns to the login screen on 401', async () => {
    const { gateway, sink, control } = setup();
    gateway.validSession = false;

    await control.pause();

    expect(sink.sessionEnds).toBe(1);
  });
});
