import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { FileAccountStore } from '../../../src/adapters/FileAccountStore';
import { HmacSessionTokens } from '../../../src/adapters/HmacSessionTokens';
import { LoggerAuditLog } from '../../../src/adapters/LoggerAuditLog';
import { SessionAccessPolicy } from '../../../src/adapters/SessionAccessPolicy';
import { sessionCookie } from '../../../src/adapters/SessionCookie';
import { GetSession } from '../../../src/application/GetSession';
import { KnownSessions } from '../../../src/application/KnownSessions';
import { RecordingLogger } from '../support/fixtures';
import {
  FakeAccounts,
  InMemorySessionStore,
  RecordingAudit,
  SequentialTokens,
} from '../support/fakes';

describe('SessionCookie', () => {
  it('sets HttpOnly, SameSite=Strict and Path=/ and no Max-Age or Expires', () => {
    const header = sessionCookie.issue('abc.def');

    expect(header).toBe('ta_session=abc.def; Path=/; HttpOnly; SameSite=Strict');
    expect(header).not.toMatch(/max-age|expires|secure/i);
  });

  it('clears the cookie with a date in the past', () => {
    expect(sessionCookie.clear()).toBe(
      'ta_session=; Path=/; HttpOnly; SameSite=Strict; Expires=Thu, 01 Jan 1970 00:00:00 GMT',
    );
  });

  it.each([
    ['ta_session=abc', 'abc'],
    ['theme=dark; ta_session=abc.def; other=1', 'abc.def'],
    ['  ta_session = abc ', 'abc'],
    ['x_ta_session=abc', undefined],
    ['other=1', undefined],
    ['', undefined],
    [undefined, undefined],
  ])('reads the session cookie from %j', (header, expected) => {
    expect(sessionCookie.valueIn(header)).toBe(expected);
  });

  it('reads the cookie from a header that arrived in several lines', () => {
    expect(sessionCookie.valueIn(['a=1', 'ta_session=abc'])).toBe('abc');
  });
});

describe('HmacSessionTokens', () => {
  const tokens = new HmacSessionTokens('signing-key');

  it('issues a session id of 32 random bytes with a cookie value that verifies to it', () => {
    const { sessionId, cookieValue } = tokens.issue();

    expect(Buffer.from(sessionId, 'base64url')).toHaveLength(32);
    expect(tokens.verify(cookieValue)).toBe(sessionId);
  });

  it('issues a different id every time', () => {
    expect(tokens.issue().sessionId).not.toBe(tokens.issue().sessionId);
  });

  it('rejects a cookie value with a changed id, a changed signature or no signature', () => {
    const { sessionId, cookieValue } = tokens.issue();
    const signature = cookieValue.slice(sessionId.length + 1);
    // Replace the last character by a different one: a fixed replacement equals the original in 1 of 64 cases.
    const changeLast = (value: string): string =>
      `${value.slice(0, -1)}${value.endsWith('A') ? 'B' : 'A'}`;

    expect(tokens.verify(`${changeLast(sessionId)}.${signature}`)).toBeUndefined();
    expect(tokens.verify(`${sessionId}.${changeLast(signature)}`)).toBeUndefined();
    expect(tokens.verify(sessionId)).toBeUndefined();
    expect(tokens.verify('')).toBeUndefined();
    expect(tokens.verify(`${sessionId}.`)).toBeUndefined();
  });

  it('rejects a cookie value signed with another key', () => {
    const { cookieValue } = new HmacSessionTokens('another-key').issue();

    expect(tokens.verify(cookieValue)).toBeUndefined();
  });
});

describe('FileAccountStore', () => {
  const directory = mkdtempSync(join(tmpdir(), 'gateway-account-'));
  const file = (content: string): string => {
    const path = join(directory, `account-${String(Math.random())}`);
    writeFileSync(path, content);
    return path;
  };
  const HASH = '$argon2id$v=19$m=19456,t=2,p=1$c2FsdA$aGFzaA';

  it('finds the account of the file by its user name only', () => {
    const store = FileAccountStore.fromFile(file(`owner:${HASH}\n`));

    expect(store.find('owner')).toEqual({ username: 'owner', passwordHash: HASH });
    expect(store.find('Owner')).toBeUndefined();
    expect(store.find('')).toBeUndefined();
  });

  it.each([
    ['an empty file', ''],
    ['no separator', 'owner'],
    ['no user name', `:${HASH}`],
    ['a hash that is not Argon2id', 'owner:$2y$10$abcdef'],
    ['a placeholder hash', 'owner:replace-with-hash'],
    ['two lines', `owner:${HASH}\nother:${HASH}`],
  ])('refuses a file with %s', (_name, content) => {
    expect(() => FileAccountStore.fromFile(file(content))).toThrow('APP_ACCOUNT_FILE');
  });
});

describe('LoggerAuditLog', () => {
  it('writes an info line with audit true, the action and the user name', () => {
    const logger = new RecordingLogger();

    new LoggerAuditLog(logger).record({
      action: 'login_failed',
      username: 'owner',
      correlationId: 'cid',
    });

    expect(logger.lines).toEqual([
      {
        level: 'info',
        message: 'login_failed',
        fields: { audit: true, action: 'login_failed', username: 'owner', correlation_id: 'cid' },
      },
    ]);
  });
});

describe('SessionAccessPolicy', () => {
  async function decide(
    cookie: string | undefined,
    accounts = new FakeAccounts(),
  ): Promise<string> {
    const store = new InMemorySessionStore();
    await store.create('s1', 'owner', 60);
    await store.create('s2', 'former-owner', 60);
    const getSession = new GetSession(
      new SequentialTokens(),
      store,
      new KnownSessions(),
      new RecordingAudit(),
      60,
    );
    const decision = await new SessionAccessPolicy(getSession, accounts).decide({
      transport: 'http',
      path: '/api/v1/candles',
      headers: { cookie },
    });
    return decision.outcome;
  }

  it('grants a valid session of the configured account', async () => {
    expect(await decide('ta_session=s1.signed')).toBe('granted');
  });

  it.each([undefined, 'other=1', 'ta_session=s1.forged', 'ta_session=s7.signed'])(
    'answers unauthenticated for the cookie header %j',
    async (cookie) => {
      expect(await decide(cookie)).toBe('unauthenticated');
    },
  );

  it('refuses a valid session of a user the account store no longer knows', async () => {
    expect(await decide('ta_session=s2.signed')).toBe('forbidden');
  });
});
