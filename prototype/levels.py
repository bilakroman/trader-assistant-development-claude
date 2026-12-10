from dataclasses import dataclass, field


@dataclass
class Extremum:
    kind: str                 # "HIGH" или "LOW"
    candle_time: int
    price: float
    absorbed: list = field(default_factory=list)  # старые уровни, стёртые движением к этому экстремуму
    erased_at: int = None     # время свечи, когда этот уровень стёрли (None — ещё жив)

    @property
    def erased_old_levels(self):
        return len(self.absorbed) > 0


class LiquidityMarker:
    """Внешняя и внутренняя ликвидность для одного таймфрейма.

    Внешняя ликвидность — крайняя цена текущего тренда. Она двигается вместе с ценой,
    пока цена обновляет экстремум тренда, и стоит на месте во время отката.
    Кандидат во внутреннюю ликвидность появляется, когда откат стирает уровень
    против тренда (в нисходящем тренде — максимум). Дальше он тянется за откатом
    и стоит на месте, когда цена разворачивается обратно.
    Когда цена касается внешней ликвидности, кандидат становится внутренней ликвидностью.
    """

    def __init__(self):
        self.trend = None                # "DOWN" или "UP"; None — тренд ещё не определён
        self.external = None             # Extremum, движется с ценой
        self.internal_candidate = None   # Extremum, кандидат во внутреннюю
        self.internal = None             # Extremum, текущая внутренняя ликвидность
        self.confirmed_internals = []    # запомненные уровни внутренней ликвидности
        self.confirmed_externals = []    # запомненные уровни внешней ликвидности:
                                         # только те, касание которых зафиксировало внутреннюю
        self.events = []                 # события для журнала

    def on_price(self, price, candle_time, erased_levels):
        if self.trend is None:
            self._detect_first_trend(price, candle_time, erased_levels)
            return

        down = self.trend == "DOWN"
        trend_kind = "LOW" if down else "HIGH"
        counter_kind = "HIGH" if down else "LOW"

        # 1. Цена зашла за внутреннюю ликвидность — смена тренда.
        #    Касание ровно в цену уровня тренд не разворачивает.
        if self.internal and self._is_strictly_beyond(price, self.internal.price, counter_kind):
            self._flip_trend(price, candle_time)
            return

        # 2. Цена дошла до внешней ликвидности
        if self._is_beyond(price, self.external.price, trend_kind):
            if self.internal_candidate:
                self.internal = self.internal_candidate
                self.confirmed_internals.append(self.internal)
                # запоминаем внешнюю ликвидность, касание которой зафиксировало внутреннюю
                self.confirmed_externals.append(self.external)
                self.events.append(("EXTERNAL_REMEMBERED", self.external))
                self.internal_candidate = None
                self.events.append(("INTERNAL_CONFIRMED", self.internal))
            self.external = Extremum(trend_kind, candle_time, price)

        # 3. Кандидат во внутреннюю ликвидность
        if self.internal_candidate:
            if self._is_beyond(price, self.internal_candidate.price, counter_kind):
                self.internal_candidate = Extremum(counter_kind, candle_time, price)
        elif any(level.kind == counter_kind for level in erased_levels):
            self.internal_candidate = Extremum(counter_kind, candle_time, price)
            self.events.append(("CANDIDATE_CREATED", self.internal_candidate))

    def _detect_first_trend(self, price, candle_time, erased_levels):
        # первый стёртый уровень задаёт направление
        for level in erased_levels:
            self.trend = "DOWN" if level.kind == "LOW" else "UP"
            self.external = Extremum(level.kind, candle_time, price)
            self.events.append(("TREND_STARTED", self.external))
            return

    def _flip_trend(self, price, candle_time):
        # Допущение: экстремум старого тренда становится внутренней ликвидностью нового,
        # а внешняя начинает двигаться с ценой в новую сторону.
        old_external = self.external
        self.trend = "UP" if self.trend == "DOWN" else "DOWN"
        self.internal = old_external
        self.confirmed_internals.append(old_external)
        self.internal_candidate = None
        self.external = Extremum("HIGH" if self.trend == "UP" else "LOW", candle_time, price)
        self.events.append(("TREND_FLIPPED", self.external))

    @staticmethod
    def _is_strictly_beyond(price, level_price, kind):
        # цена зашла за уровень, а не просто коснулась его
        return price > level_price if kind == "HIGH" else price < level_price

    @staticmethod
    def _is_beyond(price, level_price, kind):
        # дошла ли цена до уровня (касание) с его стороны
        return price >= level_price if kind == "HIGH" else price <= level_price


class LevelTracker:
    """Непоглощённые уровни одного таймфрейма."""

    def __init__(self, timeframe, reversal_threshold):
        self.timeframe = timeframe
        self.reversal_threshold = reversal_threshold

        self.unbroken_highs = []   # последний элемент — ближайший сверху
        self.unbroken_lows = []    # последний элемент — ближайший снизу
        self.history = []          # все зафиксированные экстремумы, включая стёртые

        self.search_direction = "UP"
        self.current_extremum = None

        # уровни, стёртые текущим движением, но ещё не привязанные к экстремуму
        self.highs_absorbed_by_up_move = []
        self.lows_absorbed_by_down_move = []

        self.liquidity = LiquidityMarker()

        self.candle_time = None
        self.seen_high = None
        self.seen_low = None

    # ---------- вход: событие открытия или обновления свечи ----------

    def on_candle_update(self, candle_time, high, low, close):
        if candle_time != self.candle_time:
            self.candle_time = candle_time
            self.seen_high = None
            self.seen_low = None

        for price in self._new_price_points(high, low, close):
            self._on_price(price)

    def _new_price_points(self, high, low, close):
        has_new_high = self.seen_high is None or high > self.seen_high
        has_new_low = self.seen_low is None or low < self.seen_low

        if has_new_high:
            self.seen_high = high
        if has_new_low:
            self.seen_low = low

        points = []
        if has_new_high:
            points.append(high)
        if has_new_low:
            points.append(low)

        if len(points) == 2:
            points.sort(key=lambda price: abs(price - close), reverse=True)
        return points

    # ---------- обработка одной цены ----------

    def _on_price(self, price):
        erased_levels = self._erase_touched_levels(price)
        self._track_current_extremum(price)
        self.liquidity.on_price(price, self.candle_time, erased_levels)

    def _erase_touched_levels(self, price):
        erased_levels = []
        while self.unbroken_highs and price >= self.unbroken_highs[-1].price:
            level = self.unbroken_highs.pop()
            level.erased_at = self.candle_time
            self.highs_absorbed_by_up_move.append(level)
            erased_levels.append(level)
        while self.unbroken_lows and price <= self.unbroken_lows[-1].price:
            level = self.unbroken_lows.pop()
            level.erased_at = self.candle_time
            self.lows_absorbed_by_down_move.append(level)
            erased_levels.append(level)
        return erased_levels

    def _track_current_extremum(self, price):
        if self.current_extremum is None:
            self.current_extremum = Extremum("HIGH", self.candle_time, price)
            return

        if self.search_direction == "UP":
            if price >= self.current_extremum.price:
                self.current_extremum.candle_time = self.candle_time
                self.current_extremum.price = price
            elif self.current_extremum.price - price >= self.reversal_threshold:
                self._fix_current_extremum(self.unbroken_highs,
                                           self.highs_absorbed_by_up_move)
                self.highs_absorbed_by_up_move = []
                self.search_direction = "DOWN"
                self.current_extremum = Extremum("LOW", self.candle_time, price)
        else:
            if price <= self.current_extremum.price:
                self.current_extremum.candle_time = self.candle_time
                self.current_extremum.price = price
            elif price - self.current_extremum.price >= self.reversal_threshold:
                self._fix_current_extremum(self.unbroken_lows,
                                           self.lows_absorbed_by_down_move)
                self.lows_absorbed_by_down_move = []
                self.search_direction = "UP"
                self.current_extremum = Extremum("HIGH", self.candle_time, price)

    def _fix_current_extremum(self, stack, absorbed_levels):
        extremum = self.current_extremum
        extremum.absorbed = absorbed_levels
        stack.append(extremum)
        self.history.append(extremum)

    # ---------- выход ----------

    def set_reversal_threshold(self, value):
        self.reversal_threshold = value

    def nearest_high(self):
        return self.unbroken_highs[-1] if self.unbroken_highs else None

    def nearest_low(self):
        return self.unbroken_lows[-1] if self.unbroken_lows else None

    def current_move_absorbed(self):
        """Что уже стёрло текущее, ещё не завершённое движение."""
        if self.search_direction == "UP":
            return self.highs_absorbed_by_up_move
        return self.lows_absorbed_by_down_move


class MultiTimeframeLevels:
    def __init__(self, thresholds_by_timeframe):
        # например: {"M15": 0.0010, "H1": 0.0025, "H4": 0.0060}
        self.trackers = {
            timeframe: LevelTracker(timeframe, threshold)
            for timeframe, threshold in thresholds_by_timeframe.items()
        }

    def on_candle_update(self, timeframe, candle_time, high, low, close):
        self.trackers[timeframe].on_candle_update(candle_time, high, low, close)

    def nearest_levels(self):
        return {
            timeframe: (tracker.nearest_low(), tracker.nearest_high())
            for timeframe, tracker in self.trackers.items()
        }
