import { LogFields, Logger } from '../application/ports';
import { LogLevel } from './Configuration';

const SERVICE_NAME = 'gateway';
const SEVERITY: Record<LogLevel, number> = { debug: 10, info: 20, warn: 30, error: 40 };

/** Writes one JSON object per line to the given writer (stdout in production). */
export class JsonLineLogger implements Logger {
  constructor(
    private readonly threshold: LogLevel,
    private readonly write: (line: string) => void,
    private readonly now: () => Date,
  ) {}

  debug(message: string, fields?: LogFields): void {
    this.log('debug', message, fields);
  }

  info(message: string, fields?: LogFields): void {
    this.log('info', message, fields);
  }

  warn(message: string, fields?: LogFields): void {
    this.log('warn', message, fields);
  }

  error(message: string, fields?: LogFields): void {
    this.log('error', message, fields);
  }

  private log(level: LogLevel, message: string, fields: LogFields = {}): void {
    if (SEVERITY[level] < SEVERITY[this.threshold]) {
      return;
    }
    this.write(
      `${JSON.stringify({
        timestamp: this.now().toISOString(),
        level,
        service: SERVICE_NAME,
        message,
        ...fields,
      })}\n`,
    );
  }
}
