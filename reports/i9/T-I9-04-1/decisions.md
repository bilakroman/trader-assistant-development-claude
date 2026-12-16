2026-12-14T12:21:37Z T-I9-04-1 Note: the entries below were written together at the end of the work, not at the moment of each decision.
2026-12-14T12:21:37Z T-I9-04-1 Appearance also set in _move_external and _move_candidate: they emit create without MarkerTranslator._create, against the brief's fact.
2026-12-14T12:21:37Z T-I9-04-1 Appearance kept in a new value object domain/market_structure/marker_appearance.py on MarkerEvent; a liquidity create without a trend now raises MarketStructureError instead of an empty direction.
2026-12-14T12:21:37Z T-I9-04-1 TD-19 test control answers the history request right after the triggering version (as the run loop does); the first control answered after the whole minute and queued too.
2026-12-14T12:21:37Z T-I9-04-1 Pause: no code change, the tests pass as the lead expected.
2026-12-14T12:21:37Z T-I9-04-1 Ran make acceptance-selftest because CATALOG.md changed.
