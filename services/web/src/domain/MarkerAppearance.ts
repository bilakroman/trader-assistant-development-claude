export type MarkerSide = 'above' | 'below' | 'center';
/** `label` draws nothing but the label: the label itself is the marker. */
export type MarkerShape = 'arrowUp' | 'arrowDown' | 'circle' | 'bubble' | 'label';

const GREEN = '#22c55e';
const RED = '#ef4444';
const NEUTRAL = '#94a3b8';

/** How one event is drawn on its candle (ws-protocol.md, "Event types"). Immutable. */
export class MarkerAppearance {
  static readonly BUY = new MarkerAppearance('below', 'arrowUp', GREEN);
  static readonly SELL = new MarkerAppearance('above', 'arrowDown', RED);
  static readonly MESSAGE = new MarkerAppearance('above', 'bubble', NEUTRAL);
  /** An unknown type is never dropped: it is a neutral circle. */
  static readonly UNKNOWN = new MarkerAppearance('above', 'circle', NEUTRAL);

  private constructor(
    readonly side: MarkerSide,
    readonly shape: MarkerShape,
    /** The drawn colour, `#rrggbb`. */
    readonly colour: string,
  ) {}

  /** A MARKER ("Marker presentation"); without a colour it is drawn neutral. */
  static marker(side: MarkerSide, colour: string | null): MarkerAppearance {
    return new MarkerAppearance(side, 'label', colour ?? NEUTRAL);
  }
}
