import { KnownSessions } from '../../../src/application/KnownSessions';
import { SessionMonitor } from '../../../src/application/SessionMonitor';
import { RecordingLogger } from '../support/fixtures';
import { FakeConnections, InMemorySessionStore, RecordingAudit } from '../support/fakes';

const IDLE_TIMEOUT = 600;

function setup(open: string[]): {
  monitor: SessionMonitor;
  store: InMemorySessionStore;
  connections: FakeConnections;
  audit: RecordingAudit;
  known: KnownSessions;
  logger: RecordingLogger;
} {
  const store = new InMemorySessionStore();
  const connections = new FakeConnections(open);
  const audit = new RecordingAudit();
  const known = new KnownSessions();
  const logger = new RecordingLogger();
  const monitor = new SessionMonitor(store, known, connections, audit, logger, IDLE_TIMEOUT);
  return { monitor, store, connections, audit, known, logger };
}

describe('SessionMonitor', () => {
  it('refreshes the idle timeout of a session with an open connection', async () => {
    const { monitor, store } = setup(['s1']);
    await store.create('s1', 'owner', 1);

    await monitor.checkAll();

    expect(store.timeouts.get('s1')).toBe(IDLE_TIMEOUT);
  });

  it('does not refresh a session without a connection', async () => {
    const { monitor, store, known } = setup([]);
    await store.create('s1', 'owner', 1);
    known.remember('s1', 'owner');

    await monitor.checkAll();

    expect(store.timeouts.get('s1')).toBe(1);
  });

  it('closes the connections of an ended session with 4401 and audits session_expired', async () => {
    const { monitor, connections, audit, known } = setup(['s1', 's1']);
    known.remember('s1', 'owner');

    await monitor.checkAll();

    expect(connections.closed).toEqual([{ sessionId: 's1', code: 4401, reason: 'session ended' }]);
    expect(audit.entries).toEqual([{ action: 'session_expired', username: 'owner' }]);
    expect(known.sessionIds()).toEqual([]);
  });

  it('audits the expiry of a known session that has no connection', async () => {
    const { monitor, audit, known } = setup([]);
    known.remember('s1', 'owner');

    await monitor.checkAll();
    await monitor.checkAll();

    expect(audit.entries).toEqual([{ action: 'session_expired', username: 'owner' }]);
  });

  it('keeps checking the other sessions when one check fails', async () => {
    const { monitor, store, logger, known } = setup(['s1']);
    await store.create('s2', 'owner', 1);
    known.remember('s2', 'owner');
    known.remember('s1', 'owner');
    const failing = jest.spyOn(store, 'refresh').mockRejectedValueOnce(new Error('redis down'));

    await monitor.checkAll();

    expect(failing).toHaveBeenCalled();
    expect(logger.lines.map((line) => line.message)).toContain('session check failed');
  });

  it('counts the idle timeout from the last closed connection', async () => {
    const { monitor, store, connections } = setup(['s1', 's1']);
    await store.create('s1', 'owner', 1);

    connections.open = ['s1'];
    await monitor.connectionClosed('s1');
    expect(store.timeouts.get('s1')).toBe(1);

    connections.open = [];
    await monitor.connectionClosed('s1');
    expect(store.timeouts.get('s1')).toBe(IDLE_TIMEOUT);
  });
});
