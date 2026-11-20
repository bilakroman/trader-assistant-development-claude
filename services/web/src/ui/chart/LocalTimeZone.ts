import { TickMarkType } from 'lightweight-charts';

const LOCALE = 'en-GB';

/** The browser's local time zone: its name and the chart's time labels in it (D-048). */
export class LocalTimeZone {
  private readonly clock: Intl.DateTimeFormat;
  private readonly clockWithSeconds: Intl.DateTimeFormat;
  private readonly day: Intl.DateTimeFormat;
  private readonly month: Intl.DateTimeFormat;
  private readonly year: Intl.DateTimeFormat;
  private readonly full: Intl.DateTimeFormat;

  constructor(readonly name: string = new Intl.DateTimeFormat().resolvedOptions().timeZone) {
    const zone = { timeZone: name };
    const hours = { ...zone, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' } as const;
    this.clock = new Intl.DateTimeFormat(LOCALE, hours);
    this.clockWithSeconds = new Intl.DateTimeFormat(LOCALE, { ...hours, second: '2-digit' });
    this.day = new Intl.DateTimeFormat(LOCALE, { ...zone, day: 'numeric', month: 'short' });
    this.month = new Intl.DateTimeFormat(LOCALE, { ...zone, month: 'short' });
    this.year = new Intl.DateTimeFormat(LOCALE, { ...zone, year: 'numeric' });
    this.full = new Intl.DateTimeFormat(LOCALE, {
      ...zone,
      day: '2-digit',
      month: 'short',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23',
    });
  }

  /** Label of a time-axis tick; an intraday tick reads as HH:mm of the local zone. */
  formatTick(instantMs: number, type: TickMarkType): string {
    switch (type) {
      case TickMarkType.Year:
        return this.year.format(instantMs);
      case TickMarkType.Month:
        return this.month.format(instantMs);
      case TickMarkType.DayOfMonth:
        return this.day.format(instantMs);
      case TickMarkType.TimeWithSeconds:
        return this.clockWithSeconds.format(instantMs);
      default:
        return this.clock.format(instantMs);
    }
  }

  /** Label of the crosshair: date and time of the local zone. */
  formatInstant(instantMs: number): string {
    return this.full.format(instantMs);
  }
}
