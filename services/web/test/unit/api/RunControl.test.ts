import { describe, expect, it } from 'vitest';
import { GatewayHttp } from '../../../src/api/GatewayHttp';
import { RunControl, RunSink } from '../../../src/api/RunControl';
import { RunsClient } from '../../../src/api/RunsClient';
import { RunState } from '../../../src/domain/RunState';
import { MockGateway } from '../../support/MockGateway';

class RecordingSink implements RunSink {
  runs: RunState[] = [];
  reloads = 0;
  sessionEnds = 0;
  applyRun(run: RunState): void {
    this.runs.push(run);
  }
  reloadLatestRun(): void {
    this.reloads += 1;
  }
  endSession(): void {
    this.sessionEnds += 1;
  }
}

const setup = () => {
  const gateway = new MockGateway();
  const sink = new RecordingSink();
  const control = new RunControl(new RunsClient(new GatewayHttp(gateway)), sink, 'EURUSD');
  return { gateway, sink, control };
};

describe('RunControl', () => {
  it('starts a run and hands it to the page', async () => {
    const { sink, control } = setup();

    const message = await control.start();

    expect(message).toBeNull();
    expect(sink.runs.map((run) => run.state)).toEqual(['starting']);
  });

  it('reloads the latest run when a start is refused with CONFLICT', async () => {
    const { sink, control } = setup();
    await control.start();

    const message = await control.start();

    expect(message).toBe('A run is already active.');
    expect(sink.reloads).toBe(1);
  });

  it('explains an unavailable service', async () => {
    const { gateway, control } = setup();
    gateway.failNext('POST /api/v1/runs', 502, 'UPSTREAM_UNAVAILABLE');

    expect(await control.start()).toContain('temporarily unavailable');
  });

  it('stops a run and hands the new state to the page', async () => {
    const { sink, control } = setup();
    await control.start();
    const runId = sink.runs[0]?.runId ?? '';

    const message = await control.stop(runId);

    expect(message).toBeNull();
    expect(sink.runs.at(-1)?.state).toBe('stopping');
  });

  it('returns to the login screen on 401', async () => {
    const { gateway, sink, control } = setup();
    gateway.validSession = false;

    await control.start();

    expect(sink.sessionEnds).toBe(1);
  });
});
