#!/usr/bin/env python3
"""CSV Backtest CLI for real MT5 / TradingView exported OHLC data (H1 + M15)."""

import argparse
import csv
import pathlib
import sys
from datetime import datetime, timezone
from typing import List

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from python_engine.backtester import MasWaBacktester
from python_engine.strategy.models import Bar, BotConfig, EntryStyle, SymbolSpec, ZoneOption


def _parse_timestamp(raw: str) -> int:
    raw = raw.strip()
    if raw.isdigit():
        return int(raw)
    for fmt in (
        "%Y.%m.%d %H:%M:%S",
        "%Y.%m.%d %H:%M",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%dT%H:%M:%SZ",
    ):
        try:
            return int(datetime.strptime(raw, fmt).replace(tzinfo=timezone.utc).timestamp())
        except ValueError:
            continue
    return int(datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp())


def load_ohlc_csv(path: pathlib.Path) -> List[Bar]:
    """Load MT5 tab/comma CSV (<DATE>,<TIME>,<OPEN>,<HIGH>,<LOW>,<CLOSE>) or TradingView CSV (time,open,high,low,close)."""
    text = path.read_text(encoding="utf-8-sig")
    dialect = csv.Sniffer().sniff(text[:2048], delimiters=",;\t")
    rows = list(csv.DictReader(text.splitlines(), dialect=dialect))
    bars: List[Bar] = []

    for r in rows:
        norm = {k.strip().lower().strip("<>"): v.strip() for k, v in r.items() if k}
        if "date" in norm and "time" in norm:
            ts = _parse_timestamp(f"{norm['date']} {norm['time']}")
        elif "time" in norm:
            ts = _parse_timestamp(norm["time"])
        elif "datetime" in norm:
            ts = _parse_timestamp(norm["datetime"])
        else:
            raise ValueError(f"Kolom waktu tidak dikenali: {list(norm.keys())}")

        bars.append(
            Bar(
                time=ts,
                open=float(norm["open"]),
                high=float(norm["high"]),
                low=float(norm["low"]),
                close=float(norm["close"]),
            )
        )
    bars.sort(key=lambda b: b.time)
    return bars


def main():
    p = argparse.ArgumentParser(description="Backtest MasWa Materi Dasar Bot menggunakan data CSV H1 & M15")
    p.add_argument("--h1", required=True, help="Path file CSV H1 (MT5 atau TradingView)")
    p.add_argument("--m15", required=True, help="Path file CSV M15 (MT5 atau TradingView)")
    p.add_argument("--balance", type=float, default=1000.0)
    p.add_argument("--risk", type=float, default=1.0)
    p.add_argument("--spread", type=int, default=24, help="Spread dalam points (default 24 untuk XAUUSD)")
    p.add_argument("--zone-option", type=int, default=1, choices=[1, 2, 3, 4])
    p.add_argument("--no-fibo", action="store_true", help="Matikan filter Fibo 0.618-0.786")
    p.add_argument("--conservative", action="store_true", help="Gunakan konfirmasi close Hammer/Shooting Star")
    args = p.parse_args()

    h1_bars = load_ohlc_csv(pathlib.Path(args.h1))
    m15_bars = load_ohlc_csv(pathlib.Path(args.m15))
    spec = SymbolSpec(spread_points=args.spread)
    cfg = BotConfig(
        risk_percent=args.risk,
        zone_option=ZoneOption(args.zone_option),
        use_fibo_filter=not args.no_fibo,
        entry_style=EntryStyle.CONSERVATIVE_CANDLE if args.conservative else EntryStyle.LIMIT_REVERSAL,
    )
    rep = MasWaBacktester(spec, cfg, initial_balance=args.balance).run(h1_bars, m15_bars)
    print(f"Loaded H1={len(h1_bars)} bars, M15={len(m15_bars)} bars")
    print(f"Saldo     : ${rep.initial_balance:.2f} -> ${rep.final_balance:.2f} ({rep.return_pct:+.2f}%)")
    print(f"Trades    : {rep.total_trades} (Win={rep.wins}, Loss={rep.losses}, Winrate={rep.winrate_pct}%, PF={rep.profit_factor})")
    print(f"Max DD    : {rep.max_drawdown_pct}% | Sideways Blocked={rep.sideways_blocked_bars}")
    print(f"Cancels   : FirstTouch={rep.canceled_first_touch}, Dikentutin={rep.canceled_dikentutin}, DailyGuard={rep.daily_guard_hits}")


if __name__ == "__main__":
    main()
