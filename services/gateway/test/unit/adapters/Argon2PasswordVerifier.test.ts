import { hash } from 'argon2';
import { Argon2PasswordVerifier } from '../../../src/adapters/Argon2PasswordVerifier';

describe('Argon2PasswordVerifier', () => {
  const verifier = new Argon2PasswordVerifier();

  it('accepts the password of an Argon2id hash and refuses another one', async () => {
    const stored = await hash('correct horse', {
      type: 2,
      memoryCost: 19456,
      timeCost: 2,
      parallelism: 1,
    });

    expect(await verifier.verify(stored, 'correct horse')).toBe(true);
    expect(await verifier.verify(stored, 'wrong horse')).toBe(false);
  });

  it('refuses everything against a malformed hash instead of failing', async () => {
    expect(await verifier.verify('not-a-hash', 'anything')).toBe(false);
  });

  it('makes a decoy hash with the parameters of the account hash that no password matches', async () => {
    const decoy = await Argon2PasswordVerifier.decoyHash();

    expect(decoy).toMatch(/^\$argon2id\$v=19\$m=19456,t=2,p=1\$/);
    expect(await verifier.verify(decoy, 'anything')).toBe(false);
  });
});
