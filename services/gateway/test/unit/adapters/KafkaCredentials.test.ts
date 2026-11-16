import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { KafkaCredentials } from '../../../src/adapters/KafkaCredentials';

function passwordFile(content: string): string {
  const path = join(mkdtempSync(join(tmpdir(), 'kafka-credentials-')), 'password');
  writeFileSync(path, content);
  return path;
}

describe('KafkaCredentials', () => {
  it('means no authentication without settings', () => {
    expect(KafkaCredentials.fromFile(undefined, undefined).clientSettings()).toEqual({});
  });

  it('turns the account into SCRAM-SHA-512 settings, trimming the password', () => {
    const credentials = KafkaCredentials.fromFile('gateway', passwordFile('secret-value\n'));

    expect(credentials.clientSettings()).toEqual({
      sasl: { mechanism: 'scram-sha-512', username: 'gateway', password: 'secret-value' },
    });
  });

  it('fails fast on a user name without a file, a file without a user name, or an empty file', () => {
    expect(() => KafkaCredentials.fromFile('gateway', undefined)).toThrow('together');
    expect(() => KafkaCredentials.fromFile(undefined, '/run/secrets/x')).toThrow('together');
    expect(() => KafkaCredentials.fromFile('gateway', passwordFile('\n'))).toThrow('empty');
  });
});
