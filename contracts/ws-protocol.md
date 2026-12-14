# WebSocket protocol, iteration 2

Endpoint: `GET /ws` on `gateway`, reached by the browser through the `web`
container. Text frames; each frame is one JSON object defined in
`schemas/ws-message.schema.json`. Everything iteration 1 defined still holds;
this document replaces the iteration 1 version and marks what changed.

## Session (new)

- The handshake requires a valid session cookie. Without one the gateway
  answers the HTTP upgrade request with `401` and a problem body with code
  `UNAUTHORIZED`; a session the access policy refuses is answered `403`
  `FORBIDDEN`. No WebSocket is opened in either case.
- An open connection belongs to its session. When the session ends (logout or
  idle timeout), the gateway closes the connection with code `4401`. The
  gateway checks open connections at least every 60 s.
- While a session has at least one open WebSocket connection, it does not
  expire: the gateway refreshes its idle timeout at every periodic check
  (owner decision D-043 of the documentation repository). The idle timeout
  starts counting when the last connection of the session closes. REST
  requests refresh it as well.

## Subscription

The client sends:

```json
{"action": "subscribe", "subscription": {"channel": "candles", "instrument": "EURUSD", "timeframe": "M5"}}
{"action": "subscribe", "subscription": {"channel": "strategy_events", "instrument": "EURUSD", "timeframe": "M5"}}
{"action": "subscribe", "subscription": {"channel": "runs"}}
```

The server answers `{"type": "subscribed", "subscription": {...}}` and then
pushes matching messages:

| Channel | Server message | Payload |
| --- | --- | --- |
| `candles` | `{"type": "candle", "payload": Candle}` | Every candle version from `market.candles.v1` for the instrument and timeframe |
| `strategy_events` | `{"type": "strategy_event", "payload": StrategyEvent}` | Every event from `strategy.events.v1` whose `details.instrument` matches, **whatever its `details.timeframe`** (from contract set 1.4.0; the `timeframe` of the subscription is still sent and is not used for matching) |
| `runs` (new) | `{"type": "run", "payload": Run}` | Every state change from `strategy.runs.v1` |

`unsubscribe` stops the flow and is answered with `unsubscribed`.

The page holds two independent streams (decision D-047 of the documentation
repository): candles of the chart's timeframe, and events. Every strategy of
iterations 2 and 3 runs on M5 as its main timeframe (extra timeframes such as
H1 are read by the run, not by the page), so the client subscribes to `strategy_events` of
its instrument on the strategy timeframe `M5`, whatever the chart's timeframe
is; it is the `timeframe` of the latest run, and the client resubscribes only
if a new run has another one. From contract set 1.4.0 the subscription
receives every event of the instrument, of every timeframe to which an event
relates (`streams.md`, `strategy.events.v1` rule 5): the page gets all events
of the run and shows them all, each with its `details.timeframe`. Changing the chart timeframe touches only the
candle stream: `unsubscribe` of the old `candles` subscription and
`subscribe` of the new one. The `strategy_events` and `runs` subscriptions
stay. An invalid frame is answered
with `{"type": "error", ...}`; the connection stays open.

The server sends only messages produced after the subscription and never
replays earlier ones. Earlier data comes from REST.

## Page loading order

The client must avoid gaps and duplicates between REST and the live flow.

Full load, on first load and after every reconnection:

1. Open the WebSocket (if not open) and subscribe to `candles` for the
   chart's instrument and timeframe, to `strategy_events` for the instrument
   (with the timeframe of the latest run, which the server does not use for
   matching, see the table above), and to `runs`.
2. Buffer incoming messages; do not draw them yet.
3. After all `subscribed` answers arrive, request in parallel
   `GET /api/v1/candles` and `GET /api/v1/runs/latest`.
4. If the latest run exists and its instrument equals the chart's, request
   its stored events with `GET /api/v1/runs/{run_id}/events`, following
   `next_after_sequence` until it is `null`.
5. Replace the chart state with the REST results, then apply the buffered
   messages, then apply live messages as they arrive.

Timeframe change, the same rule applied to the candle stream only:

1. `unsubscribe` the old `candles` subscription, `subscribe` the new one.
2. Buffer its candle messages until `subscribed` arrives, then request
   `GET /api/v1/candles` for the new timeframe.
3. Replace the candles with the REST result, apply the buffered candle
   messages, then live ones.
4. Markers are not requested again: the events already held are placed anew
   on the new timeframe's candles (see below). Marker messages that arrive
   meanwhile are applied as usual.

## Which markers are drawn (new)

Decision D-044 of the documentation repository: the markers of the latest
run, which is the active run if there is one, otherwise the last stored run.

- The latest run is the one returned by `GET /api/v1/runs/latest`, updated by
  `run` messages: a `run` message with a different `run_id` and state
  `starting` makes that run the latest one.
- A marker is drawn for every `MARKER` event of the latest run whose
  `details.instrument` equals the chart's and whose timeframe the chart
  timeframe allows: an event of `H1` on every chart timeframe, of `M5` only on
  `M5`, of `M3` only on `M3`, an event with no or an unknown
  `details.timeframe` on every chart timeframe. The rule changes neither the
  subscription nor the list of events: the page receives and keeps all of them;
  changing the chart timeframe places the markers again, and a reload gives the
  same picture. Events that carry a `marker_action` follow "Marker actions"
  below.
- Events of other runs are ignored.

Placement (decision D-046), one rule for every timeframe: the marker is drawn
on the chart candle whose interval `[open_time, open_time + timeframe)`
contains the event's `event_time`. For the strategy of iteration 2
`event_time` is the `open_time` of the run's candle that produced it, so:

| Run timeframe -> chart timeframe | Candle that carries the marker |
| --- | --- |
| same | the run's candle itself |
| coarser (M5 -> M15, M1 -> M5) | the candle that contains the run's candle |
| finer (M5 -> M1) | the candle that starts at `event_time` |
| not nested (M5 -> M3, from contract set 1.3.0) | the candle whose interval contains `event_time`, e.g. an event at 10:05 is drawn on the M3 candle of 10:03 |

Several markers on one candle are expected on any timeframe. Each is drawn as
a separate marker, stacked so that none hides another, except the markers of
one group ("Marker presentation"); none is dropped. If a
marker's candle is not in the loaded range, the marker is kept and appears
when the candle is loaded. Rules specific to showing markers across
timeframes come after the MVP.
- When the latest run becomes `stopped` or `failed`, its markers stay.
  When a new run becomes the latest, the previous run's markers are removed.
- When no run exists yet, no markers are drawn.

## Merge rules

- Candle identity is `(instrument, timeframe, open_time)`. For one identity the
  version with the highest `sequence` wins; a version with a lower or equal
  `sequence` is ignored.
- Strategy events are deduplicated by `event_id`.
- A run is identified by `run_id`; the representation with the highest
  `state_version` wins (new).
- A marker is drawn at the candle whose `open_time` equals the event's
  `event_time`.

## Reconnection (new)

- When the connection closes for any reason other than code `4401`, the client
  shows `reconnecting` and reconnects with exponential backoff: 1 s, 2 s, 4 s,
  capped at 15 s, with up to 20 % random jitter, without limit on attempts.
  After 3 failed attempts it shows `disconnected` and keeps trying.
- After reconnecting it repeats the page loading order. The result must equal
  a fresh page load: no duplicate candles or markers, no missing candles.
- Code `4401` means the session ended: the client shows the login screen and
  does not reconnect.
- A REST answer `401` anywhere has the same meaning as `4401`.

## Data availability (new)

When `GET /api/v1/candles` answers `502` `UPSTREAM_UNAVAILABLE`, the client
shows the "data unavailable" state and retries with the same backoff as
reconnection. The state clears when a request succeeds.

## Backpressure

The gateway keeps a bounded outgoing buffer per connection (default 1000
messages). When it overflows, the gateway closes the connection with code 1013
and logs it. The client reconnects as above; the loading order repairs the gap.

## Close codes

| Code | Meaning | Client action |
| --- | --- | --- |
| 1000, 1001 | Normal close, server going away | Reconnect |
| 1013 | Outgoing buffer overflow | Reconnect |
| 4401 | Session ended | Show login, do not reconnect |

## Marker actions (contract set 1.4.0)

A `MARKER` event with `details.marker_action` acts on the marker named by
`details.marker_id` within its run (`strategy.events.v1` rule 6). The page
applies the events of a run in the order of `sequence`, both for the events
loaded by REST and for the live ones, so that the same events give the same
picture after a reload:

| Action | Effect on the chart |
| --- | --- |
| `create` | A new marker, placed by the placement rule above with the `event_time` of this event |
| `update` | The marker keeps its place (the candle of its `create`); its label and tooltip become those of this event. The `event_time` of the update does not move the marker |
| `hide` | The marker is removed from the chart |

- A marker that has to move to another candle is hidden and created again
  under a new `marker_id`; there is no move action.
- An `update` or a `hide` whose `marker_id` has no earlier `create` in the run,
  or comes after a `hide`, changes nothing on the chart; the event is kept like
  any other event (rule 5 of `README.md`). A second `create` of a visible
  `marker_id` replaces the marker.
- A `MARKER` event without `marker_action` is drawn as a separate marker, as
  before 1.4.0.
- The tooltip of an event names the timeframe to which it relates
  (`details.timeframe`); from 1.5.0 the label of a `MARKER` follows "Marker
  presentation".
- Rules that show markers as lines, and an event structure beyond these two
  fields of `details`, come later.

## Marker presentation (contract set 1.5.0)

For `MARKER` events, with or without `marker_action`. The other types are drawn
as before and ignore these fields.

| What | Rule |
| --- | --- |
| Position | `marker_position`: `above` the high, `below` the low, `center` of the candle body. Absent: `above` |
| Label | The first non-empty of `marker_symbol` and `marker_text`; when both are absent, `●`. The label is the drawn marker itself: no other shape is drawn under it. `content.text` is not a label |
| Colour | `marker_color`; absent: the neutral colour of markers before 1.5.0 |
| Empty value | An empty string is a value of the field. A marker is drawn by the state it has after the `update`: an empty position, symbol, short name, colour or group is shown as an absent one |
| Tooltip | `content.text` of the event (with its timeframe, as before); it is always shown there |
| Group | Markers with the same chart candle, position and `marker_group` (exact code; a parent code does not include a child) are shown as one marker. A marker without `marker_group` is never grouped |
| Order in a group | By the `event_time` of the event that created the marker, then by its `sequence`. The label and colour of the group are those of the first; the tooltip holds the texts of all, each on its own line, in this order |
| Changes | `update` replaces `content.text` and the fields it carries, keeps the others (`streams.md` rule 7) and never moves the marker to another candle. A marker whose position or group changed leaves its group and joins the other; both are drawn again from their new members |

## Event types and market source state (contract set 1.2.0)

Events of all four types arrive on the one `strategy_events` subscription and
follow the placement rule above (decision D-046): an event is drawn on the
chart candle whose interval contains its `event_time`, whatever its type.
Drawing, one rule for every timeframe:

| Type | Drawn as | Label |
| --- | --- | --- |
| `BUY` | green arrow pointing up, below the candle | `content.text`; `details.price` in the tooltip with `stop_loss` and `take_profit` when present |
| `SELL` | red arrow pointing down, above the candle | as `BUY` |
| `MARKER` | from 1.5.0 "Marker presentation" | from 1.5.0 "Marker presentation" |
| `MESSAGE` | neutral speech-bubble mark above the candle | `content.text`, full text in the tooltip |
| unknown type | neutral circle, never dropped (rule 5 of `README.md`) | `content.text` |

Several events on one candle stay separate and visible, as for markers.
`marker-times` in the acceptance selectors lists every drawn event of any type.

`GET /api/v1/source` (`market-source.schema.json`) is read with the full load
(step 3 of the loading order) and then every 10 s while the page is open.
It gives the page the source label (`synthetic` or `histdata`), the instrument,
and whether a replay is `paused` or has `finished` (see "Replay pause"). After `finished` the page shows "replay
finished" next to the chart and the freshness indicator does not report
`delayed` (nothing more will come); the page keeps working on the data it has.

## Replay pause (contract set 1.6.0)

- In `replay` mode the page has one control that pauses the replay
  (`POST /api/v1/source/pause`) or resumes it (`POST /api/v1/source/resume`),
  by the `state` of the source. It does not depend on a run: it is there with no
  run, with an active one and with a stopped one. In `generator` mode there is
  no control; after `finished` it cannot be used.
- While `paused` the page says that the replay is paused, and the freshness
  indicator does not report `delayed`.
- The page takes the state from the answer of its own request; a change made
  elsewhere (another tab, another browser) is picked up by the periodic read of
  `GET /api/v1/source`. After a reload the state is the same.
- Stopping or starting a run does not change the pause. A new run started while
  the replay is paused waits for candles; it is not shown as failed.
- A 409 or a failed request leaves the page as it is and shows the error; the
  next read of the source corrects the control.

Rewind (decision D-059, rule 9 of `market.candles.v1`): a candle message whose
`open_time` is earlier than the latest candle already drawn for the chart's
stream means the replay started again. The page discards its candles, events
and run view and performs the full load again. This is the only case in which
the page may see an `open_time` go back.

