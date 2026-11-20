import { Inject, Injectable, OnApplicationBootstrap, OnModuleDestroy } from '@nestjs/common';
import { Configuration } from '../adapters/Configuration';
import { RedisSessionStore } from '../adapters/RedisSessionStore';
import { SessionMonitor } from '../application/SessionMonitor';
import { CONFIGURATION, SESSION_MONITOR, SESSION_STORE } from './tokens';

const MILLISECONDS = 1000;

/** Runs the periodic session check (at least every 60 s) and releases the Redis connection at shutdown. */
@Injectable()
export class SessionLifecycle implements OnApplicationBootstrap, OnModuleDestroy {
  private timer: NodeJS.Timeout | undefined;

  constructor(
    @Inject(SESSION_MONITOR) private readonly monitor: SessionMonitor,
    @Inject(SESSION_STORE) private readonly store: RedisSessionStore,
    @Inject(CONFIGURATION) private readonly configuration: Configuration,
  ) {}

  onApplicationBootstrap(): void {
    this.timer = setInterval(() => {
      void this.monitor.checkAll();
    }, this.configuration.sessionCheckIntervalSeconds() * MILLISECONDS);
    this.timer.unref();
  }

  onModuleDestroy(): void {
    clearInterval(this.timer);
    this.store.close();
  }
}
