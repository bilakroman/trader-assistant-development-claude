export type MarkerSide = 'above' | 'below';
export type MarkerShape = 'arrowUp' | 'arrowDown' | 'circle' | 'bubble';
export type MarkerColour = 'green' | 'red' | 'neutral';

/** How one event is drawn on its candle (ws-protocol.md, "Event types"). Immutable. */
export class MarkerAppearance {
  static readonly BUY = new MarkerAppearance('below', 'arrowUp', 'green');
  static readonly SELL = new MarkerAppearance('above', 'arrowDown', 'red');
  static readonly MARKER = new MarkerAppearance('above', 'circle', 'neutral');
  static readonly MESSAGE = new MarkerAppearance('above', 'bubble', 'neutral');
  /** An unknown type is never dropped: it is a neutral circle like a marker. */
  static readonly UNKNOWN = MarkerAppearance.MARKER;

  private constructor(
    readonly side: MarkerSide,
    readonly shape: MarkerShape,
    readonly colour: MarkerColour,
  ) {}
}
