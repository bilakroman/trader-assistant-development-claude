import { createHash } from 'node:crypto';
import { Redis } from 'ioredis';
import { Logger, SessionStore } from '../application/ports';
import { RedisSettings } from './Configuration';

const KEY_PREFIX = 'session:';
const COMMAND_TIMEOUT_MS = 2000;

/** Sessions in Redis under `session:<sha256 of the session id>`, value = user name, TTL = idle timeout. */
export class RedisSessionStore implements SessionStore {
  private readonly client: Redis;

  constructor(settings: RedisSettings, logger: Logger) {
    this.client = new Redis({
      host: settings.host,
      port: settings.port,
      username: settings.username,
      password: settings.password,
      // The ACL user may not run INFO, which the ready check would send.
      enableReadyCheck: false,
      // A request fails at once while Redis is away instead of waiting for it.
      enableOfflineQueue: false,
      maxRetriesPerRequest: 1,
      commandTimeout: COMMAND_TIMEOUT_MS,
    });
    this.client.on('error', (error: Error) => {
      logger.warn('redis error', { reason: error.message });
    });
  }

  async create(sessionId: string, username: string, ttlSeconds: number): Promise<void> {
    await this.client.set(this.keyOf(sessionId), username, 'EX', ttlSeconds);
  }

  async refresh(sessionId: string, ttlSeconds: number): Promise<string | undefined> {
    return (await this.client.getex(this.keyOf(sessionId), 'EX', ttlSeconds)) ?? undefined;
  }

  async find(sessionId: string): Promise<string | undefined> {
    return (await this.client.get(this.keyOf(sessionId))) ?? undefined;
  }

  async delete(sessionId: string): Promise<boolean> {
    return (await this.client.del(this.keyOf(sessionId))) > 0;
  }

  async isReachable(): Promise<boolean> {
    try {
      await this.client.ping();
      return true;
    } catch {
      return false;
    }
  }

  close(): void {
    this.client.disconnect();
  }

  private keyOf(sessionId: string): string {
    return `${KEY_PREFIX}${createHash('sha256').update(sessionId).digest('hex')}`;
  }
}
