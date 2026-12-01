"""Exact 1-to-1 Python implementation of the MasWa Materi Dasar MQL5 strategy modules."""

import math
from typing import List, Tuple

from .models import (
    Bar,
    BotConfig,
    EntryStyle,
    FiboLevels,
    LotAllocation,
    PriceZone,
    StructureResult,
    SwingPoint,
    SymbolSpec,
    TrendBias,
    ZoneKind,
    ZoneOption,
    ZoneStatus,
)


def compute_atr(bars: List[Bar], period: int = 14) -> float:
    """Compute simple ATR from chronological closed bars (oldest -> newest)."""
    n = len(bars)
    if n < 2:
        return 0.0
    count = min(period, n - 1)
    start = n - count
    total_tr = 0.0
    for i in range(start, n):
        hl = bars[i].high - bars[i].low
        hc = abs(bars[i].high - bars[i - 1].close)
        lc = abs(bars[i].low - bars[i - 1].close)
        total_tr += max(hl, hc, lc)
    return total_tr / count


def extract_swings(bars: List[Bar], lookback: int) -> Tuple[List[SwingPoint], List[SwingPoint]]:
    """Extract Swing Highs and Swing Lows (returned newest-first to match MQL5 timeseries order)."""
    n = len(bars)
    highs: List[SwingPoint] = []
    lows: List[SwingPoint] = []
    if n < (lookback * 2 + 1):
        return highs, lows

    atr = compute_atr(bars, 14)
    base_tol = atr * 0.25 if atr > 0 else 0.0

    for i in range(n - 1 - lookback, lookback - 1, -1):
        is_ph = True
        is_pl = True
        for k in range(1, lookback + 1):
            if bars[i].high < bars[i + k].high or bars[i].high <= bars[i - k].high:
                is_ph = False
            if bars[i].low > bars[i + k].low or bars[i].low >= bars[i - k].low:
                is_pl = False
            if not is_ph and not is_pl:
                break

        if is_ph:
            neighbor_near = (
                abs(bars[i].high - bars[i + 1].high) <= base_tol
                or abs(bars[i].high - bars[i - 1].high) <= base_tol
            )
            highs.append(SwingPoint(i, bars[i].time, bars[i].high, True, neighbor_near))
        if is_pl:
            neighbor_near = (
                abs(bars[i].low - bars[i + 1].low) <= base_tol
                or abs(bars[i].low - bars[i - 1].low) <= base_tol
            )
            lows.append(SwingPoint(i, bars[i].time, bars[i].low, False, neighbor_near))

    return highs, lows


def analyze_market_structure(h1_bars: List[Bar], cfg: BotConfig) -> StructureResult:
    """Modul 5: Classify H1 Market Structure into UPTREND, DOWNTREND, or SIDEWAYS."""
    if len(h1_bars) < cfg.swing_lookback * 2 + 6:
        return StructureResult(TrendBias.SIDEWAYS, valid=False, reason="Bar H1 tidak mencukupi")

    highs, lows = extract_swings(h1_bars, cfg.swing_lookback)
    if len(highs) < 2 or len(lows) < 2:
        return StructureResult(TrendBias.SIDEWAYS, valid=False, reason="Swing High/Low belum cukup (<2)")

    last_h, prev_h = highs[0], highs[1]
    last_l, prev_l = lows[0], lows[1]
    atr = compute_atr(h1_bars, 14)
    struct_span = abs(last_h.price - last_l.price)

    if atr > 0 and struct_span < atr * cfg.min_range_atr_mult:
        return StructureResult(
            TrendBias.SIDEWAYS, last_h, prev_h, last_l, prev_l, True, "Sideways (range terlalu sempit)"
        )

    eq_tol = atr * 0.10 if atr > 0 else 0.0
    is_hh = last_h.price > prev_h.price + eq_tol
    is_hl = last_l.price > prev_l.price + eq_tol
    is_lh = last_h.price < prev_h.price - eq_tol
    is_ll = last_l.price < prev_l.price - eq_tol
    latest_close = h1_bars[-1].close

    if is_hh and is_hl:
        if latest_close < last_l.price:
            return StructureResult(
                TrendBias.SIDEWAYS, last_h, prev_h, last_l, prev_l, True, "Transisi/Sideways (close tembus HL)"
            )
        return StructureResult(
            TrendBias.UPTREND, last_h, prev_h, last_l, prev_l, True, "Uptrend Valid (HH & HL)"
        )
    if is_lh and is_ll:
        if latest_close > last_h.price:
            return StructureResult(
                TrendBias.SIDEWAYS, last_h, prev_h, last_l, prev_l, True, "Transisi/Sideways (close tembus LH)"
            )
        return StructureResult(
            TrendBias.DOWNTREND, last_h, prev_h, last_l, prev_l, True, "Downtrend Valid (LH & LL)"
        )

    return StructureResult(
        TrendBias.SIDEWAYS, last_h, prev_h, last_l, prev_l, True, "Sideways / Konsolidasi (H/L acak)"
    )


def detect_snr_zones_h1(h1_bars: List[Bar], cfg: BotConfig) -> List[PriceZone]:
    """Modul 7: Detect H1 Support & Resistance areas (with SBR/RBS flip)."""
    if len(h1_bars) < 20:
        return []
    atr = compute_atr(h1_bars, 14)
    if atr <= 0:
        return []

    half_pad = atr * cfg.snr_zone_pad_atr
    highs, lows = extract_swings(h1_bars, cfg.swing_lookback)
    pivots = highs + lows
    used = [False] * len(pivots)
    latest_close = h1_bars[-1].close
    zones: List[PriceZone] = []

    for i, p in enumerate(pivots):
        if used[i]:
            continue
        used[i] = True
        z_low = p.price - half_pad
        z_high = p.price + half_pad
        touches = 1
        earliest = p.time

        # Significant move check (within 6 bars after pivot)
        sig_move = False
        end_idx = min(len(h1_bars), p.bar_index + 7)
        for k in range(p.bar_index + 1, end_idx):
            move = (p.price - h1_bars[k].low) if p.is_high else (h1_bars[k].high - p.price)
            if move >= atr * 2.5:
                sig_move = True
                break

        for j in range(i + 1, len(pivots)):
            if used[j]:
                continue
            if z_low <= pivots[j].price <= z_high:
                used[j] = True
                touches += 1
                z_low = min(z_low, pivots[j].price - half_pad * 0.5)
                z_high = max(z_high, pivots[j].price + half_pad * 0.5)
                earliest = min(earliest, pivots[j].time)

        if touches < cfg.snr_min_touches and not sig_move:
            continue

        kind = ZoneKind.SUPPORT if latest_close >= z_high else ZoneKind.RESISTANCE
        is_flip = (p.is_high and kind == ZoneKind.SUPPORT) or ((not p.is_high) and kind == ZoneKind.RESISTANCE)
        tag = ("H1_RBS" if kind == ZoneKind.SUPPORT else "H1_SBR") if is_flip else (
            "H1_SUP" if kind == ZoneKind.SUPPORT else "H1_RES"
        )
        zones.append(
            PriceZone(
                kind=kind,
                status=ZoneStatus.FRESH,
                timeframe="H1",
                created_time=earliest,
                low=z_low,
                high=z_high,
                touches=touches,
                is_swap_zone=is_flip,
                tag=tag,
            )
        )
    return zones


def evaluate_zone_freshness(
    bars: List[Bar],
    zone_idx: int,
    z_low: float,
    z_high: float,
    is_demand: bool,
    exclude_last_bar: bool = False,
) -> ZoneStatus:
    """Modul 10: Check freshness after impulse bar (zone_idx + 2 .. end)."""
    start_idx = zone_idx + 2
    end_idx = len(bars) - (1 if exclude_last_bar else 0)
    if start_idx >= end_idx:
        return ZoneStatus.FRESH

    touched = False
    for i in range(start_idx, end_idx):
        if is_demand and bars[i].close < z_low:
            return ZoneStatus.BROKEN
        if (not is_demand) and bars[i].close > z_high:
            return ZoneStatus.BROKEN
        if bars[i].low <= z_high and bars[i].high >= z_low:
            touched = True
    return ZoneStatus.TOUCHED if touched else ZoneStatus.FRESH


def detect_candle_kecepit_zones(
    bars: List[Bar],
    timeframe: str,
    target_bias: TrendBias,
    cfg: BotConfig,
) -> List[PriceZone]:
    """Modul 10: Detect SND 'Candle Kecepit' zones (newest-first, strictly Fresh or Swap)."""
    if target_bias == TrendBias.SIDEWAYS or len(bars) < 20:
        return []
    atr = compute_atr(bars, 14)
    if atr <= 0:
        return []

    min_impulse = atr * cfg.impulse_body_atr_mult
    is_cons = cfg.entry_style == EntryStyle.CONSERVATIVE_CANDLE
    latest_close = bars[-1].close
    out: List[PriceZone] = []

    # Scan newest-first so most recent fresh zone is prioritized
    for i in range(len(bars) - 3, 1, -1):
        b = bars[i]
        prev_b = bars[i - 1]
        next_b = bars[i + 1]

        is_bull_base = b.close > b.open
        is_bear_base = b.close < b.open
        if not is_bull_base and not is_bear_base:
            continue

        # 1) DEMAND: bearish candle trapped inside bullish impulse
        if (
            is_bear_base
            and prev_b.close > prev_b.open
            and next_b.close > next_b.open
            and (next_b.close - next_b.open) >= min_impulse
            and next_b.close > b.high
        ):
            st = evaluate_zone_freshness(bars, i, b.low, b.high, True, exclude_last_bar=is_cons)
            if target_bias == TrendBias.UPTREND and st == ZoneStatus.FRESH:
                price_ready = (latest_close >= b.low) if is_cons else (latest_close > b.high)
                if price_ready:
                    out.append(
                        PriceZone(ZoneKind.DEMAND, ZoneStatus.FRESH, timeframe, b.time, b.low, b.high, tag=f"SND_DEM_{b.time}")
                    )
            elif target_bias == TrendBias.DOWNTREND and cfg.use_swap_zones and st == ZoneStatus.BROKEN:
                price_ready = (latest_close <= b.high) if is_cons else (latest_close < b.low)
                if price_ready:
                    out.append(
                        PriceZone(
                            ZoneKind.SUPPLY, ZoneStatus.FRESH, timeframe, b.time, b.low, b.high, is_swap_zone=True, tag=f"SWAP_SBR_{b.time}"
                        )
                    )

        # 2) SUPPLY: bullish candle trapped inside bearish impulse
        if (
            is_bull_base
            and prev_b.close < prev_b.open
            and next_b.close < next_b.open
            and (next_b.open - next_b.close) >= min_impulse
            and next_b.close < b.low
        ):
            st = evaluate_zone_freshness(bars, i, b.low, b.high, False, exclude_last_bar=is_cons)
            if target_bias == TrendBias.DOWNTREND and st == ZoneStatus.FRESH:
                price_ready = (latest_close <= b.high) if is_cons else (latest_close < b.low)
                if price_ready:
                    out.append(
                        PriceZone(ZoneKind.SUPPLY, ZoneStatus.FRESH, timeframe, b.time, b.low, b.high, tag=f"SND_SUP_{b.time}")
                    )
            elif target_bias == TrendBias.UPTREND and cfg.use_swap_zones and st == ZoneStatus.BROKEN:
                price_ready = (latest_close >= b.low) if is_cons else (latest_close > b.high)
                if price_ready:
                    out.append(
                        PriceZone(
                            ZoneKind.DEMAND, ZoneStatus.FRESH, timeframe, b.time, b.low, b.high, is_swap_zone=True, tag=f"SWAP_RBS_{b.time}"
                        )
                    )
    return out


def calculate_fibo(st: StructureResult) -> FiboLevels:
    """Modul 9: Exact 5-level Fibo (0, 0.5, 0.618, 0.786, 1) strictly wick-to-wick."""
    if not st.valid or st.bias == TrendBias.SIDEWAYS or st.last_high is None or st.last_low is None:
        return FiboLevels(valid=False, direction=st.bias)

    high_w = st.last_high.price
    low_w = st.last_low.price
    if high_w <= low_w:
        return FiboLevels(valid=False, direction=st.bias)
    diff = high_w - low_w

    if st.bias == TrendBias.UPTREND:
        return FiboLevels(
            valid=True,
            direction=TrendBias.UPTREND,
            lvl000=high_w,
            lvl500=high_w - diff * 0.500,
            lvl618=high_w - diff * 0.618,
            lvl786=high_w - diff * 0.786,
            lvl100=low_w,
        )
    return FiboLevels(
        valid=True,
        direction=TrendBias.DOWNTREND,
        lvl000=low_w,
        lvl500=low_w + diff * 0.500,
        lvl618=low_w + diff * 0.618,
        lvl786=low_w + diff * 0.786,
        lvl100=high_w,
    )


def zone_matches_fibo(zone: PriceZone, fib: FiboLevels, include_050: bool = False) -> bool:
    """Check if PriceZone overlaps Mas Wa's favorite Fibo pocket (0.618 - 0.786)."""
    if not fib.valid:
        return False
    a = fib.lvl500 if include_050 else fib.lvl618
    b = fib.lvl786
    f_low, f_high = min(a, b), max(a, b)
    return zone.high >= f_low and zone.low <= f_high


def is_doji(bar: Bar) -> bool:
    rng = bar.high - bar.low
    return True if rng <= 0 else abs(bar.close - bar.open) <= rng * 0.10


def is_hammer(bar: Bar, min_wick_ratio: float = 2.0) -> bool:
    rng = bar.high - bar.low
    if rng <= 0:
        return False
    body = abs(bar.close - bar.open)
    body_top = max(bar.open, bar.close)
    body_bot = min(bar.open, bar.close)
    lower_w = body_bot - bar.low
    upper_w = bar.high - body_top
    eff_body = max(body, rng * 0.08)
    return (bar.close >= bar.open) and (lower_w >= eff_body * min_wick_ratio) and (lower_w >= rng * 0.55) and (upper_w <= rng * 0.25)


def is_shooting_star(bar: Bar, min_wick_ratio: float = 2.0) -> bool:
    rng = bar.high - bar.low
    if rng <= 0:
        return False
    body = abs(bar.close - bar.open)
    body_top = max(bar.open, bar.close)
    body_bot = min(bar.open, bar.close)
    lower_w = body_bot - bar.low
    upper_w = bar.high - body_top
    eff_body = max(body, rng * 0.08)
    return (bar.close <= bar.open) and (upper_w >= eff_body * min_wick_ratio) and (upper_w >= rng * 0.55) and (lower_w <= rng * 0.25)


def floor_lot_to_step(raw_lot: float, spec: SymbolSpec) -> float:
    if raw_lot < spec.min_lot:
        return 0.0
    floored = math.floor((raw_lot + 1e-12) / spec.lot_step) * spec.lot_step
    if floored < spec.min_lot:
        return 0.0
    floored = min(floored, spec.max_lot)
    return round(floored, 3)


def allocate_position_lots(
    equity: float,
    sl_distance_price: float,
    spec: SymbolSpec,
    cfg: BotConfig,
    want_split_two: bool,
) -> LotAllocation:
    """Modul 4 & 8: Exact lot sizing based on Equity & tick value with hard 5% cap & Split-2 division."""
    capped_risk = min(max(0.0, cfg.risk_percent), cfg.max_risk_hard_cap)
    if equity <= 0 or capped_risk <= 0 or sl_distance_price <= 0:
        return LotAllocation(False, message="Equity/Risk/SL tidak valid")

    risk_money = equity * (capped_risk / 100.0)
    loss_per_lot = (sl_distance_price / spec.tick_size) * spec.tick_value
    if loss_per_lot <= 0:
        return LotAllocation(False, message="Tick value tidak valid")

    raw_lot = risk_money / loss_per_lot
    total_lot = floor_lot_to_step(raw_lot, spec)
    if cfg.max_lot_hard_cap > 0 and total_lot > cfg.max_lot_hard_cap:
        total_lot = floor_lot_to_step(cfg.max_lot_hard_cap, spec)
    if total_lot < spec.min_lot:
        return LotAllocation(
            False,
            message=f"Lot {raw_lot:.4f} < min {spec.min_lot:.2f} (tambah equity, naikkan risk <=5%, atau Akun Cent)",
        )

    if not want_split_two:
        return LotAllocation(
            True, total_lot=total_lot, leg1_lot=total_lot, estimated_risk_money=total_lot * loss_per_lot, message="OK Single"
        )

    half_lot = floor_lot_to_step(total_lot / 2.0, spec)
    if half_lot >= spec.min_lot:
        tot = round(half_lot * 2.0, 3)
        return LotAllocation(
            True, total_lot=tot, leg1_lot=half_lot, leg2_lot=half_lot, estimated_risk_money=tot * loss_per_lot, message="OK Split 2"
        )

    if cfg.fallback_single_lot:
        return LotAllocation(
            True,
            total_lot=total_lot,
            leg1_lot=total_lot,
            used_single_fallback=True,
            estimated_risk_money=total_lot * loss_per_lot,
            message="Fallback Mid-Zone Single",
        )
    return LotAllocation(False, message="Lot terlalu kecil untuk dibagi 2")


def compute_zone_order_levels(
    zone: PriceZone,
    snr_zones: List[PriceZone],
    is_buy: bool,
    spec: SymbolSpec,
    cfg: BotConfig,
) -> Tuple[float, float, float, float, float]:
    """Compute (entry_near, entry_far, entry_mid, sl_price, tp_price) ensuring SL>=minSL & StopsLevel & RR>=minRR."""
    min_sl_dist = max(cfg.min_sl_points, spec.stops_level_points + 10) * spec.point
    buf_dist = (cfg.sl_buffer_points + spec.spread_points) * spec.point
    entry_mid = round((zone.low + zone.high) / 2.0, spec.digits)

    if is_buy:
        entry_near = round(zone.high, spec.digits)
        entry_far = round(zone.low, spec.digits)
        ref = entry_far if cfg.zone_option == ZoneOption.OPT3_FAR_EDGE else (
            entry_mid if cfg.zone_option == ZoneOption.OPT4_MID_ZONE else entry_near
        )
        sl = round(min(zone.low - buf_dist, ref - min_sl_dist), spec.digits)
        sl_dist = abs(ref - sl)
        min_tp = ref + sl_dist * cfg.min_rr
        tp = round(min_tp, spec.digits)
        if cfg.target_opposite_snr:
            cands = [z.low for z in snr_zones if z.kind == ZoneKind.RESISTANCE and z.low > min_tp]
            if cands:
                tp = round(min(cands), spec.digits)
    else:
        entry_near = round(zone.low, spec.digits)
        entry_far = round(zone.high, spec.digits)
        ref = entry_far if cfg.zone_option == ZoneOption.OPT3_FAR_EDGE else (
            entry_mid if cfg.zone_option == ZoneOption.OPT4_MID_ZONE else entry_near
        )
        sl = round(max(zone.high + buf_dist, ref + min_sl_dist), spec.digits)
        sl_dist = abs(sl - ref)
        min_tp = ref - sl_dist * cfg.min_rr
        tp = round(min_tp, spec.digits)
        if cfg.target_opposite_snr:
            cands = [z.high for z in snr_zones if z.kind == ZoneKind.SUPPORT and z.high < min_tp]
            if cands:
                tp = round(max(cands), spec.digits)

    return entry_near, entry_far, entry_mid, sl, tp
