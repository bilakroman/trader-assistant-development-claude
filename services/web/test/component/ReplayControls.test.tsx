// @vitest-environment jsdom
import { cleanup, screen as page } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { ScreenFixture } from '../support/ScreenFixture';

const REPLAY = {
  mode: 'replay',
  source: 'histdata',
  instrument: 'EURUSD',
  state: 'running',
  cursor_time: '2025-01-02T08:01:00Z',
};
const LONG_PAUSE_MS = 600_000;

afterEach(cleanup);

const openReplay = async (state = 'running'): Promise<ScreenFixture> => {
  const screen = new ScreenFixture();
  screen.harness.gateway.source = { ...REPLAY, state };
  await screen.open();
  return screen;
};

const click = async (screen: ScreenFixture, testId: string): Promise<void> => {
  await screen.settleAfter(() => {
    page.getByTestId(testId).click();
  });
};

describe('WorkspaceScreen, replay pause', () => {
  it('generator: there is no pause control', async () => {
    const screen = new ScreenFixture();

    await screen.open();

    expect(screen.visible('replay-pause')).toBe(false);
    expect(screen.visible('replay-paused')).toBe(false);
  });

  it('finished replay: there is no pause control', async () => {
    const screen = await openReplay('finished');

    expect(screen.visible('replay-pause')).toBe(false);
  });

  it('pauses with one click, says so and offers Resume', async () => {
    const screen = await openReplay();
    expect(screen.text('replay-pause')).toBe('Pause');

    await click(screen, 'replay-pause');

    expect(screen.harness.gateway.requestsMatching('POST /api/v1/source/pause')).toHaveLength(1);
    expect(screen.text('replay-pause')).toBe('Resume');
    expect(screen.text('replay-paused')).toBe('Replay paused');
  });

  it('is not delayed however long the pause lasts, nor right after the resume', async () => {
    const screen = await openReplay();
    await click(screen, 'replay-pause');

    await screen.elapse(LONG_PAUSE_MS);
    expect(screen.text('data-freshness')).toBe('fresh');
    await click(screen, 'replay-pause');

    expect(screen.text('data-freshness')).toBe('fresh');
    expect(screen.visible('replay-paused')).toBe(false);
    expect(screen.text('replay-pause')).toBe('Pause');
  });

  it('after a reload a paused replay is shown as paused', async () => {
    const screen = await openReplay('paused');

    expect(screen.text('replay-pause')).toBe('Resume');
    expect(screen.visible('replay-paused')).toBe(true);
  });

  it('picks up a resume made elsewhere with the next read of the source', async () => {
    const screen = await openReplay('paused');

    screen.harness.gateway.source = REPLAY;
    await screen.pollSource();

    expect(screen.text('replay-pause')).toBe('Pause');
    expect(screen.visible('replay-paused')).toBe(false);
  });

  it('a refused request leaves the page as it is and shows the error', async () => {
    const screen = await openReplay();
    screen.harness.gateway.failNext('POST /api/v1/source/pause', 409, 'CONFLICT');

    await click(screen, 'replay-pause');

    expect(screen.text('replay-error')).toBe('The replay could not be paused.');
    expect(screen.text('replay-pause')).toBe('Pause');
    expect(screen.visible('replay-paused')).toBe(false);
  });

  it('starting and stopping a run does not touch the pause', async () => {
    const screen = await openReplay('paused');

    await click(screen, 'run-start');
    await click(screen, 'run-stop');

    expect(screen.harness.gateway.requestsMatching('POST /api/v1/source')).toEqual([]);
    expect(screen.visible('replay-paused')).toBe(true);
  });
});
