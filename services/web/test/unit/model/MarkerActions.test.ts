import { describe, expect, it } from 'vitest';
import { MarkerActions } from '../../../src/domain/MarkerActions';
import { StrategyEvent } from '../../../src/domain/StrategyEvent';
import { Fixtures } from '../../support/fixtures';

const actions = new MarkerActions();

let nextSequence = 0;

const act = (
  action: string | undefined,
  markerId: string | undefined,
  text: string,
  eventTime: string,
  details: Record<string, unknown> = {},
): StrategyEvent => {
  nextSequence += 1;
  return new StrategyEvent(
    Fixtures.event({
      event_id: `e${String(nextSequence)}`,
      sequence: nextSequence,
      event_time: eventTime,
      content: { text },
      details: {
        instrument: 'EURUSD',
        timeframe: 'M5',
        ...(action === undefined ? {} : { marker_action: action }),
        ...(markerId === undefined ? {} : { marker_id: markerId }),
        ...details,
      },
    }),
  );
};

const texts = (events: readonly StrategyEvent[]): readonly string[] =>
  actions.visible(events).map((event) => event.text);

describe('MarkerActions', () => {
  it('create draws a marker with the event_time of the create', () => {
    const create = act('create', 'a', 'level', '2026-01-05T00:10:00Z');

    const [drawn] = actions.visible([create]);

    expect(drawn?.eventTime).toBe('2026-01-05T00:10:00Z');
  });

  it('update keeps the place of the create and takes the text of the update', () => {
    const create = act('create', 'a', 'level', '2026-01-05T00:10:00Z');
    const update = act('update', 'a', 'level touched', '2026-01-05T00:50:00Z');

    const drawn = actions.visible([create, update]);

    expect(drawn.map((event) => [event.text, event.eventTime])).toEqual([
      ['level touched', '2026-01-05T00:10:00Z'],
    ]);
  });

  it('the tooltip details of the last update are the ones kept', () => {
    const create = act('create', 'a', 'level', '2026-01-05T00:10:00Z');
    const update = act('update', 'a', 'level', '2026-01-05T00:50:00Z', { timeframe: 'H1' });

    expect(actions.visible([create, update])[0]?.timeframe).toBe('H1');
  });

  it('hide removes the marker', () => {
    const create = act('create', 'a', 'level', '2026-01-05T00:10:00Z');
    const hide = act('hide', 'a', 'level', '2026-01-05T00:20:00Z');

    expect(texts([create, hide])).toEqual([]);
  });

  it('create, create, update, hide and an event without action give the expected picture (AC-I7-13)', () => {
    const events = [
      act('create', 'a', 'A', '2026-01-05T00:10:00Z'),
      act('create', 'b', 'B', '2026-01-05T00:15:00Z'),
      act('update', 'a', 'A updated', '2026-01-05T00:30:00Z'),
      act('hide', 'b', 'B', '2026-01-05T00:35:00Z'),
      act(undefined, undefined, 'plain', '2026-01-05T00:20:00Z'),
    ];

    expect(texts(events)).toEqual(['A updated', 'plain']);
  });

  it('an update of a marker without a create changes nothing and raises no error (NC-I7-01)', () => {
    const update = act('update', 'ghost', 'late', '2026-01-05T00:10:00Z');

    expect(texts([update])).toEqual([]);
  });

  it('a hide of a marker without a create changes nothing and raises no error (NC-I7-01)', () => {
    const create = act('create', 'a', 'A', '2026-01-05T00:10:00Z');
    const hide = act('hide', 'ghost', 'x', '2026-01-05T00:20:00Z');

    expect(texts([create, hide])).toEqual(['A']);
  });

  it('an update after a hide changes nothing (NC-I7-01)', () => {
    const events = [
      act('create', 'a', 'A', '2026-01-05T00:10:00Z'),
      act('hide', 'a', 'A', '2026-01-05T00:20:00Z'),
      act('update', 'a', 'A again', '2026-01-05T00:30:00Z'),
    ];

    expect(texts(events)).toEqual([]);
  });

  it('a hide after a hide changes nothing', () => {
    const events = [
      act('create', 'a', 'A', '2026-01-05T00:10:00Z'),
      act('hide', 'a', 'A', '2026-01-05T00:20:00Z'),
      act('hide', 'a', 'A', '2026-01-05T00:30:00Z'),
    ];

    expect(texts(events)).toEqual([]);
  });

  it('a second create of a visible id replaces the marker', () => {
    const events = [
      act('create', 'a', 'first', '2026-01-05T00:10:00Z'),
      act('create', 'a', 'second', '2026-01-05T00:40:00Z'),
    ];

    expect(actions.visible(events).map((event) => [event.text, event.eventTime])).toEqual([
      ['second', '2026-01-05T00:40:00Z'],
    ]);
  });

  it('a create after a hide draws the marker again', () => {
    const events = [
      act('create', 'a', 'first', '2026-01-05T00:10:00Z'),
      act('hide', 'a', 'first', '2026-01-05T00:20:00Z'),
      act('create', 'a', 'again', '2026-01-05T00:30:00Z'),
    ];

    expect(texts(events)).toEqual(['again']);
  });

  it('a MARKER without an action is a separate marker, also with a marker_id', () => {
    const events = [
      act(undefined, 'a', 'one', '2026-01-05T00:10:00Z'),
      act(undefined, 'a', 'two', '2026-01-05T00:10:00Z'),
    ];

    expect(texts(events)).toEqual(['one', 'two']);
  });

  it('an unknown action is drawn as a separate marker', () => {
    expect(texts([act('move', 'a', 'odd', '2026-01-05T00:10:00Z')])).toEqual(['odd']);
  });

  it('BUY, SELL and MESSAGE are drawn as before, whatever their details', () => {
    const buy = new StrategyEvent(
      Fixtures.event({
        event_id: 'buy',
        sequence: 1,
        type: 'BUY',
        content: { text: 'buy' },
        details: { instrument: 'EURUSD', marker_action: 'hide', marker_id: 'a' },
      }),
    );

    expect(texts([buy])).toEqual(['buy']);
  });

  it('orders the drawn events by the event_time of their place', () => {
    const events = [
      act('create', 'a', 'late', '2026-01-05T00:40:00Z'),
      act('create', 'b', 'early', '2026-01-05T00:10:00Z'),
      act('update', 'a', 'late updated', '2026-01-05T00:50:00Z'),
    ];

    expect(texts(events)).toEqual(['early', 'late updated']);
  });

  it('gives the same picture whether the events come in one batch or one by one', () => {
    const events = [
      act('create', 'a', 'A', '2026-01-05T00:10:00Z'),
      act('update', 'a', 'A2', '2026-01-05T00:20:00Z'),
      act('create', 'b', 'B', '2026-01-05T00:15:00Z'),
      act('hide', 'b', 'B', '2026-01-05T00:25:00Z'),
    ];

    const live = events.reduce<StrategyEvent[]>((seen, event) => [...seen, event], []);

    expect(texts(live)).toEqual(texts(events));
  });

  it('an update keeps the presentation fields it does not carry', () => {
    const create = act('create', 'a', 'level', '2026-01-05T00:10:00Z', {
      marker_position: 'below',
      marker_group: 'g',
      marker_symbol: 'S',
      marker_text: 'short',
      marker_color: '#111111',
    });
    const first = act('update', 'a', 'once', '2026-01-05T00:20:00Z', { marker_color: '#222222' });
    const second = act('update', 'a', 'twice', '2026-01-05T00:30:00Z', {
      marker_position: 'center',
    });

    expect(actions.visible([create, first, second])[0]?.details).toMatchObject({
      marker_position: 'center',
      marker_group: 'g',
      marker_symbol: 'S',
      marker_text: 'short',
      marker_color: '#222222',
    });
  });

  it('an empty string in an update replaces the value', () => {
    const create = act('create', 'a', 'level', '2026-01-05T00:10:00Z', {
      marker_group: 'g',
      marker_symbol: 'S',
    });
    const update = act('update', 'a', 'level', '2026-01-05T00:20:00Z', {
      marker_group: '',
      marker_symbol: '',
    });

    const presentation = actions.visible([create, update])[0]?.presentation;

    expect([presentation?.group, presentation?.label]).toEqual([null, '●']);
  });

  it('a create does not inherit the fields of the marker it replaces', () => {
    const events = [
      act('create', 'a', 'first', '2026-01-05T00:10:00Z', { marker_symbol: 'S' }),
      act('create', 'a', 'second', '2026-01-05T00:10:00Z'),
    ];

    expect(actions.visible(events)[0]?.presentation.label).toBe('●');
  });

  it('orders markers of one time by the sequence of their create, not of their update', () => {
    const events = [
      act('create', 'a', 'first', '2026-01-05T00:10:00Z'),
      act('create', 'b', 'second', '2026-01-05T00:10:00Z'),
      act('update', 'a', 'first updated', '2026-01-05T00:30:00Z'),
    ];

    expect(texts(events)).toEqual(['first updated', 'second']);
  });
});
