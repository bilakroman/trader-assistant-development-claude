import { Module } from '@nestjs/common';
import { AccessModule } from './AccessModule';
import { SessionController } from './SessionController';
import { SessionModule } from './SessionModule';

/** The session endpoints; apart from SessionModule because the access guard they use depends on it. */
@Module({ imports: [AccessModule, SessionModule], controllers: [SessionController] })
export class SessionApiModule {}
