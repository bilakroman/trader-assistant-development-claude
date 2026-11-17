import { Credentials } from '../domain/Credentials';
import { InvalidCredentialsError } from './errors';
import { KnownSessions } from './KnownSessions';
import {
  AccountStore,
  AuditLog,
  GatewayMetrics,
  PasswordVerifier,
  SessionStore,
  SessionTokens,
} from './ports';

export interface LoginResult {
  readonly username: string;
  readonly idleTimeoutSeconds: number;
  /** Value of the session cookie. */
  readonly cookieValue: string;
}

/** Use case: check the credentials against the account and open a session. */
export class Login {
  constructor(
    private readonly accounts: AccountStore,
    private readonly verifier: PasswordVerifier,
    /** A valid hash of a password nobody knows: an unknown user name costs the same verification. */
    private readonly decoyHash: string,
    private readonly store: SessionStore,
    private readonly tokens: SessionTokens,
    private readonly known: KnownSessions,
    private readonly audit: AuditLog,
    private readonly metrics: GatewayMetrics,
    private readonly idleTimeoutSeconds: number,
  ) {}

  /** Throws InvalidCredentialsError for a wrong user name or password. */
  async execute(credentials: Credentials, correlationId: string): Promise<LoginResult> {
    const account = this.accounts.find(credentials.username);
    const matches = await this.verifier.verify(
      account?.passwordHash ?? this.decoyHash,
      credentials.password,
    );
    if (account === undefined || !matches) {
      this.metrics.loginAttempt('failure');
      this.audit.record({ action: 'login_failed', username: credentials.username, correlationId });
      throw new InvalidCredentialsError();
    }
    const { sessionId, cookieValue } = this.tokens.issue();
    await this.store.create(sessionId, account.username, this.idleTimeoutSeconds);
    this.known.remember(sessionId, account.username);
    this.metrics.loginAttempt('success');
    this.audit.record({ action: 'login', username: account.username, correlationId });
    return {
      username: account.username,
      idleTimeoutSeconds: this.idleTimeoutSeconds,
      cookieValue,
    };
  }
}
