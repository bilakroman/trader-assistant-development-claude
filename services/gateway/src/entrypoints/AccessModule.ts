import { Module } from '@nestjs/common';
import { SessionAccessPolicy } from '../adapters/SessionAccessPolicy';
import { GetSession } from '../application/GetSession';
import { AccountStore } from '../application/ports';
import { AccessGuard } from './AccessGuard';
import { SessionModule } from './SessionModule';
import { ACCESS_POLICY, ACCOUNT_STORE, GET_SESSION } from './tokens';

@Module({
  imports: [SessionModule],
  providers: [
    {
      provide: ACCESS_POLICY,
      useFactory: (getSession: GetSession, accounts: AccountStore): SessionAccessPolicy =>
        new SessionAccessPolicy(getSession, accounts),
      inject: [GET_SESSION, ACCOUNT_STORE],
    },
    AccessGuard,
  ],
  exports: [ACCESS_POLICY, AccessGuard],
})
export class AccessModule {}
