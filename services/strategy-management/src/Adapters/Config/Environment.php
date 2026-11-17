<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Config;

/** Read access to environment variables and to the secret files they point at (`<NAME>_FILE`). */
final readonly class Environment
{
    private const FILE_SUFFIX = '_FILE';

    /** @param array<string, string> $variables */
    public function __construct(private array $variables)
    {
    }

    public static function fromProcess(): self
    {
        $variables = [];
        foreach (getenv() as $name => $value) {
            $variables[(string) $name] = (string) $value;
        }

        return new self($variables);
    }

    public function required(string $name): string
    {
        $value = $this->variables[$name] ?? '';
        if ('' === $value) {
            throw ConfigurationError::because(sprintf('the environment variable %s is required', $name));
        }

        return $value;
    }

    public function optional(string $name, string $default): string
    {
        $value = $this->variables[$name] ?? '';

        return '' === $value ? $default : $value;
    }

    public function has(string $name): bool
    {
        return '' !== ($this->variables[$name] ?? '');
    }

    /** The first line of the file named by `<NAME>_FILE`, without its line break. */
    public function secret(string $name): string
    {
        $path = $this->required($name.self::FILE_SUFFIX);
        $content = is_readable($path) ? file_get_contents($path) : false;
        if (false === $content) {
            throw ConfigurationError::because(sprintf('the secret file named by %s%s cannot be read', $name, self::FILE_SUFFIX));
        }
        $secret = rtrim($content, "\r\n");
        if ('' === $secret) {
            throw ConfigurationError::because(sprintf('the secret file named by %s%s is empty', $name, self::FILE_SUFFIX));
        }

        return $secret;
    }
}
