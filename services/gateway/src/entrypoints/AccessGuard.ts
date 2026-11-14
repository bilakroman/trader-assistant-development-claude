import { CanActivate, ExecutionContext, Inject, Injectable } from '@nestjs/common';
import type { Request } from 'express';
import { AccessDeniedError } from '../application/errors';
import { AccessPolicy } from '../application/ports';
import { ACCESS_POLICY } from './tokens';

/** REST guard: asks the AccessPolicy, the same port the WebSocket handshake asks. */
@Injectable()
export class AccessGuard implements CanActivate {
  constructor(@Inject(ACCESS_POLICY) private readonly policy: AccessPolicy) {}

  canActivate(context: ExecutionContext): boolean {
    const request = context.switchToHttp().getRequest<Request>();
    if (!this.policy.allows({ transport: 'http', path: request.path, headers: request.headers })) {
      throw new AccessDeniedError();
    }
    return true;
  }
}
