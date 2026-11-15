import { createHash } from 'node:crypto';
import { Price } from './price';
export { Money } from '../domain/money';

export class Candle {
  constructor(readonly close: Price) {}
  digest(): string {
    return createHash('sha1').update(String(this.close)).digest('hex');
  }
}
