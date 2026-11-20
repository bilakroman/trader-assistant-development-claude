import { Body, Controller, Delete, Get, Inject, Post, Req, Res, UseGuards } from '@nestjs/common';
import type { Request, Response } from 'express';
import { Configuration } from '../adapters/Configuration';
import { sessionCookie } from '../adapters/SessionCookie';
import { Login } from '../application/Login';
import { Logout } from '../application/Logout';
import { AuthenticatedSession } from '../application/ports';
import { Credentials } from '../domain/Credentials';
import { AccessGuard } from './AccessGuard';
import { CONFIGURATION, LOGIN, LOGOUT } from './tokens';
import { upstreamAnswer } from './UpstreamAnswer';

const HTTP_OK = 200;
const HTTP_NO_CONTENT = 204;

/** The session endpoints of gateway.openapi.yaml: translation only. Login and logout need no session. */
@Controller('api/v1/session')
export class SessionController {
  constructor(
    @Inject(LOGIN) private readonly login: Login,
    @Inject(LOGOUT) private readonly logout: Logout,
    @Inject(CONFIGURATION) private readonly configuration: Configuration,
  ) {}

  @Post()
  async open(@Body() body: unknown, @Res() response: Response): Promise<void> {
    const result = await this.login.execute(
      Credentials.parse(body),
      upstreamAnswer.correlationIdOf(response),
    );
    response
      .status(HTTP_OK)
      .setHeader('Set-Cookie', sessionCookie.issue(result.cookieValue))
      .json({ username: result.username, idle_timeout_seconds: result.idleTimeoutSeconds });
  }

  /** The guard has already verified the session and restarted its idle timeout. */
  @Get()
  @UseGuards(AccessGuard)
  current(@Res() response: Response): void {
    const session = (response.locals as { session: AuthenticatedSession }).session;
    response.status(HTTP_OK).json({
      username: session.username,
      idle_timeout_seconds: this.configuration.sessionIdleTimeoutSeconds,
    });
  }

  @Delete()
  async close(@Req() request: Request, @Res() response: Response): Promise<void> {
    await this.logout.execute(
      sessionCookie.valueIn(request.headers.cookie),
      upstreamAnswer.correlationIdOf(response),
    );
    response.status(HTTP_NO_CONTENT).setHeader('Set-Cookie', sessionCookie.clear()).end();
  }
}
