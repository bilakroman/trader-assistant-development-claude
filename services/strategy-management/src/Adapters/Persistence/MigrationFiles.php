<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Persistence;

use RuntimeException;

/** The migration files of the service: `<version>_<description>.sql` in one directory. */
final readonly class MigrationFiles
{
    public function __construct(private string $directory)
    {
    }

    /** @return list<string> versions in the order they must be applied */
    public function versions(): array
    {
        $paths = glob($this->directory.'/*.sql');
        if (false === $paths) {
            throw new RuntimeException('the migrations directory cannot be read');
        }
        sort($paths);

        return array_map(static fn (string $path): string => basename($path, '.sql'), $paths);
    }

    public function contentOf(string $version): string
    {
        $content = file_get_contents($this->directory.'/'.$version.'.sql');
        if (false === $content) {
            throw new RuntimeException(sprintf('migration %s cannot be read', $version));
        }

        return $content;
    }
}
