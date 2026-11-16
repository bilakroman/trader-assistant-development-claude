import { readFileSync } from 'node:fs';

/** The `sasl` part of a KafkaJS-style client configuration. */
export interface KafkaSaslSettings {
  readonly sasl?: { mechanism: 'scram-sha-512'; username: string; password: string };
}

/**
 * SCRAM-SHA-512 account of the service, read from environment variables. No settings means no
 * authentication, which only a broker without SASL accepts (local experiments, unit tests).
 */
export class KafkaCredentials {
  private constructor(
    private readonly username: string | undefined,
    private readonly password: string | undefined,
  ) {}

  static none(): KafkaCredentials {
    return new KafkaCredentials(undefined, undefined);
  }

  /** Reads the password file; throws Error on an inconsistent or unreadable configuration. */
  static fromFile(
    username: string | undefined,
    passwordFile: string | undefined,
  ): KafkaCredentials {
    if (!username && !passwordFile) {
      return KafkaCredentials.none();
    }
    if (!username || !passwordFile) {
      throw new Error('KAFKA_USERNAME and KAFKA_PASSWORD_FILE must be set together');
    }
    const password = readFileSync(passwordFile, 'utf8').trim();
    if (password === '') {
      throw new Error('KAFKA_PASSWORD_FILE is empty');
    }
    return new KafkaCredentials(username, password);
  }

  clientSettings(): KafkaSaslSettings {
    if (this.username === undefined || this.password === undefined) {
      return {};
    }
    return {
      sasl: { mechanism: 'scram-sha-512', username: this.username, password: this.password },
    };
  }
}
