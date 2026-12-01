"""Multi-timeframe (H1 + M15) backtester mirroring MasWa_MateriDasar_EA.mq5 execution."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Set

from .strategy.engine import (
    allocate_position_lots,
    analyze_market_structure,
    calculate_fibo,
    compute_zone_order_levels,
    detect_candle_kecepit_zones,
    detect_snr_zones_h1,
    is_hammer,
    is_shooting_star,
    zone_matches_fibo,
)
from .strategy.models import (
    Bar,
    BotConfig,
    EntryStyle,
    OpenPosition,
    PendingOrder,
    SymbolSpec,
    TradeRecord,
    TrendBias,
    ZoneOption,
)


@dataclass
class BacktestReport:
    initial_balance: float
    final_balance: float
    net_profit: float
    return_pct: float
    total_trades: int
    wins: int
    losses: int
    winrate_pct: float
    profit_factor: float
    max_drawdown_pct: float
    sideways_blocked_bars: int
    canceled_first_touch: int
    canceled_dikentutin: int
    daily_guard_hits: int
    trades: List[TradeRecord] = field(default_factory=list)


class MasWaBacktester:
    def __init__(self, spec: SymbolSpec, cfg: BotConfig, initial_balance: float = 1000.0):
        self.spec = spec
        self.cfg = cfg
        self.initial_balance = initial_balance

    def _day_key(self, ts: int) -> str:
        return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")

    def _calc_pnl(self, is_buy: bool, entry: float, exit_p: float, lot: float) -> float:
        diff = (exit_p - entry) if is_buy else (entry - exit_p)
        return (diff / self.spec.tick_size) * self.spec.tick_value * lot

    def _current_equity(self, balance: float, positions: List[OpenPosition], bar: Bar) -> float:
        spread = self.spec.spread_points * self.spec.point
        flt = 0.0
        for p in positions:
            mark = bar.close if p.is_buy else (bar.close + spread)
            flt += self._calc_pnl(p.is_buy, p.entry_price, mark, p.lot)
        return balance + flt

    def run(self, h1_bars: List[Bar], m15_bars: List[Bar]) -> BacktestReport:
        balance = self.initial_balance
        peak_equity = balance
        max_dd_pct = 0.0
        next_id = 1

        pending: List[PendingOrder] = []
        positions: List[OpenPosition] = []
        trades: List[TradeRecord] = []
        used_zones: Set[str] = set()

        daily_pnl: Dict[str, float] = {}
        daily_sl: Dict[str, int] = {}

        sideways_blocked = 0
        canceled_first_touch = 0
        canceled_dikentutin = 0
        daily_guard_hits = 0

        spread = self.spec.spread_points * self.spec.point
        h1_ptr = 0

        for idx in range(25, len(m15_bars)):
            bar = m15_bars[idx]
            day = self._day_key(bar.time)
            daily_pnl.setdefault(day, 0.0)
            daily_sl.setdefault(day, 0)

            while h1_ptr + 1 < len(h1_bars) and h1_bars[h1_ptr + 1].time <= bar.time:
                h1_ptr += 1

            # 1) Check open positions for SL/TP (conservative: check SL first if both hit in same bar)
            remaining_pos: List[OpenPosition] = []
            for pos in positions:
                bid_low, bid_high = bar.low, bar.high
                ask_low, ask_high = bar.low + spread, bar.high + spread
                closed = False
                if pos.is_buy:
                    if bid_low <= pos.sl:
                        pnl = self._calc_pnl(True, pos.entry_price, pos.sl, pos.lot)
                        balance += pnl
                        daily_pnl[day] += pnl
                        daily_sl[day] += 1
                        trades.append(TradeRecord(pos.pos_id, pos.zone_id, pos.leg, True, pos.entry_price, pos.sl, pos.sl, pos.tp, pos.lot, pnl, "SL", pos.open_time, bar.time))
                        closed = True
                    elif bid_high >= pos.tp:
                        pnl = self._calc_pnl(True, pos.entry_price, pos.tp, pos.lot)
                        balance += pnl
                        daily_pnl[day] += pnl
                        trades.append(TradeRecord(pos.pos_id, pos.zone_id, pos.leg, True, pos.entry_price, pos.tp, pos.sl, pos.tp, pos.lot, pnl, "TP", pos.open_time, bar.time))
                        closed = True
                else:
                    if ask_high >= pos.sl:
                        pnl = self._calc_pnl(False, pos.entry_price, pos.sl, pos.lot)
                        balance += pnl
                        daily_pnl[day] += pnl
                        daily_sl[day] += 1
                        trades.append(TradeRecord(pos.pos_id, pos.zone_id, pos.leg, False, pos.entry_price, pos.sl, pos.sl, pos.tp, pos.lot, pnl, "SL", pos.open_time, bar.time))
                        closed = True
                    elif ask_low <= pos.tp:
                        pnl = self._calc_pnl(False, pos.entry_price, pos.tp, pos.lot)
                        balance += pnl
                        daily_pnl[day] += pnl
                        trades.append(TradeRecord(pos.pos_id, pos.zone_id, pos.leg, False, pos.entry_price, pos.tp, pos.sl, pos.tp, pos.lot, pnl, "TP", pos.open_time, bar.time))
                        closed = True

                if not closed:
                    remaining_pos.append(pos)
            positions = remaining_pos

            # 2) Trigger pending orders (Buy Limit triggers on Ask <= price; Sell Limit triggers on Bid >= price)
            #    and run Modul 8 auto-cancel rules (First Touch & Dikentutin 30-40 pips)
            still_pending: List[PendingOrder] = []
            for po in pending:
                triggered = (bar.low + spread <= po.price) if po.is_buy else (bar.high >= po.price)
                if triggered:
                    positions.append(OpenPosition(po.order_id, po.zone_id, po.leg, po.is_buy, po.price, po.sl, po.tp, po.lot, bar.time))
                    continue

                # Closest distance during this bar
                dist_pts_low = ((bar.low + spread) - po.zone_near_edge) / self.spec.point if po.is_buy else (po.zone_near_edge - bar.high) / self.spec.point
                dist_pts_close = ((bar.close + spread) - po.zone_near_edge) / self.spec.point if po.is_buy else (po.zone_near_edge - bar.close) / self.spec.point

                if dist_pts_low < po.closest_dist_pts:
                    po.closest_dist_pts = dist_pts_low

                # Rule A: First Touch cancel Leg 2
                if po.leg == 2:
                    leg1_active = any(p.zone_id == po.zone_id and p.leg == 1 for p in positions)
                    if leg1_active and dist_pts_close >= self.cfg.first_touch_away_points:
                        canceled_first_touch += 1
                        continue

                # Rule B: "Dikentutin" cancel (approached within near_zone_points without trigger, then moved away >= 35 pips)
                if 0 < dist_pts_low <= self.cfg.near_zone_points:
                    po.approached_near = True
                if po.approached_near and dist_pts_close >= self.cfg.dikentutin_points:
                    canceled_dikentutin += 1
                    continue

                still_pending.append(po)
            pending = still_pending

            # Track equity & max drawdown
            eq = self._current_equity(balance, positions, bar)
            if eq > peak_equity:
                peak_equity = eq
            dd_pct = ((peak_equity - eq) / peak_equity * 100.0) if peak_equity > 0 else 0.0
            if dd_pct > max_dd_pct:
                max_dd_pct = dd_pct

            # 3) Guardrails before scanning new setups
            if self.cfg.max_spread_points > 0 and self.spec.spread_points > self.cfg.max_spread_points:
                continue
            if self.cfg.daily_max_loss_pct > 0 and daily_pnl[day] <= -(balance * self.cfg.daily_max_loss_pct / 100.0):
                daily_guard_hits += 1
                continue
            if self.cfg.daily_max_sl_count > 0 and daily_sl[day] >= self.cfg.daily_max_sl_count:
                daily_guard_hits += 1
                continue
            if len(positions) >= self.cfg.max_open_positions or len(pending) >= self.cfg.max_pending_orders:
                continue

            # 4) Top-Down H1 Structure + SNR
            h1_slice = h1_bars[: h1_ptr + 1]
            st = analyze_market_structure(h1_slice, self.cfg)
            if not st.valid or st.bias == TrendBias.SIDEWAYS:
                sideways_blocked += 1
                continue

            snr_zones = detect_snr_zones_h1(h1_slice, self.cfg)
            fib = calculate_fibo(st)

            # 5) M15 SND Candle Kecepit (Fresh)
            m15_slice = m15_bars[max(0, idx - 120) : idx + 1]
            snd_zones = detect_candle_kecepit_zones(m15_slice, "M15", st.bias, self.cfg)
            is_buy = st.bias == TrendBias.UPTREND

            for z in snd_zones:
                if z.tag in used_zones:
                    continue
                if self.cfg.use_fibo_filter and not zone_matches_fibo(z, fib, self.cfg.fibo_include_050):
                    continue

                entry_near, entry_far, entry_mid, sl, tp = compute_zone_order_levels(z, snr_zones, is_buy, self.spec, self.cfg)

                if self.cfg.entry_style == EntryStyle.LIMIT_REVERSAL:
                    ask_now = bar.close + spread
                    bid_now = bar.close
                    if is_buy and entry_near >= ask_now:
                        continue
                    if (not is_buy) and entry_near <= bid_now:
                        continue

                    want_split = self.cfg.zone_option == ZoneOption.OPT1_SPLIT_2
                    ref = entry_far if self.cfg.zone_option == ZoneOption.OPT3_FAR_EDGE else (
                        entry_mid if self.cfg.zone_option == ZoneOption.OPT4_MID_ZONE else entry_near
                    )
                    alloc = allocate_position_lots(eq, abs(ref - sl), self.spec, self.cfg, want_split)
                    if not alloc.valid:
                        continue

                    used_zones.add(z.tag)
                    if want_split and not alloc.used_single_fallback and alloc.leg2_lot > 0:
                        pending.append(PendingOrder(next_id, z.tag, 1, is_buy, entry_near, sl, tp, alloc.leg1_lot, entry_near, entry_far, bar.time))
                        next_id += 1
                        pending.append(PendingOrder(next_id, z.tag, 2, is_buy, entry_far, sl, tp, alloc.leg2_lot, entry_near, entry_far, bar.time))
                        next_id += 1
                    else:
                        px = entry_mid if alloc.used_single_fallback else (
                            entry_near if self.cfg.zone_option == ZoneOption.OPT2_FIRST_EDGE else (
                                entry_far if self.cfg.zone_option == ZoneOption.OPT3_FAR_EDGE else entry_mid
                            )
                        )
                        pending.append(PendingOrder(next_id, z.tag, 0, is_buy, px, sl, tp, alloc.leg1_lot, entry_near, entry_far, bar.time))
                        next_id += 1
                    break
                else:
                    # Conservative candle close inside zone
                    touched = bar.low <= z.high and bar.high >= z.low
                    ok_candle = is_hammer(bar, self.cfg.min_wick_to_body_ratio) if is_buy else is_shooting_star(bar, self.cfg.min_wick_to_body_ratio)
                    if touched and ok_candle:
                        exec_px = (bar.close + spread) if is_buy else bar.close
                        sl_dist = abs(exec_px - sl)
                        min_tp = (exec_px + sl_dist * self.cfg.min_rr) if is_buy else (exec_px - sl_dist * self.cfg.min_rr)
                        tp_use = max(tp, min_tp) if is_buy else min(tp, min_tp)
                        alloc = allocate_position_lots(eq, sl_dist, self.spec, self.cfg, False)
                        if alloc.valid:
                            used_zones.add(z.tag)
                            positions.append(OpenPosition(next_id, z.tag, 0, is_buy, exec_px, sl, round(tp_use, self.spec.digits), alloc.leg1_lot, bar.time))
                            next_id += 1
                            break

        # Close remaining positions at last bar close for clean reporting
        last_bar = m15_bars[-1]
        for pos in positions:
            exit_p = last_bar.close if pos.is_buy else (last_bar.close + spread)
            pnl = self._calc_pnl(pos.is_buy, pos.entry_price, exit_p, pos.lot)
            balance += pnl
            trades.append(TradeRecord(pos.pos_id, pos.zone_id, pos.leg, pos.is_buy, pos.entry_price, exit_p, pos.sl, pos.tp, pos.lot, pnl, "EOD", pos.open_time, last_bar.time))

        wins = sum(1 for t in trades if t.pnl_money > 0)
        losses = sum(1 for t in trades if t.pnl_money < 0)
        gross_win = sum(t.pnl_money for t in trades if t.pnl_money > 0)
        gross_loss = abs(sum(t.pnl_money for t in trades if t.pnl_money < 0))
        pf = (gross_win / gross_loss) if gross_loss > 0 else (99.9 if gross_win > 0 else 0.0)
        net = balance - self.initial_balance

        return BacktestReport(
            initial_balance=self.initial_balance,
            final_balance=round(balance, 2),
            net_profit=round(net, 2),
            return_pct=round((net / self.initial_balance) * 100.0, 2),
            total_trades=len(trades),
            wins=wins,
            losses=losses,
            winrate_pct=round((wins / len(trades) * 100.0) if trades else 0.0, 2),
            profit_factor=round(pf, 2),
            max_drawdown_pct=round(max_dd_pct, 2),
            sideways_blocked_bars=sideways_blocked,
            canceled_first_touch=canceled_first_touch,
            canceled_dikentutin=canceled_dikentutin,
            daily_guard_hits=daily_guard_hits,
            trades=trades,
        )
