import { AuditEntry, AuditLog, Logger } from '../application/ports';

/** Audit lines are info lines of the process logger with `audit: true`, the action and the user name. */
export class LoggerAuditLog implements AuditLog {
  constructor(private readonly logger: Logger) {}

  record(entry: AuditEntry): void {
    this.logger.info(entry.action, {
      audit: true,
      action: entry.action,
      username: entry.username,
      correlation_id: entry.correlationId,
    });
  }
}
