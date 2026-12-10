import { Subscription } from './Subscription';

/** In-memory record of which connection listens to which subscription. */
export class SubscriptionRegistry {
  private readonly subscribersByKey = new Map<string, Set<string>>();
  private readonly subscriptionsByKey = new Map<string, Subscription>();

  /** Idempotent: subscribing twice keeps one subscription. */
  add(connectionId: string, subscription: Subscription): void {
    const key = subscription.key();
    const subscribers = this.subscribersByKey.get(key) ?? new Set<string>();
    subscribers.add(connectionId);
    this.subscribersByKey.set(key, subscribers);
    this.subscriptionsByKey.set(key, subscription);
  }

  /** Returns false when the connection had no such subscription. */
  remove(connectionId: string, subscription: Subscription): boolean {
    const key = subscription.key();
    const subscribers = this.subscribersByKey.get(key);
    if (subscribers?.delete(connectionId) !== true) {
      return false;
    }
    if (subscribers.size === 0) {
      this.forget(key);
    }
    return true;
  }

  removeConnection(connectionId: string): void {
    for (const key of [...this.subscribersByKey.keys()]) {
      const subscribers = this.subscribersByKey.get(key);
      subscribers?.delete(connectionId);
      if (subscribers?.size === 0) {
        this.forget(key);
      }
    }
  }

  /** Connections whose subscription receives what is published to `published` (a connection once). */
  subscribersOf(published: Subscription): readonly string[] {
    const connections = new Set<string>();
    for (const [key, subscription] of this.subscriptionsByKey) {
      if (!subscription.receives(published)) {
        continue;
      }
      this.subscribersByKey.get(key)?.forEach((connectionId) => connections.add(connectionId));
    }
    return [...connections];
  }

  private forget(key: string): void {
    this.subscribersByKey.delete(key);
    this.subscriptionsByKey.delete(key);
  }
}
