import { readFileSync } from 'node:fs';
import { Account, AccountStore } from '../application/ports';

const SEPARATOR = ':';
const ARGON2ID_PREFIX = '$argon2id$';

/** The account file written by `make set-password`: one line `<username>:<argon2id hash>`, read at start. */
export class FileAccountStore implements AccountStore {
  private constructor(private readonly account: Account) {}

  /** Throws Error when the file is unreadable or not one `<username>:<argon2id hash>` line. */
  static fromFile(path: string): FileAccountStore {
    const line = readFileSync(path, 'utf8').trim();
    const separator = line.indexOf(SEPARATOR);
    const username = line.slice(0, separator);
    const passwordHash = line.slice(separator + 1);
    if (separator < 1 || !passwordHash.startsWith(ARGON2ID_PREFIX) || line.includes('\n')) {
      throw new Error('APP_ACCOUNT_FILE must hold one line <username>:<argon2id hash>');
    }
    return new FileAccountStore({ username, passwordHash });
  }

  find(username: string): Account | undefined {
    return username === this.account.username ? this.account : undefined;
  }
}
