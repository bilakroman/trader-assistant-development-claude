import { Candle } from '../domain/candle';

export class UseCase {
  constructor(readonly candle: Candle) {}
}
