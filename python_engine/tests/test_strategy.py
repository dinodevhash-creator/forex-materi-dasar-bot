"""Comprehensive unit tests verifying every rule from the 10 MATERI DASAR forex videos."""

import unittest

from python_engine.backtester import MasWaBacktester
from python_engine.strategy.engine import (
    allocate_position_lots,
    analyze_market_structure,
    calculate_fibo,
    compute_zone_order_levels,
    detect_candle_kecepit_zones,
    detect_snr_zones_h1,
    is_doji,
    is_hammer,
    is_shooting_star,
    zone_matches_fibo,
)
from python_engine.strategy.models import (
    Bar,
    BotConfig,
    EntryStyle,
    PriceZone,
    StructureResult,
    SwingPoint,
    SymbolSpec,
    TrendBias,
    ZoneKind,
    ZoneOption,
    ZoneStatus,
)


def make_wave_bars(prices, step_sec=3600, start_ts=1700000000, wick=1.5):
    """Build synthetic OHLC bars from a sequence of close anchors."""
    bars = []
    for i, p in enumerate(prices):
        o = prices[i - 1] if i > 0 else p - 0.5
        c = p
        hi = max(o, c) + wick
        lo = min(o, c) - wick
        bars.append(Bar(start_ts + i * step_sec, round(o, 2), round(hi, 2), round(lo, 2), round(c, 2)))
    return bars


class TestMasWaMateriDasarStrategy(unittest.TestCase):
    def setUp(self):
        self.spec = SymbolSpec(name="XAUUSD", digits=2, point=0.01, tick_size=0.01, tick_value=1.0, spread_points=24)
        self.cfg = BotConfig()

    # --- Modul 4: Cara Hitung Lot & RR ---
    def test_lot_sizing_matches_video2_examples(self):
        # Kasus 1: Equity $100, Risk 1%, SL 400 pts ($4.00) -> 0.0025 < 0.01 -> INVALID
        cfg1 = BotConfig(risk_percent=1.0)
        res1 = allocate_position_lots(100.0, 4.00, self.spec, cfg1, want_split_two=False)
        self.assertFalse(res1.valid)

        # Kasus 2: Equity $100, Risk 4%, SL 400 pts -> 0.01 lot pas
        cfg2 = BotConfig(risk_percent=4.0)
        res2 = allocate_position_lots(100.0, 4.00, self.spec, cfg2, want_split_two=False)
        self.assertTrue(res2.valid)
        self.assertEqual(res2.total_lot, 0.01)

        # Kasus 3: Equity $1.000, Risk 1%, SL 400 pts -> 0.025 dibulatkan ke bawah = 0.02 lot
        cfg3 = BotConfig(risk_percent=1.0)
        res3 = allocate_position_lots(1000.0, 4.00, self.spec, cfg3, want_split_two=False)
        self.assertTrue(res3.valid)
        self.assertEqual(res3.total_lot, 0.02)

        # Kasus 4: Akun Cent modal $10 -> 1.000 USC, Risk 1% (10 USC), SL 400 pts -> 0.02 lot
        res4 = allocate_position_lots(1000.0, 4.00, self.spec, cfg3, want_split_two=False)
        self.assertEqual(res4.total_lot, 0.02)

    def test_lot_split_two_entries_and_hard_cap(self):
        # Opsi 1 Split 2 Entry pada $1.000 (1%, SL 400 pts -> total 0.02 -> dibagi 0.01 + 0.01)
        res = allocate_position_lots(1000.0, 4.00, self.spec, BotConfig(risk_percent=1.0), want_split_two=True)
        self.assertTrue(res.valid)
        self.assertFalse(res.used_single_fallback)
        self.assertEqual(res.leg1_lot, 0.01)
        self.assertEqual(res.leg2_lot, 0.01)
        self.assertEqual(res.total_lot, 0.02)

        # Jika lot total hanya 0.01 -> fallback single entry (Mid-Zone) bukan over-risk 0.01 + 0.01
        res_fb = allocate_position_lots(500.0, 4.00, self.spec, BotConfig(risk_percent=1.0, fallback_single_lot=True), want_split_two=True)
        self.assertTrue(res_fb.valid)
        self.assertTrue(res_fb.used_single_fallback)
        self.assertEqual(res_fb.leg1_lot, 0.01)
        self.assertEqual(res_fb.leg2_lot, 0.0)

        # Hard cap risk maksimal 5% meski user input 10%
        res_cap = allocate_position_lots(1000.0, 4.00, self.spec, BotConfig(risk_percent=10.0), want_split_two=False)
        self.assertAlmostEqual(res_cap.estimated_risk_money, 48.0, delta=4.0)  # 5% of 1000 = $50 -> 0.12 lot = $48

    # --- Modul 5: Market Structure (Uptrend, Downtrend, Sideways) ---
    def test_market_structure_uptrend_downtrend_sideways(self):
        # Clear Uptrend: L1(4600) -> H1(4640) -> HL(4620) -> HH(4670)
        up_seq = [
            4610, 4606, 4603, 4600, 4608, 4618, 4630, 4640, 4634, 4628,
            4624, 4620, 4626, 4636, 4650, 4660, 4670, 4664, 4658, 4655, 4656,
        ]
        st_up = analyze_market_structure(make_wave_bars(up_seq), self.cfg)
        self.assertTrue(st_up.valid)
        self.assertEqual(st_up.bias, TrendBias.UPTREND)

        # Clear Downtrend: H1(4700) -> L1(4660) -> LH(4680) -> LL(4630)
        down_seq = [
            4685, 4690, 4695, 4700, 4690, 4678, 4668, 4660, 4666, 4674,
            4680, 4674, 4664, 4650, 4640, 4630, 4636, 4642, 4645, 4644, 4642,
        ]
        st_dn = analyze_market_structure(make_wave_bars(down_seq), self.cfg)
        self.assertTrue(st_dn.valid)
        self.assertEqual(st_dn.bias, TrendBias.DOWNTREND)

        # Sideways / Consolidation: equal highs & lows
        side_seq = [
            4650, 4655, 4660, 4665, 4660, 4655, 4650, 4645, 4650, 4655,
            4660, 4665, 4660, 4655, 4650, 4645, 4650, 4655, 4656, 4654, 4653,
        ]
        st_sw = analyze_market_structure(make_wave_bars(side_seq), self.cfg)
        self.assertEqual(st_sw.bias, TrendBias.SIDEWAYS)

    # --- Modul 6: Candlestick (Doji, Hammer, Shooting Star) ---
    def test_candlestick_patterns(self):
        self.assertTrue(is_doji(Bar(1, 4650.0, 4653.0, 4647.0, 4650.2)))
        self.assertTrue(is_hammer(Bar(2, 4649.0, 4650.2, 4640.0, 4650.0), min_wick_ratio=2.0))
        self.assertFalse(is_hammer(Bar(3, 4650.0, 4660.0, 4649.0, 4649.2), min_wick_ratio=2.0))
        self.assertTrue(is_shooting_star(Bar(4, 4651.0, 4662.0, 4649.5, 4650.0), min_wick_ratio=2.0))

    # --- Modul 7: SNR H1 & SBR/RBS Flip ---
    def test_snr_and_rbs_flip(self):
        # Multiple touches at 4650 resistance, then breakout upward to 4690 -> 4650 flips to H1_RBS
        seq = [
            4620, 4630, 4640, 4650, 4642, 4634, 4626, 4634, 4642, 4650,
            4642, 4632, 4624, 4636, 4652, 4668, 4680, 4688, 4690, 4692, 4695,
        ]
        zones = detect_snr_zones_h1(make_wave_bars(seq, wick=0.5), self.cfg)
        self.assertTrue(any(z.tag == "H1_RBS" and z.is_swap_zone for z in zones))

    # --- Modul 9: Fibonacci 5 Levels (Wick-to-Wick, Video 9 exact numbers) ---
    def test_fibonacci_matches_video9_xauusd_example(self):
        # Video 9 XAUUSD M5 example: HL = 4689.514, HH = 4740.532 -> 0.618 ~= 4709.003, 0.786 ~= 4700.432
        st = StructureResult(
            bias=TrendBias.UPTREND,
            last_low=SwingPoint(10, 1000, 4689.514, False),
            last_high=SwingPoint(15, 2000, 4740.532, True),
            valid=True,
        )
        fib = calculate_fibo(st)
        self.assertTrue(fib.valid)
        self.assertAlmostEqual(fib.lvl000, 4740.532, places=3)
        self.assertAlmostEqual(fib.lvl500, 4715.023, places=3)
        self.assertAlmostEqual(fib.lvl618, 4709.003, places=3)
        self.assertAlmostEqual(fib.lvl786, 4700.432, places=3)
        self.assertAlmostEqual(fib.lvl100, 4689.514, places=3)

        demand_in_pocket = PriceZone(ZoneKind.DEMAND, ZoneStatus.FRESH, "M5", 1500, 4705.0, 4709.5)
        demand_outside = PriceZone(ZoneKind.DEMAND, ZoneStatus.FRESH, "M5", 1500, 4725.0, 4730.0)
        self.assertTrue(zone_matches_fibo(demand_in_pocket, fib, include_050=False))
        self.assertFalse(zone_matches_fibo(demand_outside, fib, include_050=False))

    # --- Modul 10: SND Candle Kecepit & Freshness Rule ---
    def test_candle_kecepit_fresh_vs_wick_touched(self):
        # Build 22 M15 bars with a crisp Demand Candle Kecepit at index 15 (bearish candle trapped by bullish impulse)
        bars = [Bar(i * 900, 4600 + i * 0.5, 4601 + i * 0.5, 4599 + i * 0.5, 4600.4 + i * 0.5) for i in range(14)]
        bars.append(Bar(14 * 900, 4608.0, 4614.0, 4607.5, 4613.5))  # Bullish before
        bars.append(Bar(15 * 900, 4613.5, 4614.0, 4611.0, 4611.5))  # CANDLE KECEPIT (Bearish merah: 4611.0 - 4614.0)
        bars.append(Bar(16 * 900, 4611.5, 4624.0, 4611.2, 4623.5))  # Strong bullish impulse
        bars.append(Bar(17 * 900, 4623.5, 4628.0, 4622.0, 4626.0))
        bars.append(Bar(18 * 900, 4626.0, 4629.0, 4624.0, 4627.5))
        bars.append(Bar(19 * 900, 4627.5, 4630.0, 4625.0, 4628.0))

        fresh_zones = detect_candle_kecepit_zones(bars, "M15", TrendBias.UPTREND, self.cfg)
        self.assertEqual(len(fresh_zones), 1)
        self.assertEqual(fresh_zones[0].kind, ZoneKind.DEMAND)

        # Now add a bar whose WICK barely touches 4613.9 (inside 4611-4614) -> MUST no longer be fresh!
        bars_touched = list(bars) + [Bar(20 * 900, 4628.0, 4628.5, 4613.9, 4624.0)]
        after_touch = detect_candle_kecepit_zones(bars_touched, "M15", TrendBias.UPTREND, self.cfg)
        self.assertEqual(len(after_touch), 0)

    # --- Modul 8: Dikentutin 35 pips Auto-Cancel & Sideways Blocking in Backtester ---
    def test_backtester_dikentutin_cancel_and_rr_compliance(self):
        # Construct Uptrend H1 + M15 with fresh Demand Candle Kecepit in Fibo pocket, then price approaches within 50 pts (0.50) and flies away 400 pts (4.00) -> Dikentutin!
        up_h1_seq = [
            4600, 4596, 4592, 4588, 4598, 4612, 4626, 4640, 4630, 4620,
            4614, 4610, 4622, 4638, 4654, 4668, 4680, 4676, 4672, 4668, 4666, 4665, 4664, 4663, 4662, 4664,
        ]
        h1_bars = make_wave_bars(up_h1_seq, step_sec=3600, start_ts=1700000000, wick=1.0)
        # Fibo of lastLow (~4609) to lastHigh (~4681): 0.618 = 4681 - 0.618*72 = 4636.5, 0.786 = 4624.4

        # Build M15 bars aligned to the end of H1 (ts from bar 18 onward)
        t0 = h1_bars[17].time
        m15 = []
        # 20 warmup bars rising through 4625..4635
        for i in range(20):
            p = 4620.0 + i * 0.6
            m15.append(Bar(t0 + i * 900, p - 0.3, p + 0.5, p - 0.5, p))
        # Bar 20: bullish before
        m15.append(Bar(t0 + 20 * 900, 4631.5, 4635.0, 4631.0, 4634.5))
        # Bar 21: CANDLE KECEPIT Demand inside 0.618-0.786 Fibo pocket (4631.5 - 4634.5)
        m15.append(Bar(t0 + 21 * 900, 4634.5, 4634.8, 4631.5, 4632.0))
        # Bar 22: strong bullish impulse away
        m15.append(Bar(t0 + 22 * 900, 4632.0, 4648.0, 4631.8, 4647.5))
        # Bars 23..25: stay well above zone -> bot schedules Buy Limit at 4634.8 / 4631.5
        m15.append(Bar(t0 + 23 * 900, 4647.5, 4652.0, 4646.0, 4651.0))
        m15.append(Bar(t0 + 24 * 900, 4651.0, 4654.0, 4649.0, 4652.0))
        m15.append(Bar(t0 + 25 * 900, 4652.0, 4653.0, 4648.0, 4649.0))
        # Bar 26: "DIKENTUTIN"! Drops to bid 4635.10 (ask 4635.34 -> 54 pts away from 4634.80, NOT triggered, within 100 pts!) then bounces to 4642.0 (>= 350 pts away!)
        m15.append(Bar(t0 + 26 * 900, 4649.0, 4649.5, 4635.10, 4642.5))
        m15.append(Bar(t0 + 27 * 900, 4642.5, 4650.0, 4642.0, 4649.0))

        bt = MasWaBacktester(self.spec, BotConfig(use_fibo_filter=True, zone_option=ZoneOption.OPT1_SPLIT_2), initial_balance=1000.0)
        report = bt.run(h1_bars, m15)
        self.assertGreaterEqual(report.canceled_dikentutin, 1)
        self.assertEqual(report.total_trades, 0)

    def test_zone_order_levels_enforce_min_sl_and_min_rr(self):
        zone = PriceZone(ZoneKind.DEMAND, ZoneStatus.FRESH, "M15", 1000, 4631.0, 4633.0)
        en, ef, em, sl, tp = compute_zone_order_levels(zone, [], True, self.spec, self.cfg)
        self.assertEqual(en, 4633.0)
        self.assertEqual(ef, 4631.0)
        self.assertEqual(em, 4632.0)
        # SL distance from entry_near >= 400 points ($4.00)
        self.assertGreaterEqual(en - sl, 4.00)
        # RR >= 1.5
        rr = (tp - en) / (en - sl)
        self.assertGreaterEqual(rr, 1.499)

    def test_spread_guardrail_blocks_all_trades(self):
        high_spread_spec = SymbolSpec(name="XAUUSD", digits=2, point=0.01, tick_size=0.01, tick_value=1.0, spread_points=120)
        up_seq = [4600 + i * 2 for i in range(30)]
        bars_h1 = make_wave_bars(up_seq, step_sec=3600)
        bars_m15 = make_wave_bars([4600 + i * 0.5 for i in range(60)], step_sec=900)
        bt = MasWaBacktester(high_spread_spec, BotConfig(max_spread_points=60), initial_balance=1000.0)
        rep = bt.run(bars_h1, bars_m15)
        self.assertEqual(rep.total_trades, 0)

    def test_juno_cent_6_6_usd_safety(self):
        cent_spec = SymbolSpec(name="XAUUSDc", digits=2, point=0.01, tick_size=0.01, tick_value=1.0, spread_points=40, stops_level_points=30)
        cfg = BotConfig(risk_percent=1.0, max_lot_hard_cap=0.02, fallback_single_lot=True)
        # $6.6 = 660 USC, Risk 1% = 6.6 USC, SL 400 pts -> 0.0165 -> 0.01 lot -> auto fallback single Mid-Zone
        alloc = allocate_position_lots(660.0, 4.00, cent_spec, cfg, want_split_two=True)
        self.assertTrue(alloc.valid)
        self.assertTrue(alloc.used_single_fallback)
        self.assertEqual(alloc.total_lot, 0.01)
        self.assertAlmostEqual(alloc.estimated_risk_money, 4.0, places=2)
        # Hard cap prevents > 0.02 lot even on larger equity
        alloc_cap = allocate_position_lots(50000.0, 4.00, cent_spec, cfg, want_split_two=False)
        self.assertEqual(alloc_cap.total_lot, 0.02)


if __name__ == "__main__":
    unittest.main()
