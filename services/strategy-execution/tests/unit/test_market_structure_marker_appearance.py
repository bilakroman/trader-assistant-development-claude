"""The look of the markers over the synthetic sets and the warm-up snapshot (AC-I9-10; MS-43 .. MS-47)."""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterable

import pytest

from adapters.event_message_encoder import StrategyEventEncoder
from domain.event_draft import EventDraft, MarkerAction
from domain.market_structure.marker_drafts import MarkerDrafts
from domain.market_structure.markers import MarkerEvent, MarkerTranslator
from domain.market_structure.market_structure import MarketStructure
from domain.run import Run
from domain.timeframe import Timeframe
from tests.support import ContractSchemas
from tests.unit import test_market_structure_run_sets as run_sets
from tests.unit import test_market_structure_sets as sets
from tests.unit import test_market_structure_warm_up_sets as warm_up_sets
from tests.unit.marker_looks import LOOKS, look_of

SCHEMAS = ContractSchemas()
EVENT_SCHEMA = "strategy-event-message.schema.json"
RUN_ID = uuid.UUID("3fa85f64-5717-4562-b3fc-2c963f66afa6")
INSTRUMENT = "EURUSD"


def _drafts(markers: Iterable[MarkerEvent]) -> list[EventDraft]:
    translator = MarkerDrafts()
    return [translator.draft(marker, INSTRUMENT) for marker in markers]


def _single_timeframe(set_id: str) -> list[EventDraft]:
    versions = sets._load_versions(set_id)
    names = {version.candle.timeframe for version in versions}
    markups = {name: sets._markup(set_id, name) for name in names}
    translators = {name: MarkerTranslator(Timeframe(name)) for name in names}
    markers: list[MarkerEvent] = []
    for version in versions:
        name = version.candle.timeframe
        changes = markups[name].on_version(version.candle, version.minute)
        markers.extend(translators[name].translate(changes, version.minute))
    for name, markup in markups.items():
        markers.extend(translators[name].snapshot(markup.state()))
    return _drafts(markers)


def _storage_set() -> list[EventDraft]:
    markups = {name: sets._markup(sets.STORAGE_SET, name) for name in ("H1", "M5", "M3")}
    structure = MarketStructure(markups["H1"], markups["M5"], markups["M3"])
    markers: list[MarkerEvent] = []
    for version in sets._load_versions(sets.STORAGE_SET):
        markers.extend(structure.on_version(version.candle, version.minute).markers)
    return _drafts(markers)


def _live_set(set_id: str) -> list[EventDraft]:
    run, _ = run_sets._run_set(set_id, "expected.json")
    return _drafts(marker for update in run.structure.updates for marker in update.markers)


def _warm_up_set(scenario: str) -> list[EventDraft]:
    expected = warm_up_sets._load_json(scenario, "expected.json")
    warmed = warm_up_sets.WarmedRun(scenario)
    pending = warmed.warm_up.first_requests(warm_up_sets._minute(expected["analysis_start"]))
    while pending:
        request = pending.pop(0)
        history = warmed.history.get(request.timeframe.value, [])
        answer = [candle for candle in history if request.start <= candle.open_time < request.end]
        pending.extend(warmed.warm_up.on_history(request, answer))
    drafts = warmed.warm_up.finish()
    for _, candle in warm_up_sets._live(scenario):
        drafts.extend(warmed.run.on_version(candle))
    return drafts


def _all_drafts() -> list[EventDraft]:
    drafts: list[EventDraft] = []
    for set_id in sets.SINGLE_TIMEFRAME_SETS:
        drafts.extend(_single_timeframe(set_id))
    drafts.extend(_storage_set())
    for set_id in ("07-recovery", "08-synchronization"):
        drafts.extend(_live_set(set_id))
    for scenario in warm_up_sets.SCENARIOS:
        drafts.extend(_warm_up_set(scenario))
    return drafts


@pytest.fixture(scope="module")
def drafts() -> list[EventDraft]:
    return _all_drafts()


def _kind_and_role(marker_id: str) -> tuple[str, str]:
    _, kind, _, role = marker_id.split(":")
    return kind, role


def test_every_create_has_the_fields_of_its_row_and_no_marker_text(drafts: list[EventDraft]) -> None:
    creates = [draft for draft in drafts if draft.details.marker_action is MarkerAction.CREATE]

    for draft in creates:
        details = draft.details
        look = look_of(str(details.marker_id))
        assert (
            details.marker_symbol,
            details.marker_position,
            details.marker_color,
            details.marker_group,
            details.marker_text,
        ) == (look.symbol, look.position, look.color, look.group, None), details.marker_id

    # no row of the table is left unchecked: levels, liquidity and trends of both directions
    assert {_kind_and_role(str(draft.details.marker_id)) for draft in creates} == set(LOOKS)


def test_an_update_and_a_hide_carry_no_look_so_an_erased_level_keeps_it(drafts: list[EventDraft]) -> None:
    others = [draft for draft in drafts if draft.details.marker_action is not MarkerAction.CREATE]

    for draft in others:
        details = draft.details
        assert (
            details.marker_symbol,
            details.marker_position,
            details.marker_color,
            details.marker_group,
            details.marker_text,
        ) == (None, None, None, None, None), details.marker_id

    assert {draft.details.marker_action for draft in others} == {MarkerAction.UPDATE, MarkerAction.HIDE}


def test_every_marker_event_is_valid_against_the_contract(drafts: list[EventDraft]) -> None:
    run = Run(RUN_ID, "market-structure", INSTRUMENT, "M1", {})
    run.start()
    encoder = StrategyEventEncoder()

    for draft in drafts:
        event = run.assign(draft)
        message = json.loads(encoder.encode(event, event.event_time))
        assert SCHEMAS.errors(EVENT_SCHEMA, message) == [], draft.details.marker_id
