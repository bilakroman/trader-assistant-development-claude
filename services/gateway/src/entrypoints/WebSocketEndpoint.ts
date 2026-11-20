import { HttpAdapterHost } from '@nestjs/core';
import { Inject, Injectable, OnApplicationBootstrap, OnModuleDestroy } from '@nestjs/common';
import type { IncomingMessage, Server } from 'node:http';
import type { Duplex } from 'node:stream';
import { WebSocket, WebSocketServer } from 'ws';
import { WsFrameSink } from '../adapters/WsFrameSink';
import { RealtimeService } from '../application/RealtimeService';
import { SessionMonitor } from '../application/SessionMonitor';
import { AccessPolicy, AuthenticatedSession, IdGenerator, Logger } from '../application/ports';
import { CORRELATION_HEADER, CorrelationIdMiddleware } from './CorrelationIdMiddleware';
import { Problem, problems } from './Problems';
import { ACCESS_POLICY, ID_GENERATOR, LOGGER, REALTIME_SERVICE, SESSION_MONITOR } from './tokens';

const WS_PATH = '/ws';
const MAX_FRAME_BYTES = 64 * 1024;
const NOT_TEXT_FRAME = '';

/**
 * GET /ws: runs the handshake through the AccessPolicy and hands each connection, bound to its session, to the
 * RealtimeService. A refused handshake is an HTTP answer with a problem body; no WebSocket is opened.
 */
@Injectable()
export class WebSocketEndpoint implements OnApplicationBootstrap, OnModuleDestroy {
  private readonly server = new WebSocketServer({ noServer: true, maxPayload: MAX_FRAME_BYTES });

  constructor(
    private readonly httpHost: HttpAdapterHost,
    @Inject(ACCESS_POLICY) private readonly policy: AccessPolicy,
    @Inject(REALTIME_SERVICE) private readonly realtime: RealtimeService,
    @Inject(SESSION_MONITOR) private readonly monitor: SessionMonitor,
    @Inject(ID_GENERATOR) private readonly ids: IdGenerator,
    @Inject(LOGGER) private readonly logger: Logger,
  ) {}

  onApplicationBootstrap(): void {
    const httpServer = this.httpHost.httpAdapter.getHttpServer() as Server;
    httpServer.on('upgrade', (request: IncomingMessage, socket: Duplex, head: Buffer) => {
      void this.handshake(request, socket, head);
    });
  }

  onModuleDestroy(): void {
    this.server.close();
  }

  private async handshake(request: IncomingMessage, socket: Duplex, head: Buffer): Promise<void> {
    const correlationId = this.correlationIdOf(request);
    const path = new URL(request.url ?? '/', 'http://gateway').pathname;
    if (path !== WS_PATH) {
      this.refuse(socket, problems.notFound(), correlationId);
      return;
    }
    try {
      const decision = await this.policy.decide({
        transport: 'websocket',
        path,
        headers: request.headers,
      });
      if (decision.outcome === 'unauthenticated') {
        this.refuse(socket, problems.unauthorized(), correlationId);
      } else if (decision.outcome === 'forbidden' || decision.session === undefined) {
        this.refuse(socket, problems.forbidden(), correlationId);
      } else if (!socket.destroyed) {
        const session = decision.session;
        this.server.handleUpgrade(request, socket, head, (client) => {
          this.accept(client, session);
        });
      }
    } catch (error) {
      this.logger.error('websocket handshake failed', {
        correlation_id: correlationId,
        reason: error instanceof Error ? error.message : 'unknown error',
      });
      this.refuse(socket, problems.internal(), correlationId);
    }
  }

  private accept(client: WebSocket, session: AuthenticatedSession): void {
    const connection = this.realtime.open(new WsFrameSink(client), session.sessionId);
    client.on('message', (data: Buffer, isBinary: boolean) => {
      connection.receive(isBinary ? NOT_TEXT_FRAME : data.toString('utf8'));
    });
    client.on('close', () => {
      connection.close();
      this.monitor.connectionClosed(session.sessionId).catch((error: unknown) => {
        this.logger.warn('session refresh after close failed', {
          connection_id: connection.id,
          reason: error instanceof Error ? error.message : 'unknown error',
        });
      });
    });
    client.on('error', (error: Error) => {
      this.logger.warn('websocket error', { connection_id: connection.id, reason: error.message });
    });
  }

  private correlationIdOf(request: IncomingMessage): string {
    const supplied = request.headers[CORRELATION_HEADER];
    return typeof supplied === 'string' && CorrelationIdMiddleware.isValid(supplied)
      ? supplied
      : this.ids.next();
  }

  private refuse(socket: Duplex, problem: Problem, correlationId: string): void {
    const body = JSON.stringify(problem.bodyFor(correlationId));
    socket.write(
      [
        `HTTP/1.1 ${String(problem.status)} ${problem.title}`,
        'Content-Type: application/problem+json',
        `Content-Length: ${String(Buffer.byteLength(body))}`,
        `X-Correlation-Id: ${correlationId}`,
        'Connection: close',
        '',
        body,
      ].join('\r\n'),
    );
    socket.destroy();
  }
}
