import { randomUUID } from 'node:crypto';
import { IdGenerator } from '../application/ports';

export class CryptoIdGenerator implements IdGenerator {
  next(): string {
    return randomUUID();
  }
}
