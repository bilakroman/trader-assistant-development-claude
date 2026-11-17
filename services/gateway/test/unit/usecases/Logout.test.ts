import { KnownSessions } from '../../../src/application/KnownSessions';
import { Logout } from '../../../src/application/Logout';
import {
  FakeConnections,
  InMemorySessionStore,
  RecordingAudit,
  SequentialTokens,
} from '../support/fakes';

function setup(): {
  logout: Logout;
  store: InMemorySessionStore;
  audit: RecordingAudit;
  connections: FakeConnections;
  known: KnownSessions;
} {
  const store = new InMemorySessionStore();
  const audit = new RecordingAudit();
  const connections = new FakeConnections(['s1', 's1']);
  const known = new KnownSessions();
  const logout = new Logout(new SequentialTokens(), store, known, connections, audit);
  return { logout, store, audit, connections, known };
}

describe('Logout', () => {
  it('deletes the session, closes its connections with 4401 and audits logout', async () => {
    const { logout, store, audit, connections, known } = setup();
    await store.create('s1', 'owner', 60);
    known.remember('s1', 'owner');

    await logout.execute('s1.signed', 'cid-1');

    expect(store.sessions.size).toBe(0);
    expect(known.sessionIds()).toEqual([]);
    expect(connections.closed).toEqual([{ sessionId: 's1', code: 4401, reason: 'session ended' }]);
    expect(audit.entries).toEqual([
      { action: 'logout', username: 'owner', correlationId: 'cid-1' },
    ]);
  });

  it('is idempotent: a second logout does nothing and writes no audit line', async () => {
    const { logout, store, audit } = setup();
    await store.create('s1', 'owner', 60);

    await logout.execute('s1.signed', 'cid-1');
    await logout.execute('s1.signed', 'cid-2');

    expect(audit.entries).toHaveLength(1);
  });

  it.each([undefined, 'garbage'])('accepts the cookie %s without a session', async (cookie) => {
    const { logout, audit, connections } = setup();

    await expect(logout.execute(cookie, 'cid-1')).resolves.toBeUndefined();

    expect(audit.entries).toEqual([]);
    expect(connections.closed).toEqual([]);
  });
});
