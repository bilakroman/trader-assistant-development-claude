/** Callbacks a socket reports to. */
export interface SocketHandlers {
  onOpen(): void;
  onMessage(text: string): void;
  onClose(code: number): void;
}

export interface SocketPort {
  send(text: string): void;
  close(): void;
}

/** Port that opens a text WebSocket; tests provide a fake. */
export interface SocketFactory {
  open(url: string, handlers: SocketHandlers): SocketPort;
}

/** Socket factory backed by the browser WebSocket. */
export class BrowserSocketFactory implements SocketFactory {
  open(url: string, handlers: SocketHandlers): SocketPort {
    const socket = new WebSocket(url);
    socket.addEventListener('open', () => {
      handlers.onOpen();
    });
    socket.addEventListener('message', (event: MessageEvent<unknown>) => {
      if (typeof event.data === 'string') {
        handlers.onMessage(event.data);
      }
    });
    socket.addEventListener('close', (event: CloseEvent) => {
      handlers.onClose(event.code);
    });
    return {
      send: (text: string): void => {
        socket.send(text);
      },
      close: (): void => {
        socket.close();
      },
    };
  }
}
