import type { Response } from 'express';
import { UpstreamResult } from '../application/ports';

/** Sends what an internal service answered to the client unchanged. */
export class UpstreamAnswers {
  send(response: Response, result: UpstreamResult): void {
    response.status(result.status).type(result.contentType).send(result.body);
  }

  /** The correlation id the middleware attached to the response. */
  correlationIdOf(response: Response): string {
    return (response.locals as { correlationId: string }).correlationId;
  }
}

export const upstreamAnswer = new UpstreamAnswers();
