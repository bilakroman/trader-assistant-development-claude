import { HttpAdapterHost } from '@nestjs/core';
import { Inject, Injectable, OnApplicationBootstrap, OnModuleDestroy } from '@nestjs/common';
import type { IncomingMessage, Server } from 'node:http';
import type { Duplex } from 'node:stream';
import { WebSocket, WebSocketServer } from 'ws';
import { WsFrameSink } from '../adapters/WsFrameSink';
import { RealtimeService } from '../application/RealtimeService';
import { AccessPolicy, Logger } from '../application/ports';
import { ACCESS_POLICY, LOGGER, REALTIME_SERVICE } from './tokens';

const WS_PATH = '/ws';
const MAX_FRAME_BYTES = 64 * 1024;
const NOT_TEXT_FRAME = '';

/** GET /ws: runs the handshake through the AccessPolicy and hands each connection to the RealtimeService. */
@Injectable()
export class WebSocketEndpoint implements OnApplicationBootstrap, OnModuleDestroy {
  private readonly server = new WebSocketServer({ noServer: true, maxPayload: MAX_FRAME_BYTES });

  constructor(
    private readonly httpHost: HttpAdapterHost,
    @Inject(ACCESS_POLICY) private readonly policy: AccessPolicy,
    @Inject(REALTIME_SERVICE) private readonly realtime: RealtimeService,
    @Inject(LOGGER) private readonly logger: Logger,
  ) {}

  onApplicationBootstrap(): void {
    const httpServer = this.httpHost.httpAdapter.getHttpServer() as Server;
    httpServer.on('upgrade', (request: IncomingMessage, socket: Duplex, head: Buffer) => {
      this.handshake(request, socket, head);
    });
  }

  onModuleDestroy(): void {
    this.server.close();
  }

  private handshake(request: IncomingMessage, socket: Duplex, head: Buffer): void {
    const path = new URL(request.url ?? '/', 'http://gateway').pathname;
    if (path !== WS_PATH) {
      this.refuse(socket, '404 Not Found');
      return;
    }
    if (!this.policy.allows({ transport: 'websocket', path, headers: request.headers })) {
      this.refuse(socket, '403 Forbidden');
      return;
    }
    this.server.handleUpgrade(request, socket, head, (client) => {
      this.accept(client);
    });
  }

  private accept(client: WebSocket): void {
    const connection = this.realtime.open(new WsFrameSink(client));
    client.on('message', (data: Buffer, isBinary: boolean) => {
      connection.receive(isBinary ? NOT_TEXT_FRAME : data.toString('utf8'));
    });
    client.on('close', () => {
      connection.close();
    });
    client.on('error', (error: Error) => {
      this.logger.warn('websocket error', { connection_id: connection.id, reason: error.message });
    });
  }

  private refuse(socket: Duplex, status: string): void {
    socket.write(`HTTP/1.1 ${status}\r\nConnection: close\r\nContent-Length: 0\r\n\r\n`);
    socket.destroy();
  }
}
