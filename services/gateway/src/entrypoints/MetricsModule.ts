import { Module } from '@nestjs/common';
import { MetricsController } from './MetricsController';

@Module({ controllers: [MetricsController] })
export class MetricsModule {}
