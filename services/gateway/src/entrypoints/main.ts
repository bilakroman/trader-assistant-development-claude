import 'reflect-metadata';
import { NestFactory } from '@nestjs/core';
import { Configuration } from '../adapters/Configuration';
import { JsonLineLogger } from '../adapters/JsonLineLogger';
import { AppModule } from './AppModule';
import { NestLogger } from './NestLogger';

const PORT = 8080;
const HOST = '0.0.0.0';

/** Process entry point: Nest prescribes a function here. */
async function bootstrap(): Promise<void> {
  const writeLog = (line: string): void => {
    process.stdout.write(line);
  };
  const logger = new JsonLineLogger(
    Configuration.fromEnvironment(process.env).logLevel,
    writeLog,
    () => new Date(),
  );
  const app = await NestFactory.create(AppModule.register({ environment: process.env, writeLog }), {
    logger: new NestLogger(logger),
  });
  app.enableShutdownHooks();
  await app.listen(PORT, HOST);
  logger.info('gateway listening', { port: PORT });
}

bootstrap().catch((error: unknown) => {
  process.stderr.write(
    `${JSON.stringify({ level: 'error', service: 'gateway', message: error instanceof Error ? error.message : 'startup failed' })}\n`,
  );
  process.exit(1);
});
