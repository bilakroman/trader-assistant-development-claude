# Images of strategy-management, one file (TD-3). Target `dev`: the toolchain image (lint, test), see the "Toolchain
# convention" section of the service README. Target `prod` (the last stage, built when no target is named): the
# runtime image, one image with two commands (`http`, `worker`), locked dependencies, non-root, no state in the
# container. The stage `base` holds the base image and the PHP extensions both targets need, compiled once.
FROM dunglas/frankenphp:1.13.5-php8.4-alpine AS base
RUN install-php-extensions amqp-2.1.2 rdkafka-6.0.5 pdo_pgsql apcu-5.1.28 pcntl

# Composer is needed by `dev` and by the prod build stage, not by the runtime image, so it stays out of `base`.
FROM composer:2.8.12 AS composer

FROM base AS dev
COPY --from=composer /usr/bin/composer /usr/bin/composer
ENV COMPOSER_HOME=/tmp/composer COMPOSER_CACHE_DIR=/tmp/composer-cache COMPOSER_NO_INTERACTION=1 \
    PHP_CS_FIXER_IGNORE_ENV=1
WORKDIR /opt/app
COPY composer.json composer.lock ./
RUN composer install --no-interaction --no-progress --no-scripts --no-autoloader
WORKDIR /work

FROM base AS vendor
COPY --from=composer /usr/bin/composer /usr/bin/composer
WORKDIR /app
COPY composer.json composer.lock ./
RUN composer install --no-dev --no-interaction --no-progress --no-scripts --no-autoloader
COPY src/ src/
RUN composer dump-autoload --no-dev --classmap-authoritative --no-interaction

# The dev run (make dev-up, T-I6-02-2): the runtime image of `prod` without the code. The code of a working copy is
# bind-mounted over /app by deploy/dev/strategy-management.yaml, the autoloader is not class-map-authoritative so a new class is
# found, and the cache directory is a tmpfs, so a restart of the container applies a change.
FROM vendor AS devvendor
RUN composer dump-autoload --no-dev --no-interaction

FROM base AS devrun
ENV APP_ENV=prod APP_DEBUG=0 XDG_DATA_HOME=/tmp/caddy-data XDG_CONFIG_HOME=/tmp/caddy-config
RUN adduser -S -D -H -u 10001 -s /sbin/nologin app \
    && setcap -r /usr/local/bin/frankenphp
COPY docker/php.ini "$PHP_INI_DIR/conf.d/zz-app.ini"
COPY docker/Caddyfile /etc/frankenphp/Caddyfile
WORKDIR /app
COPY --from=devvendor /app/vendor/ vendor/
USER 10001
EXPOSE 8080
ENTRYPOINT ["/app/bin/entrypoint.sh"]
CMD ["http"]

FROM base AS prod
ENV APP_ENV=prod APP_DEBUG=0 XDG_DATA_HOME=/tmp/caddy-data XDG_CONFIG_HOME=/tmp/caddy-config
RUN adduser -S -D -H -u 10001 -s /sbin/nologin app \
    # The server binary carries a file capability (bind to low ports); with all capabilities dropped the kernel
    # refuses to execute it. The service listens on port 8080 and needs none.
    && setcap -r /usr/local/bin/frankenphp
COPY docker/php.ini "$PHP_INI_DIR/conf.d/zz-app.ini"
COPY docker/Caddyfile /etc/frankenphp/Caddyfile
WORKDIR /app
COPY --from=vendor /app/vendor/ vendor/
COPY composer.json ./
COPY bin/ bin/
COPY config/ config/
COPY public/ public/
COPY migrations/ migrations/
COPY src/ src/
RUN php bin/console cache:warmup --env=prod --no-debug \
    && chmod -R a+rX /app
USER 10001
EXPOSE 8080
ENTRYPOINT ["/app/bin/entrypoint.sh"]
CMD ["http"]
