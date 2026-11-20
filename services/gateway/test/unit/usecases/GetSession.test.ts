import { GetSession } from '../../../src/application/GetSession';
import { KnownSessions } from '../../../src/application/KnownSessions';
import { InMemorySessionStore, RecordingAudit, SequentialTokens } from '../support/fakes';

const IDLE_TIMEOUT = 600;

function setup(): {
  getSession: GetSession;
  store: InMemorySessionStore;
  audit: RecordingAudit;
  known: KnownSessions;
} {
  const store = new InMemorySessionStore();
  const audit = new RecordingAudit();
  const known = new KnownSessions();
  const getSession = new GetSession(new SequentialTokens(), store, known, audit, IDLE_TIMEOUT);
  return { getSession, store, audit, known };
}

describe('GetSession', () => {
  it('returns the session of a valid cookie and restarts its idle timeout', async () => {
    const { getSession, store } = setup();
    await store.create('s1', 'owner', 1);

    const session = await getSession.execute('s1.signed');

    expect(session).toMatchObject({ sessionId: 's1', username: 'owner' });
    expect(store.timeouts.get('s1')).toBe(IDLE_TIMEOUT);
  });

  it('returns undefined without a cookie or with a cookie that is not signed', async () => {
    const { getSession } = setup();

    expect(await getSession.execute(undefined)).toBeUndefined();
    expect(await getSession.execute('s1.forged')).toBeUndefined();
  });

  it('returns undefined for a session the store does not know, without an audit line', async () => {
    const { getSession, audit } = setup();

    expect(await getSession.execute('s9.signed')).toBeUndefined();
    expect(audit.entries).toEqual([]);
  });

  it('audits session_expired once when a session this process knew has ended', async () => {
    const { getSession, store, audit } = setup();
    await store.create('s1', 'owner', 1);
    await getSession.execute('s1.signed');
    store.expire('s1');

    await getSession.execute('s1.signed', 'cid-1');
    await getSession.execute('s1.signed', 'cid-2');

    expect(audit.entries).toEqual([
      { action: 'session_expired', username: 'owner', correlationId: 'cid-1' },
    ]);
  });
});
