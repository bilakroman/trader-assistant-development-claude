# Toolchain image of strategy-management: same PHP and extensions as the runtime image, locked dev dependencies.
# See the "Toolchain convention" section of the service README.
FROM dunglas/frankenphp:1.13.5-php8.4-alpine
RUN install-php-extensions amqp-2.1.2 rdkafka-6.0.5 pdo_pgsql apcu-5.1.28 pcntl
COPY --from=composer:2.8.12 /usr/bin/composer /usr/bin/composer
ENV COMPOSER_HOME=/tmp/composer COMPOSER_CACHE_DIR=/tmp/composer-cache COMPOSER_NO_INTERACTION=1 \
    PHP_CS_FIXER_IGNORE_ENV=1
WORKDIR /opt/app
COPY composer.json composer.lock ./
RUN composer install --no-interaction --no-progress --no-scripts --no-autoloader
WORKDIR /work
