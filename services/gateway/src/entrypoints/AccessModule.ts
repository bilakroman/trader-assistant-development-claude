import { Module } from '@nestjs/common';
import { AllowAll } from '../adapters/AllowAll';
import { AccessGuard } from './AccessGuard';
import { ACCESS_POLICY } from './tokens';

@Module({
  providers: [{ provide: ACCESS_POLICY, useValue: new AllowAll() }, AccessGuard],
  exports: [ACCESS_POLICY, AccessGuard],
})
export class AccessModule {}
