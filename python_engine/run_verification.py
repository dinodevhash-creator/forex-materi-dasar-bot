#!/usr/bin/env python3
"""Run all unit tests + multi-regime XAUUSD backtest scenarios & MQL5 syntax hygiene checks."""

import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from python_engine.backtester import MasWaBacktester
from python_engine.strategy.models import Bar, BotConfig, EntryStyle, SymbolSpec, ZoneOption


def build_multi_regime_xauusd_scenario():
    """Generate a realistic multi-regime XAUUSD H1 + M15 dataset:
    1) Uptrend with fresh Demand Candle Kecepit in Fibo 0.618-0.786 pocket -> clean TP hit
    2) Sideways consolidation trap -> must be blocked by anti-sideways filter
    3) Downtrend with fresh Supply Candle Kecepit in Fibo 0.618-0.786 pocket -> clean TP hit
    """
    h1_bars = []
    m15_bars = []
    t = 1714000000

    # --- Phase 1: Uptrend H1 (36 bars) ---
    # L1=4600, H1=4640, HL=4620, HH=4680 -> Fibo 0.618=4642.9, 0.786=4632.8
    h1_up = [
        4612, 4608, 4604, 4600, 4608, 4618, 4630, 4640, 4634, 4628,
        4624, 4620, 4626, 4634, 4646, 4658, 4670, 4680, 4674, 4668,
        4662, 4656, 4650, 4644, 4639, 4646, 4656, 4666, 4676, 4684,
    ]
    for i, c in enumerate(h1_up):
        o = h1_up[i - 1] if i > 0 else c - 1.0
        h1_bars.append(Bar(t + i * 3600, o, max(o, c) + 1.0, min(o, c) - 1.0, c))

    # Build M15 bars inside Phase 1 (4 M15 bars per H1 bar)
    for i, hb in enumerate(h1_bars):
        base_t = hb.time
        if i == 14:
            # Plant a crisp Demand Candle Kecepit at 4637.5 - 4641.5 (right inside Fibo 0.618-0.786!)
            m15_bars.append(Bar(base_t + 0, 4635.0, 4641.8, 4634.8, 4641.2))      # Bullish before
            m15_bars.append(Bar(base_t + 900, 4641.2, 4641.5, 4637.5, 4638.0))    # CANDLE KECEPIT Demand (red)
            m15_bars.append(Bar(base_t + 1800, 4638.0, 4652.0, 4637.8, 4651.5))   # Strong bullish impulse
            m15_bars.append(Bar(base_t + 2700, 4651.5, 4655.0, 4650.0, 4654.0))
        else:
            step = (hb.close - hb.open) / 4.0
            for q in range(4):
                o = hb.open + step * q
                c = hb.open + step * (q + 1)
                hi = max(o, c) + 0.6
                lo = min(o, c) - 0.6
                # On H1 bar 24 (retest), dip cleanly into Demand zone (4639.0) then rally to TP!
                if i == 24 and q == 2:
                    lo = 4639.0
                    c = 4643.0
                m15_bars.append(Bar(base_t + q * 900, round(o, 2), round(hi, 2), round(lo, 2), round(c, 2)))

    # --- Phase 2: Sideways Trap (20 H1 bars) ---
    t2 = h1_bars[-1].time + 3600
    side_seq = [4682, 4686, 4690, 4686, 4682, 4678, 4682, 4686, 4690, 4686, 4682, 4678, 4682, 4686, 4690, 4685, 4680, 4678, 4683, 4686]
    for i, c in enumerate(side_seq):
        o = h1_bars[-1].close
        hb = Bar(t2 + i * 3600, o, max(o, c) + 1.0, min(o, c) - 1.0, c)
        h1_bars.append(hb)
        step = (hb.close - hb.open) / 4.0
        for q in range(4):
            mo = hb.open + step * q
            mc = hb.open + step * (q + 1)
            m15_bars.append(Bar(hb.time + q * 900, round(mo, 2), round(max(mo, mc) + 0.5, 2), round(min(mo, mc) - 0.5, 2), round(mc, 2)))

    # --- Phase 3: Downtrend H1 (30 bars) ---
    # H1=4700, L1=4655, LH=4680, LL=4620 -> Fibo 0.618=4657.1, 0.786=4667.2
    t3 = h1_bars[-1].time + 3600
    h1_dn = [
        4690, 4695, 4700, 4692, 4680, 4668, 4655, 4662, 4672, 4680,
        4666, 4645, 4638, 4630, 4625, 4620, 4626, 4634, 4642, 4650,
        4656, 4657, 4648, 4638, 4628, 4618, 4610, 4604, 4600, 4596,
    ]
    for i, c in enumerate(h1_dn):
        o = h1_bars[-1].close
        hb = Bar(t3 + i * 3600, o, max(o, c) + 1.0, min(o, c) - 1.0, c)
        h1_bars.append(hb)
        base_t = hb.time
        if i == 11:
            # Plant a crisp Supply Candle Kecepit at 4658.5 - 4662.5 (inside Fibo 0.618-0.786!)
            m15_bars.append(Bar(base_t + 0, 4666.0, 4666.5, 4658.2, 4658.8))      # Bearish before
            m15_bars.append(Bar(base_t + 900, 4658.8, 4662.5, 4658.5, 4662.0))    # CANDLE KECEPIT Supply (green)
            m15_bars.append(Bar(base_t + 1800, 4662.0, 4662.2, 4648.0, 4648.5))   # Strong bearish impulse
            m15_bars.append(Bar(base_t + 2700, 4648.5, 4649.5, 4644.0, 4645.0))
        else:
            step = (hb.close - hb.open) / 4.0
            for q in range(4):
                mo = hb.open + step * q
                mc = hb.open + step * (q + 1)
                hi = max(mo, mc) + 0.6
                lo = min(mo, mc) - 0.6
                if i == 21 and q == 2:
                    hi = 4661.0
                    mc = 4655.0
                m15_bars.append(Bar(base_t + q * 900, round(mo, 2), round(hi, 2), round(lo, 2), round(mc, 2)))

    return h1_bars, m15_bars


def verify_mql5_hygiene():
    """Check balanced braces/parens/brackets (ignoring comments & strings), include targets, and absence of C++isms."""
    mql_files = sorted((ROOT / "mql5").rglob("*.mq*"))
    issues = []
    for f in mql_files:
        txt = f.read_text(encoding="utf-8")
        clean = re.sub(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/', ' ', txt, flags=re.S)
        if clean.count("{") != clean.count("}"):
            issues.append(f"{f.name}: unbalanced curly braces")
        if clean.count("(") != clean.count(")"):
            issues.append(f"{f.name}: unbalanced parentheses")
        if clean.count("[") != clean.count("]"):
            issues.append(f"{f.name}: unbalanced square brackets")
        if "std::" in clean or "nullptr" in clean:
            issues.append(f"{f.name}: C++ syntax not valid in MQL5")
        # Verify local includes exist
        for inc in re.findall(r'#include\s+"([^"]+)"', txt):
            if not (f.parent / inc).exists():
                issues.append(f"{f.name}: missing local include {inc}")
        for inc in re.findall(r"#include\s+<MasWaBot\\([^>]+)>", txt):
            if not (ROOT / "mql5" / "Include" / "MasWaBot" / inc).exists():
                issues.append(f"{f.name}: missing MasWaBot include {inc}")
    return mql_files, issues


def main():
    print("=" * 68)
    print("1. MENJALANKAN UNIT TEST STRATEGI (10 VIDEO MATERI DASAR)")
    print("=" * 68)
    loader = unittest.TestLoader()
    suite = loader.discover(str(ROOT / "python_engine" / "tests"))
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    if not result.wasSuccessful():
        sys.exit(1)

    print("\n" + "=" * 68)
    print("2. SIMULASI BACKTEST MULTI-REGIME XAUUSD (UPTREND + SIDEWAYS + DOWNTREND)")
    print("=" * 68)
    h1_bars, m15_bars = build_multi_regime_xauusd_scenario()
    spec = SymbolSpec(name="XAUUSD", digits=2, point=0.01, tick_size=0.01, tick_value=1.0, spread_points=24)

    for label, cfg in [
        ("Default Mas Wa (Split 2 Entry + Fibo 0.618-0.786 ON)", BotConfig(zone_option=ZoneOption.OPT1_SPLIT_2, use_fibo_filter=True)),
        ("Mid-Zone Single Entry + Fibo ON", BotConfig(zone_option=ZoneOption.OPT4_MID_ZONE, use_fibo_filter=True)),
        ("Pure Mapping Sederhana (Fibo OFF + Split 2 Entry)", BotConfig(zone_option=ZoneOption.OPT1_SPLIT_2, use_fibo_filter=False)),
    ]:
        bt = MasWaBacktester(spec, cfg, initial_balance=1000.0)
        rep = bt.run(h1_bars, m15_bars)
        print(f"\n[{label}]")
        print(f"  Saldo Awal -> Akhir : ${rep.initial_balance:.2f} -> ${rep.final_balance:.2f} (Net: ${rep.net_profit:+.2f} / {rep.return_pct:+.2f}%)")
        print(f"  Total Trades        : {rep.total_trades} (Win={rep.wins}, Loss={rep.losses}, Winrate={rep.winrate_pct}%, PF={rep.profit_factor})")
        print(f"  Max Drawdown        : {rep.max_drawdown_pct}% | Sideways Blocked Bars: {rep.sideways_blocked_bars}")
        print(f"  Auto-Cancel         : FirstTouch={rep.canceled_first_touch}, Dikentutin={rep.canceled_dikentutin}, DailyGuard={rep.daily_guard_hits}")
        for tr in rep.trades:
            side = "BUY " if tr.is_buy else "SELL"
            print(f"    -> #{tr.pos_id} {side} {tr.zone_id} (Leg {tr.leg}) lot={tr.lot:.2f} @ {tr.entry_price:.2f} -> {tr.exit_price:.2f} [{tr.outcome}] P/L=${tr.pnl_money:+.2f}")

    print("\n" + "=" * 68)
    print("3. PEMERIKSAAN STRUKTUR & HYGIENE FILE MQL5")
    print("=" * 68)
    mql_files, issues = verify_mql5_hygiene()
    print(f"  Checked {len(mql_files)} MQL5 files: {[f.name for f in mql_files]}")
    if issues:
        for iss in issues:
            print(f"  [ISSUE] {iss}")
        sys.exit(1)
    print("  [OK] Semua file MQL5 lulus pemeriksaan brace, include, dan sintaks MQL5!")


if __name__ == "__main__":
    main()
