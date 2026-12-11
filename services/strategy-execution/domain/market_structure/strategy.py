"""The strategy `market-structure`: the market structure module on H1, M5 and M3 (MS-4)."""

from __future__ import annotations

from domain.candle import Candle
from domain.candle_delivery import CandleDelivery
from domain.event_draft import EventDraft
from domain.market_structure.marker_drafts import MarkerDrafts
from domain.market_structure.market_structure import MarketStructure
from domain.market_structure.minute_tape import MinuteTape
from domain.market_structure.run_settings import RunSettings
from domain.market_structure.structure_run import StructureRun
from domain.market_structure.structure_warm_up import StructureWarmUp
from domain.market_structure.threshold import AtrThreshold
from domain.market_structure.timeframe_markup import TimeframeMarkup
from domain.market_structure.timeframe_versions import TimeframeVersions
from domain.market_structure.version_builder import VersionBuilder
from domain.strategy import Strategy
from domain.strategy_context import StrategyContext
from domain.time_range_warm_up import TimeRangeWarmUp
from domain.timeframe import Timeframe

STRATEGY_ID = "market-structure"
MARKED_TIMEFRAMES = (Timeframe.H1, Timeframe.M5, Timeframe.M3)
CONTEXT_DEPTH = 1


class MarketStructureStrategy(Strategy):
    """Main timeframe M1 (the clock, not marked), extra M3, M5, H1; every version (MS-4, MS-30).

    A new instance is a new warm-up (MS-25): the run creates the strategy for each run.
    """

    def __init__(self, settings: RunSettings) -> None:
        """Build the module from the settings (MS-21, MS-33, MS-35)."""
        super().__init__(
            STRATEGY_ID,
            Timeframe.M1,
            (Timeframe.M3, Timeframe.M5, Timeframe.H1),
            {timeframe: CONTEXT_DEPTH for timeframe in (Timeframe.M1, *MARKED_TIMEFRAMES)},
            CandleDelivery.EVERY_VERSION,
        )
        markups = {
            timeframe: TimeframeMarkup(timeframe, AtrThreshold(settings.atr(timeframe)))
            for timeframe in MARKED_TIMEFRAMES
        }
        structure = MarketStructure(markups[Timeframe.H1], markups[Timeframe.M5], markups[Timeframe.M3])
        tape = MinuteTape()
        builder = VersionBuilder()
        versions = tuple(
            TimeframeVersions(timeframe, tape, builder, settings.late_versions)
            for timeframe in MARKED_TIMEFRAMES
        )
        drafts = MarkerDrafts()
        self._warm_up = StructureWarmUp(structure, versions, tape, builder, drafts)
        self._run = StructureRun(structure, versions, tape, settings.deadline, drafts)

    def time_range_warm_up(self) -> TimeRangeWarmUp:
        """Return the warm-up by time (MS-24)."""
        return self._warm_up

    def live_supervision(self) -> StructureRun:
        """Return the live run: deadlines and history reads (MS-32 .. MS-34)."""
        return self._run

    def on_candle(self, candle: Candle, context: StrategyContext) -> list[EventDraft]:
        """Take one live version of M1, M3, M5 or H1; return the drafts released (MS-31)."""
        return self._run.on_version(candle)
