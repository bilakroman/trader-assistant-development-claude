import { CanActivate, ExecutionContext, Inject, Injectable } from '@nestjs/common';
import type { Request, Response } from 'express';
import { AccessDeniedError, UnauthenticatedError } from '../application/errors';
import { AccessPolicy } from '../application/ports';
import { ACCESS_POLICY } from './tokens';

/** REST guard: asks the AccessPolicy, the same port the WebSocket handshake asks, and keeps the session for the controller. */
@Injectable()
export class AccessGuard implements CanActivate {
  constructor(@Inject(ACCESS_POLICY) private readonly policy: AccessPolicy) {}

  async canActivate(context: ExecutionContext): Promise<boolean> {
    const http = context.switchToHttp();
    const request = http.getRequest<Request>();
    const decision = await this.policy.decide({
      transport: 'http',
      path: request.path,
      headers: request.headers,
    });
    if (decision.outcome === 'unauthenticated') {
      throw new UnauthenticatedError();
    }
    if (decision.outcome === 'forbidden' || decision.session === undefined) {
      throw new AccessDeniedError();
    }
    http.getResponse<Response>().locals['session'] = decision.session;
    return true;
  }
}
