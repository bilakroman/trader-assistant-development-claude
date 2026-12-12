import { MarkerSide } from './MarkerAppearance';

const DEFAULT_LABEL = '●';
const DEFAULT_SIDE: MarkerSide = 'above';
const SIDES: readonly MarkerSide[] = ['above', 'below', 'center'];
const HEX_COLOUR = /^#[0-9A-Fa-f]{6}$/;
const FIELDS = [
  'marker_position',
  'marker_group',
  'marker_symbol',
  'marker_text',
  'marker_color',
] as const;

type Details = Readonly<Record<string, unknown>>;

/**
 * The five presentation fields of a MARKER event (ws-protocol.md, "Marker presentation"). An empty
 * string is shown as an absent field. Immutable.
 */
export class MarkerPresentation {
  readonly side: MarkerSide;
  /** The group code, or null when the marker is never grouped. */
  readonly group: string | null;
  /** The drawn marker itself. */
  readonly label: string;
  readonly colour: string | null;

  constructor(details: Details) {
    const position = MarkerPresentation.read(details, 'marker_position');
    const colour = MarkerPresentation.read(details, 'marker_color');
    this.side = SIDES.find((side) => side === position) ?? DEFAULT_SIDE;
    this.group = MarkerPresentation.read(details, 'marker_group');
    this.label =
      MarkerPresentation.read(details, 'marker_symbol') ??
      MarkerPresentation.read(details, 'marker_text') ??
      DEFAULT_LABEL;
    this.colour = colour !== null && HEX_COLOUR.test(colour) ? colour : null;
  }

  /**
   * The details of an update applied to a marker: a field the update does not carry keeps the value
   * the marker had; a carried one, an empty string too, replaces it (streams.md rule 7).
   */
  static carried(previous: Details, update: Details): Details {
    const kept = FIELDS.filter((name) => previous[name] !== undefined).map(
      (name) => [name, previous[name]] as const,
    );
    return { ...Object.fromEntries(kept), ...update };
  }

  private static read(details: Details, name: (typeof FIELDS)[number]): string | null {
    const value = details[name];
    return typeof value === 'string' && value !== '' ? value : null;
  }
}
