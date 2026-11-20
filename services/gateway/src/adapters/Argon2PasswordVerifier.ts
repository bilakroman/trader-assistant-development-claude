import { hash, verify } from 'argon2';
import { randomBytes } from 'node:crypto';
import { PasswordVerifier } from '../application/ports';

const ARGON2ID = 2;
/** The parameters of `make set-password` (docs/design.md): memory 19 MiB, 2 iterations, parallelism 1. */
const MEMORY_COST_KIB = 19456;
const TIME_COST = 2;
const PARALLELISM = 1;
const DECOY_PASSWORD_BYTES = 32;

/** Argon2id verification with the node binding of the reference implementation. */
export class Argon2PasswordVerifier implements PasswordVerifier {
  /** A hash of a random password, with the same parameters as the account hash. */
  static decoyHash(): Promise<string> {
    return hash(randomBytes(DECOY_PASSWORD_BYTES), {
      type: ARGON2ID,
      memoryCost: MEMORY_COST_KIB,
      timeCost: TIME_COST,
      parallelism: PARALLELISM,
    });
  }

  async verify(passwordHash: string, password: string): Promise<boolean> {
    try {
      return await verify(passwordHash, password);
    } catch {
      // A malformed stored hash can never match.
      return false;
    }
  }
}
