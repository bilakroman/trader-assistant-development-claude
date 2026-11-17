<?php

declare(strict_types=1);

namespace StrategyManagement\Entrypoints\Worker;

use Psr\Log\LoggerInterface;
use RuntimeException;
use StrategyManagement\Adapters\Config\Environment;
use StrategyManagement\Adapters\Metrics\PrometheusMetrics;
use StrategyManagement\Application\Clock;
use StrategyManagement\Entrypoints\OperationalEndpoints;

/**
 * The worker's own HTTP server for health and metrics. It is polled from the consume loop, so one thread serves both;
 * a request waits at most until the current poll of the consumer ends.
 */
final class WorkerHttpServer
{
    private const DEFAULT_PORT = '8080';
    private const READ_TIMEOUT_MICROSECONDS = 500_000;
    private const MAX_HEADER_LINES = 100;
    private const MAX_LINE_BYTES = 8192;
    private const UNMATCHED_ROUTE = 'unmatched';
    private const REASONS = [200 => 'OK', 404 => 'Not Found', 503 => 'Service Unavailable'];

    /** @var resource|null */
    private $socket;

    public function __construct(
        private readonly string $address,
        private readonly OperationalEndpoints $endpoints,
        private readonly PrometheusMetrics $metrics,
        private readonly Clock $clock,
        private readonly LoggerInterface $logger,
    ) {
    }

    public static function fromEnvironment(Environment $environment, OperationalEndpoints $endpoints, PrometheusMetrics $metrics, Clock $clock, LoggerInterface $logger): self
    {
        return new self('tcp://0.0.0.0:'.$environment->optional('HTTP_PORT', self::DEFAULT_PORT), $endpoints, $metrics, $clock, $logger);
    }

    public function listen(): void
    {
        $socket = @stream_socket_server($this->address, $errorCode, $errorMessage);
        if (false === $socket) {
            throw new RuntimeException(sprintf('cannot listen on %s: %s (%d)', $this->address, $errorMessage, $errorCode));
        }
        $this->socket = $socket;
    }

    /** The address actually bound, useful when the port was chosen by the system. */
    public function boundAddress(): string
    {
        return null === $this->socket ? '' : (string) stream_socket_get_name($this->socket, false);
    }

    /** Answers at most one waiting connection; waits for one up to `$maxWaitSeconds`. */
    public function serve(float $maxWaitSeconds): void
    {
        if (null === $this->socket) {
            return;
        }
        $read = [$this->socket];
        $write = null;
        $except = null;
        $seconds = (int) floor($maxWaitSeconds);
        $microseconds = (int) (($maxWaitSeconds - $seconds) * 1_000_000);
        if (1 > (int) stream_select($read, $write, $except, $seconds, $microseconds)) {
            return;
        }
        $connection = @stream_socket_accept($this->socket, 0);
        if (false === $connection) {
            return;
        }
        $this->answer($connection);
        fclose($connection);
    }

    public function close(): void
    {
        if (null !== $this->socket) {
            fclose($this->socket);
            $this->socket = null;
        }
    }

    /** @param resource $connection */
    private function answer($connection): void
    {
        stream_set_timeout($connection, 0, self::READ_TIMEOUT_MICROSECONDS);
        $started = (float) $this->clock->now()->format('U.u');
        $requestLine = fgets($connection, self::MAX_LINE_BYTES);
        $this->discardHeaders($connection);
        [$method, $target] = array_pad(explode(' ', false === $requestLine ? '' : trim($requestLine)), 2, '');
        $path = (string) parse_url($target, PHP_URL_PATH);

        $endpoint = 'GET' === $method ? $this->endpoints->respond($path) : null;
        $status = $endpoint?->status() ?? 404;
        $body = $endpoint?->body() ?? '{"status":"not found"}';
        $contentType = $endpoint?->contentType() ?? 'application/json';
        fwrite($connection, sprintf(
            "HTTP/1.1 %d %s\r\nContent-Type: %s\r\nContent-Length: %d\r\nConnection: close\r\n\r\n%s",
            $status,
            self::REASONS[$status] ?? 'Error',
            $contentType,
            strlen($body),
            $body,
        ));

        $elapsed = (float) $this->clock->now()->format('U.u') - $started;
        $this->metrics->observeRequest('GET' === $method ? 'GET' : 'OTHER', null === $endpoint ? self::UNMATCHED_ROUTE : $path, $status, max(0.0, $elapsed));
        $this->logger->debug('worker http request', ['path' => $path, 'status' => $status]);
    }

    /** @param resource $connection */
    private function discardHeaders($connection): void
    {
        for ($lines = 0; $lines < self::MAX_HEADER_LINES; ++$lines) {
            $line = fgets($connection, self::MAX_LINE_BYTES);
            if (false === $line || '' === trim($line)) {
                return;
            }
        }
    }
}
