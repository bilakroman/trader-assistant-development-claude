import { InvalidCredentialsError } from '../../../src/application/errors';
import { KnownSessions } from '../../../src/application/KnownSessions';
import { Login } from '../../../src/application/Login';
import { Credentials } from '../../../src/domain/Credentials';
import { RecordingMetrics } from '../support/RecordingMetrics';
import {
  CountingVerifier,
  FakeAccounts,
  InMemorySessionStore,
  RecordingAudit,
  SequentialTokens,
} from '../support/fakes';

const CORRELATION_ID = '8a3c1c0e-2f55-4a5e-9d3e-5f6f5f0f9a01';
const IDLE_TIMEOUT = 7200;

function setup(): {
  login: Login;
  store: InMemorySessionStore;
  verifier: CountingVerifier;
  audit: RecordingAudit;
  metrics: RecordingMetrics;
  known: KnownSessions;
} {
  const store = new InMemorySessionStore();
  const verifier = new CountingVerifier();
  const audit = new RecordingAudit();
  const metrics = new RecordingMetrics();
  const known = new KnownSessions();
  const login = new Login(
    new FakeAccounts(),
    verifier,
    'decoy-hash',
    store,
    new SequentialTokens(),
    known,
    audit,
    metrics,
    IDLE_TIMEOUT,
  );
  return { login, store, verifier, audit, metrics, known };
}

const credentials = (username: string, password: string): Credentials =>
  Credentials.parse({ username, password });

describe('Login', () => {
  it('opens a session with the idle timeout and returns the cookie value', async () => {
    const { login, store, known } = setup();

    const result = await login.execute(credentials('owner', 'correct'), CORRELATION_ID);

    expect(result).toEqual({
      username: 'owner',
      idleTimeoutSeconds: 7200,
      cookieValue: 's1.signed',
    });
    expect(store.sessions.get('s1')).toBe('owner');
    expect(store.timeouts.get('s1')).toBe(IDLE_TIMEOUT);
    expect(known.sessionIds()).toEqual(['s1']);
  });

  it('writes one login audit line and counts a success', async () => {
    const { login, audit, metrics } = setup();

    await login.execute(credentials('owner', 'correct'), CORRELATION_ID);

    expect(audit.entries).toEqual([
      { action: 'login', username: 'owner', correlationId: CORRELATION_ID },
    ]);
    expect(metrics.logins).toEqual(['success']);
  });

  it('refuses a wrong password, opens no session and audits login_failed without the password', async () => {
    const { login, store, audit, metrics } = setup();

    await expect(
      login.execute(credentials('owner', 'wrong'), CORRELATION_ID),
    ).rejects.toBeInstanceOf(InvalidCredentialsError);

    expect(store.sessions.size).toBe(0);
    expect(audit.entries).toEqual([
      { action: 'login_failed', username: 'owner', correlationId: CORRELATION_ID },
    ]);
    expect(JSON.stringify(audit.entries)).not.toContain('wrong');
    expect(metrics.logins).toEqual(['failure']);
  });

  it('costs one verification for an unknown user name, against the decoy hash', async () => {
    const { login, verifier, audit } = setup();

    await expect(
      login.execute(credentials('nobody', 'correct'), CORRELATION_ID),
    ).rejects.toBeInstanceOf(InvalidCredentialsError);

    expect(verifier.hashes).toEqual(['decoy-hash']);
    expect(audit.entries[0]).toMatchObject({ action: 'login_failed', username: 'nobody' });
  });

  it('costs one verification for a known user name too', async () => {
    const { login, verifier } = setup();

    await login.execute(credentials('owner', 'correct'), CORRELATION_ID);

    expect(verifier.hashes).toEqual(['hash-1']);
  });

  it('gives the same error for an unknown user and a wrong password', async () => {
    const { login } = setup();

    const unknown = await login.execute(credentials('nobody', 'x'), CORRELATION_ID).catch(String);
    const wrong = await login.execute(credentials('owner', 'x'), CORRELATION_ID).catch(String);

    expect(unknown).toBe(wrong);
  });
});
