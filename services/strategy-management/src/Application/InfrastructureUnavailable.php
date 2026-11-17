<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use RuntimeException;

/** A dependency (database, broker) did not answer; the work may succeed later. */
abstract class InfrastructureUnavailable extends RuntimeException
{
}
