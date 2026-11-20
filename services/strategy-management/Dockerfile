# Runtime image of strategy-management: one image, two commands (`http`, `worker`), locked dependencies, non-root,
# no state in the container. The same base and extensions are used by dev/Dockerfile.
FROM dunglas/frankenphp:1.13.5-php8.4-alpine AS base
RUN install-php-extensions amqp-2.1.2 rdkafka-6.0.5 pdo_pgsql apcu-5.1.28 pcntl

FROM base AS vendor
COPY --from=composer:2.8.12 /usr/bin/composer /usr/bin/composer
WORKDIR /app
COPY composer.json composer.lock ./
RUN composer install --no-dev --no-interaction --no-progress --no-scripts --no-autoloader
COPY src/ src/
RUN composer dump-autoload --no-dev --classmap-authoritative --no-interaction

FROM base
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
