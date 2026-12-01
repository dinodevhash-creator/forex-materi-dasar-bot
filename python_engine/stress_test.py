#!/usr/bin/env python3
"""Stage 2 Stress-Test & 4-Preset Head-to-Head Backtest Benchmark (1,280 M15 bars / 320 H1 bars)."""

import json
import pathlib
import sys
from typing import Any, Dict, List, Tuple

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from python_engine.backtester import BacktestReport, MasWaBacktester
from python_engine.strategy.models import Bar, BotConfig, EntryStyle, SymbolSpec, ZoneOption


def _append_h1_with_m15(
    h1_bars: List[Bar],
    m15_bars: List[Bar],
    t_start: int,
    h1_closes: List[float],
    special_m15: Dict[int, List[Tuple[float, float, float, float]]],
) -> int:
    """Append H1 bars and synchronized 4x M15 bars per H1 bar."""
    t = t_start
    for i, c in enumerate(h1_closes):
        o = h1_bars[-1].close if h1_bars else (c - 1.0)
        if i in special_m15:
            quad = special_m15[i]
            hi = max(q[1] for q in quad)
            lo = min(q[2] for q in quad)
            h1_bars.append(Bar(t, round(quad[0][0], 2), round(hi, 2), round(lo, 2), round(quad[-1][3], 2)))
            for q_idx, (mo, mhi, mlo, mc) in enumerate(quad):
                m15_bars.append(Bar(t + q_idx * 900, round(mo, 2), round(mhi, 2), round(mlo, 2), round(mc, 2)))
        else:
            h1_bars.append(Bar(t, round(o, 2), round(max(o, c) + 1.0, 2), round(min(o, c) - 1.0, 2), round(c, 2)))
            step = (c - o) / 4.0
            for q_idx in range(4):
                mo = o + step * q_idx
                mc = o + step * (q_idx + 1)
                m15_bars.append(
                    Bar(t + q_idx * 900, round(mo, 2), round(max(mo, mc) + 0.6, 2), round(min(mo, mc) - 0.6, 2), round(mc, 2))
                )
        t += 3600
    return t


def build_stress_dataset() -> Tuple[List[Bar], List[Bar], List[str]]:
    """Build 320 H1 bars (1,280 M15 bars, ~13 trading days) covering 10 distinct market regimes:
    - 4 clean trend setups (2 Uptrend BUY wins + 2 Downtrend SELL wins, including Hammer/Shooting Star confirmations)
    - 2 whipsaw/stop-hunt losses (testing SL discipline & realistic winrate!)
    - 2 deep Sideways consolidation traps (testing anti-sideways filter)
    - 1 Dikentutin near-miss reversal trap (testing 35-pip auto-cancel!)
    - 1 multi-SL bad day (testing Daily Guardrail)
    """
    h1: List[Bar] = []
    m15: List[Bar] = []
    regimes: List[str] = []
    t = 1714500000

    # --- REGIME 1: Clean Uptrend BUY #1 (Demand in Fibo 0.618-0.786 + Hammer close -> TP) ---
    regimes.append("R1: Uptrend BUY #1 (TP + Hammer)")
    r1 = [
        4610, 4606, 4602, 4598, 4606, 4616, 4628, 4640, 4634, 4628,
        4622, 4618, 4624, 4634, 4652, 4660, 4672, 4680, 4674, 4668,
        4662, 4656, 4650, 4645, 4646, 4654, 4664, 4674, 4682, 4688,
    ]
    r1_sp = {
        14: [
            (4634.0, 4641.2, 4633.8, 4641.0),
            (4641.0, 4641.2, 4637.2, 4637.6),  # Candle Kecepit Demand (4637.2-4641.2)
            (4637.6, 4651.5, 4637.5, 4651.0),  # Strong bullish impulse
            (4651.0, 4653.0, 4650.0, 4652.0),
        ],
        24: [
            (4645.0, 4645.5, 4642.0, 4642.5),
            (4642.5, 4643.0, 4638.5, 4642.2),  # Dip into zone + crisp Hammer! (lower wick 3.7, body 0.3 -> ratio > 2)
            (4642.2, 4647.5, 4642.0, 4647.0),
            (4647.0, 4650.0, 4646.0, 4649.0),
        ],
    }
    t = _append_h1_with_m15(h1, m15, t, r1, r1_sp)

    # --- REGIME 2: Sideways Trap #1 (24 H1 bars -> must block entries) ---
    regimes.append("R2: Sideways Trap #1 (Blokir Entry)")
    r2 = [4686, 4690, 4694, 4690, 4685, 4680, 4684, 4689, 4694, 4689, 4684, 4680,
          4685, 4690, 4693, 4688, 4683, 4680, 4684, 4688, 4692, 4687, 4683, 4686]
    t = _append_h1_with_m15(h1, m15, t, r2, {})

    # --- REGIME 3: Downtrend SELL #1 (Supply in Fibo 0.618-0.786 + Shooting Star -> TP) ---
    regimes.append("R3: Downtrend SELL #1 (TP + Shooting Star)")
    r3 = [
        4692, 4698, 4704, 4696, 4684, 4672, 4660, 4666, 4674, 4682,
        4668, 4646, 4638, 4630, 4624, 4620, 4626, 4634, 4642, 4650,
        4656, 4655, 4646, 4636, 4626, 4616, 4608, 4602, 4598, 4595,
    ]
    r3_sp = {
        11: [
            (4668.0, 4668.5, 4659.2, 4659.5),
            (4659.5, 4663.2, 4659.2, 4662.8),  # Candle Kecepit Supply (4659.2-4663.2)
            (4662.8, 4663.0, 4648.0, 4648.5),  # Strong bearish impulse
            (4648.5, 4649.5, 4645.0, 4646.0),
        ],
        21: [
            (4656.0, 4658.0, 4655.0, 4657.5),
            (4657.5, 4662.0, 4656.8, 4657.0),  # Touch Supply + Shooting Star! (upper wick 4.5, body 0.5)
            (4657.0, 4657.2, 4651.0, 4651.5),
            (4651.5, 4652.0, 4647.5, 4648.0),
        ],
    }
    t = _append_h1_with_m15(h1, m15, t, r3, r3_sp)

    # --- REGIME 4: Uptrend Whipsaw / Stop-Hunt LOSS #1 (Zona Jebol -> SL Hit!) ---
    regimes.append("R4: Uptrend Whipsaw LOSS #1 (SL Discipline)")
    r4 = [
        4590, 4586, 4582, 4578, 4588, 4600, 4612, 4622, 4616, 4610,
        4604, 4600, 4608, 4616, 4636, 4646, 4656, 4664, 4658, 4650,
        4642, 4634, 4624, 4605, 4596, 4590, 4588, 4592, 4596, 4600,
    ]
    r4_sp = {
        14: [
            (4616.0, 4623.5, 4615.8, 4623.2),
            (4623.2, 4623.4, 4619.6, 4620.0),  # Demand inside Fibo (4619.6-4623.4)
            (4620.0, 4635.5, 4619.8, 4635.0),
            (4635.0, 4637.0, 4634.0, 4636.0),
        ],
        23: [
            (4624.0, 4624.5, 4621.0, 4621.5),  # Triggers Leg 1
            (4621.5, 4622.0, 4617.0, 4617.5),  # Triggers Leg 2 & breaks SL cleanly!
            (4617.5, 4618.0, 4606.0, 4607.0),
            (4607.0, 4608.0, 4604.0, 4605.0),
        ],
    }
    t = _append_h1_with_m15(h1, m15, t, r4, r4_sp)

    # --- REGIME 5: Dikentutin Trap (Near-miss 40 pts -> bounce 450 pts -> Auto-Cancel!) ---
    regimes.append("R5: Uptrend Dikentutin Trap (Auto-Cancel 35 pips)")
    r5 = [
        4598, 4594, 4590, 4586, 4596, 4608, 4620, 4632, 4626, 4620,
        4614, 4610, 4618, 4626, 4646, 4656, 4666, 4674, 4668, 4662,
        4656, 4650, 4645, 4644, 4652, 4660, 4668, 4674, 4678, 4680,
    ]
    r5_sp = {
        14: [
            (4626.0, 4633.5, 4625.8, 4633.2),
            (4633.2, 4633.4, 4629.8, 4630.2),  # Demand inside Fibo (4629.8-4633.4)
            (4630.2, 4645.5, 4630.0, 4645.0),
            (4645.0, 4647.0, 4644.0, 4646.0),
        ],
        23: [
            (4645.0, 4645.5, 4633.80, 4641.0),  # Bid 4633.80 (Ask 4634.04 -> 64 pts away, NOT triggered!) -> bounces to 4641.0 (760 pts away -> DIKENTUTIN!)
            (4641.0, 4646.0, 4640.5, 4645.0),
            (4645.0, 4648.0, 4643.5, 4646.5),
            (4646.5, 4648.0, 4643.0, 4644.0),
        ],
    }
    t = _append_h1_with_m15(h1, m15, t, r5, r5_sp)

    # --- REGIME 6: Sideways Trap #2 (24 H1 bars -> must block) ---
    regimes.append("R6: Sideways Trap #2 (Blokir Entry)")
    r6 = [4678, 4682, 4686, 4682, 4678, 4674, 4678, 4682, 4686, 4682, 4678, 4674,
          4678, 4682, 4686, 4681, 4677, 4674, 4678, 4682, 4685, 4681, 4678, 4680]
    t = _append_h1_with_m15(h1, m15, t, r6, {})

    # --- REGIME 7: Clean Uptrend BUY #2 (Fibo + Hammer -> TP) ---
    regimes.append("R7: Uptrend BUY #2 (TP + Hammer)")
    r7 = [
        4670, 4664, 4658, 4654, 4664, 4676, 4688, 4698, 4692, 4686,
        4680, 4676, 4684, 4692, 4712, 4722, 4732, 4740, 4734, 4728,
        4722, 4714, 4706, 4702, 4708, 4718, 4728, 4738, 4746, 4752,
    ]
    r7_sp = {
        14: [
            (4692.0, 4699.5, 4691.8, 4699.2),
            (4699.2, 4699.4, 4695.6, 4696.0),  # Demand inside Fibo (4695.6-4699.4)
            (4696.0, 4711.5, 4695.8, 4711.0),
            (4711.0, 4713.0, 4710.0, 4712.0),
        ],
        23: [
            (4706.0, 4706.5, 4700.0, 4701.0),
            (4701.0, 4701.5, 4696.8, 4700.8),  # Dip into zone + Hammer!
            (4700.8, 4705.5, 4700.5, 4705.0),
            (4705.0, 4709.0, 4704.0, 4708.0),
        ],
    }
    t = _append_h1_with_m15(h1, m15, t, r7, r7_sp)

    # --- REGIME 8: Downtrend Whipsaw LOSS #2 (Zona Supply Jebol -> SL Hit!) ---
    regimes.append("R8: Downtrend Whipsaw LOSS #2 (SL Discipline)")
    r8 = [
        4756, 4762, 4768, 4758, 4746, 4734, 4724, 4730, 4738, 4746,
        4732, 4710, 4702, 4694, 4688, 4684, 4690, 4698, 4706, 4714,
        4722, 4738, 4748, 4752, 4750, 4746, 4744, 4742, 4740, 4738,
    ]
    r8_sp = {
        11: [
            (4732.0, 4732.5, 4723.2, 4723.5),
            (4723.5, 4727.2, 4723.2, 4726.8),  # Supply inside Fibo (4723.2-4727.2)
            (4726.8, 4727.0, 4712.0, 4712.5),
            (4712.5, 4713.5, 4709.0, 4710.0),
        ],
        21: [
            (4722.0, 4725.5, 4721.5, 4725.0),  # Triggers Sell Leg 1
            (4725.0, 4735.0, 4724.5, 4734.0),  # Blows right through SL!
            (4734.0, 4739.0, 4733.0, 4738.0),
            (4738.0, 4740.0, 4736.0, 4738.0),
        ],
    }
    t = _append_h1_with_m15(h1, m15, t, r8, r8_sp)

    # --- REGIME 9: Clean Downtrend SELL #2 (Fibo + Shooting Star -> TP) ---
    regimes.append("R9: Downtrend SELL #2 (TP + Shooting Star)")
    r9 = [
        4742, 4748, 4754, 4744, 4732, 4720, 4710, 4716, 4724, 4732,
        4718, 4696, 4688, 4680, 4674, 4670, 4676, 4684, 4692, 4700,
        4706, 4705, 4696, 4686, 4676, 4666, 4658, 4652, 4648, 4644,
    ]
    r9_sp = {
        11: [
            (4718.0, 4718.5, 4709.2, 4709.5),
            (4709.5, 4713.2, 4709.2, 4712.8),  # Supply inside Fibo (4709.2-4713.2)
            (4712.8, 4713.0, 4698.0, 4698.5),
            (4698.5, 4699.5, 4695.0, 4696.0),
        ],
        21: [
            (4706.0, 4708.0, 4705.0, 4707.5),
            (4707.5, 4712.0, 4706.8, 4707.0),  # Touch Supply + Shooting Star!
            (4707.0, 4707.2, 4701.0, 4701.5),
            (4701.5, 4702.0, 4697.5, 4698.0),
        ],
    }
    t = _append_h1_with_m15(h1, m15, t, r9, r9_sp)

    # --- REGIME 10: Final Uptrend BUY #3 (Clean TP) ---
    regimes.append("R10: Uptrend BUY #3 (TP + Hammer)")
    r10 = [
        4638, 4634, 4630, 4626, 4636, 4648, 4660, 4670, 4664, 4658,
        4652, 4648, 4656, 4664, 4684, 4694, 4704, 4712, 4706, 4700,
        4694, 4686, 4678, 4674, 4680, 4690, 4700, 4710, 4718, 4724,
    ]
    r10_sp = {
        14: [
            (4664.0, 4671.5, 4663.8, 4671.2),
            (4671.2, 4671.4, 4667.6, 4668.0),  # Demand inside Fibo (4667.6-4671.4)
            (4668.0, 4683.5, 4667.8, 4683.0),
            (4683.0, 4685.0, 4682.0, 4684.0),
        ],
        23: [
            (4678.0, 4678.5, 4672.0, 4673.0),
            (4673.0, 4673.5, 4668.8, 4672.8),  # Dip into zone + Hammer!
            (4672.8, 4677.5, 4672.5, 4677.0),
            (4677.0, 4681.0, 4676.0, 4680.0),
        ],
    }
    t = _append_h1_with_m15(h1, m15, t, r10, r10_sp)

    return h1, m15, regimes


def run_stress_benchmark(save_json: pathlib.Path = None) -> Dict[str, Any]:
    h1_bars, m15_bars, regimes = build_stress_dataset()
    spec = SymbolSpec(name="XAUUSD", digits=2, point=0.01, tick_size=0.01, tick_value=1.0, spread_points=24)

    presets = [
        ("p1_default_split2", "Preset 1: Default Mas Wa (Split 2 + Fibo ON)", BotConfig(zone_option=ZoneOption.OPT1_SPLIT_2, use_fibo_filter=True)),
        ("p2_midzone_fibo", "Preset 2: Mid-Zone Single (Opsi 4 + Fibo ON)", BotConfig(zone_option=ZoneOption.OPT4_MID_ZONE, use_fibo_filter=True)),
        ("p3_pure_mapping", "Preset 3: Pure Mapping Sederhana (Fibo OFF)", BotConfig(zone_option=ZoneOption.OPT1_SPLIT_2, use_fibo_filter=False)),
        ("p4_conservative", "Preset 4: Mode Konservatif (Hammer/Shooting Star)", BotConfig(entry_style=EntryStyle.CONSERVATIVE_CANDLE, use_fibo_filter=True)),
    ]

    results = []
    for pid, name, cfg in presets:
        bt = MasWaBacktester(spec, cfg, initial_balance=1000.0)
        rep: BacktestReport = bt.run(h1_bars, m15_bars)
        eq_curve = [1000.0]
        cur = 1000.0
        trade_rows = []
        for tr in rep.trades:
            cur = round(cur + tr.pnl_money, 2)
            eq_curve.append(cur)
            trade_rows.append({
                "id": tr.pos_id,
                "side": "BUY" if tr.is_buy else "SELL",
                "zone": tr.zone_id,
                "leg": tr.leg,
                "lot": tr.lot,
                "entry": tr.entry_price,
                "exit": tr.exit_price,
                "sl": tr.sl,
                "tp": tr.tp,
                "outcome": tr.outcome,
                "pnl": round(tr.pnl_money, 2),
                "balance_after": cur,
            })

        results.append({
            "id": pid,
            "name": name,
            "initial_balance": rep.initial_balance,
            "final_balance": rep.final_balance,
            "net_profit": rep.net_profit,
            "return_pct": rep.return_pct,
            "total_trades": rep.total_trades,
            "wins": rep.wins,
            "losses": rep.losses,
            "winrate_pct": rep.winrate_pct,
            "profit_factor": rep.profit_factor,
            "max_drawdown_pct": rep.max_drawdown_pct,
            "sideways_blocked_bars": rep.sideways_blocked_bars,
            "canceled_first_touch": rep.canceled_first_touch,
            "canceled_dikentutin": rep.canceled_dikentutin,
            "daily_guard_hits": rep.daily_guard_hits,
            "equity_curve": eq_curve,
            "trades": trade_rows,
        })

    # Additional Guardrail Stress Checks (News Spread Spike + Daily Loss 3% Hard Stop)
    spread_spike_rep = MasWaBacktester(
        SymbolSpec(spread_points=120), BotConfig(max_spread_points=60), initial_balance=1000.0
    ).run(h1_bars, m15_bars)

    strict_daily_rep = MasWaBacktester(
        spec, BotConfig(daily_max_loss_pct=0.5, daily_max_sl_count=1, zone_option=ZoneOption.OPT1_SPLIT_2), initial_balance=1000.0
    ).run(h1_bars, m15_bars)

    payload = {
        "dataset": {"h1_bars": len(h1_bars), "m15_bars": len(m15_bars), "regimes": regimes},
        "presets": results,
        "guardrail_audit": {
            "spread_spike_120pts_trades": spread_spike_rep.total_trades,
            "strict_daily_guard_hits": strict_daily_rep.daily_guard_hits,
        },
    }

    if save_json:
        save_json.parent.mkdir(parents=True, exist_ok=True)
        save_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def main():
    out_path = pathlib.Path("/tmp/materi_dasar/stress_results.json")
    data = run_stress_benchmark(out_path)
    print(f"=== STRESS TEST BENCHMARK ({data['dataset']['h1_bars']} H1 bars / {data['dataset']['m15_bars']} M15 bars) ===")
    print(f"Regimes ({len(data['dataset']['regimes'])}): " + " | ".join(data["dataset"]["regimes"]))
    print("-" * 86)
    for r in data["presets"]:
        print(
            f"{r['name']:50s} | End=${r['final_balance']:7.2f} ({r['return_pct']:+6.2f}%) | "
            f"Tr={r['total_trades']:2d} (W={r['wins']} L={r['losses']} WR={r['winrate_pct']:5.1f}% PF={r['profit_factor']:4.2f}) | "
            f"DD={r['max_drawdown_pct']:4.2f}% | 1stT={r['canceled_first_touch']} Dik={r['canceled_dikentutin']} SW={r['sideways_blocked_bars']}"
        )
    print("-" * 86)
    ga = data["guardrail_audit"]
    print(f"Guardrail Audit: Spread Spike 120pts -> Trades={ga['spread_spike_120pts_trades']} (Expected 0) | Strict Daily Guard Hits={ga['strict_daily_guard_hits']}")
    print(f"Saved JSON to {out_path}")


if __name__ == "__main__":
    main()
