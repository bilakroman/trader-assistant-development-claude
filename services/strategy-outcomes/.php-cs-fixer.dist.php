<?php

declare(strict_types=1);

use PhpCsFixer\Config;
use PhpCsFixer\Finder;

$finder = Finder::create()->in([__DIR__.'/src', __DIR__.'/tests', __DIR__.'/bin', __DIR__.'/public'])->name('*.php')->notName('console');

return (new Config())
    ->setRiskyAllowed(true)
    ->setRules([
        '@PER-CS3x0' => true,
        '@Symfony' => true,
        'declare_strict_types' => true,
        'strict_param' => true,
        'yoda_style' => false,
        'phpdoc_summary' => false,
        'single_line_throw' => false,
        'concat_space' => ['spacing' => 'none'],
        'global_namespace_import' => ['import_classes' => true, 'import_functions' => false, 'import_constants' => false],
    ])
    ->setFinder($finder);
