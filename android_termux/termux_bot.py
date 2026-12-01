#!/usr/bin/env python3
"""MasWa Materi Dasar Bot for Android (Termux) — Supports REPLAY_TEST, DRY_RUN, and METAAPI_AUTO."""

import argparse
import os
import pathlib
import sys
import time
from typing import Any, Dict, List, Set

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from android_termux.free_market_feed import FreeMarketFeedClient
from android_termux.metaapi_client import MetaApiClient, PaperMetaApiClient
from android_termux.notifier import AndroidTelegramNotifier
from python_engine.run_verification import build_multi_regime_xauusd_scenario
from python_engine.strategy.engine import (
    allocate_position_lots,
    analyze_market_structure,
    calculate_fibo,
    compute_zone_order_levels,
    detect_candle_kecepit_zones,
    detect_snr_zones_h1,
    zone_matches_fibo,
)
from python_engine.strategy.models import BotConfig, SymbolSpec, TrendBias, ZoneOption


def load_env_file(path: pathlib.Path) -> Dict[str, str]:
    env: Dict[str, str] = {}
    if not path.exists():
        return env
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.split("#", 1)[0].strip()
    return env


class TermuxMasWaRunner:
    def __init__(
        self,
        broker: Any,
        notifier: AndroidTelegramNotifier,
        symbol: str,
        cfg: BotConfig,
        execute_orders: bool = False,
        signal_label: str = "",
    ):
        self.broker = broker
        self.notifier = notifier
        self.symbol = symbol
        self.cfg = cfg
        self.execute_orders = execute_orders
        self.signal_label = signal_label
        self.paused = False
        self.used_zones: Set[str] = set()
        self.tracked_orders: Dict[str, Dict[str, Any]] = {}
        self.stats = {
            "cycles": 0,
            "sideways_skips": 0,
            "orders_placed": 0,
            "canceled_first_touch": 0,
            "canceled_dikentutin": 0,
        }

    def handle_remote_commands(self) -> None:
        for raw_cmd in self.notifier.poll_commands():
            parts = raw_cmd.strip().split()
            if not parts:
                continue
            cmd = parts[0].lower()
            if cmd == "/pause":
                self.paused = True
                self.notifier.send("Bot Dijeda (/pause)", "Pemindaian entry baru dihentikan sementara. Kirim /resume untuk lanjut.")
            elif cmd == "/resume":
                self.paused = False
                self.notifier.send("Bot Dilanjutkan (/resume)", "Pemindaian strategi Mas Wa aktif kembali.")
            elif cmd == "/saldo" and hasattr(self.broker, "set_manual_equity"):
                cur = self.broker.get_account_info().get("currency", "USC")
                if len(parts) < 2:
                    self.notifier.send(
                        "Info Saldo (/saldo)",
                        f"Saldo acuan saat ini: {self.broker.equity:.2f} {cur}\n"
                        f"Untuk mengubah, kirim: /saldo 700 (contoh untuk 700 USC = $7.0)",
                    )
                    continue
                try:
                    new_eq = float(parts[1].replace(",", "."))
                    if new_eq > 0:
                        self.broker.set_manual_equity(new_eq)
                        spec = self.broker.get_symbol_spec(self.symbol)
                        sim = allocate_position_lots(new_eq, self.cfg.min_sl_points * spec.point, spec, self.cfg, self.cfg.zone_option == ZoneOption.OPT1_SPLIT_2)
                        self.notifier.send(
                            "Saldo Diperbarui (/saldo)",
                            f"Saldo acuan baru: {new_eq:.2f} {cur}\n"
                            f"Estimasi lot SL {self.cfg.min_sl_points}pts: {sim.total_lot:.2f} lot ({sim.message}, risk ~{sim.estimated_risk_money:.2f} {cur})",
                        )
                except ValueError:
                    self.notifier.send("Format /saldo Salah", "Contoh benar: /saldo 660 (untuk 660 USC = $6.6)")
            elif cmd == "/scan":
                try:
                    run_connection_check(self.broker, self.notifier, self.symbol, self.cfg)
                except Exception as exc:
                    self.notifier.send("Gagal /scan", str(exc))
            elif cmd == "/help":
                self.notifier.send(
                    "Daftar Perintah Telegram",
                    "/status - Cek status & saldo bot\n"
                    "/scan - Cek chart H1/M15 & Bias sekarang\n"
                    "/saldo 700 - Update saldo acuan (USC)\n"
                    "/pause - Jeda scan sinyal\n"
                    "/resume - Lanjutkan scan sinyal",
                )
            elif cmd == "/status":
                acc = self.broker.get_account_info()
                pos = self.broker.get_positions()
                ords = self.broker.get_orders()
                cur = acc.get("currency", "USD")
                mode_txt = "AUTO-TRADE" if self.execute_orders else (self.signal_label or "DRY-RUN")
                self.notifier.send(
                    "Status Bot",
                    f"Symbol: {self.symbol} | Mode: {mode_txt}\n"
                    f"Paused: {self.paused}\n"
                    f"Balance: {acc.get('balance')} {cur} | Equity: {acc.get('equity')} {cur}\n"
                    f"Posisi Aktif: {len(pos)} | Pending Order: {len(ords)}",
                )
            elif cmd == "/cancelall" and self.execute_orders:
                ords = self.broker.get_orders()
                for o in ords:
                    self.broker.cancel_order(str(o["id"]))
                self.tracked_orders.clear()
                self.notifier.send("Semua Pending Dihapus", f"Berhasil membatalkan {len(ords)} pending order.")

    def _manage_pending_rules(self, spec: SymbolSpec) -> None:
        """Modul 8: Auto-Cancel First Touch (Leg 2) & Dikentutin (30-40 pips)."""
        bid, ask = self.broker.get_symbol_price(self.symbol)
        active_orders = {str(o["id"]): o for o in self.broker.get_orders()}
        active_positions = self.broker.get_positions()

        for oid in list(self.tracked_orders.keys()):
            if oid not in active_orders:
                del self.tracked_orders[oid]
                continue
            tr = self.tracked_orders[oid]
            ref_px = ask if tr["is_buy"] else bid
            dist_pts = (
                (ref_px - tr["near_edge"]) / spec.point
                if tr["is_buy"]
                else (tr["near_edge"] - ref_px) / spec.point
            )
            tr["closest_pts"] = min(tr["closest_pts"], dist_pts)

            # Aturan 1: First Touch -> Leg 1 sudah aktif jadi posisi & harga memantul menjauh
            if tr["leg"] == 2:
                leg1_active = any((tr["zone_id"] + "|L1") in str(p.get("comment", "")) for p in active_positions)
                if leg1_active and dist_pts >= self.cfg.first_touch_away_points:
                    if self.execute_orders:
                        self.broker.cancel_order(oid)
                    del self.tracked_orders[oid]
                    self.stats["canceled_first_touch"] += 1
                    self.notifier.send(
                        "Auto-Cancel First Touch",
                        f"Leg 2 ({tr['zone_id']}) dihapus karena Leg 1 sudah aktif & harga memantul {dist_pts:.0f} pts.",
                    )
                    continue

            # Aturan 2: Dikentutin 35 pips
            if 0 < dist_pts <= self.cfg.near_zone_points:
                tr["approached"] = True
            if tr["approached"] and dist_pts >= self.cfg.dikentutin_points:
                if self.execute_orders:
                    self.broker.cancel_order(oid)
                del self.tracked_orders[oid]
                self.stats["canceled_dikentutin"] += 1
                self.notifier.send(
                    "Auto-Cancel Dikentutin",
                    f"Order {tr['zone_id']} dihapus (nyaris kena {tr['closest_pts']:.0f} pts, lalu menjauh {dist_pts:.0f} pts).",
                )

    def run_cycle(self) -> str:
        self.stats["cycles"] += 1
        self.handle_remote_commands()
        spec = self.broker.get_symbol_spec(self.symbol)
        self._manage_pending_rules(spec)

        if self.paused:
            return "PAUSED"

        if self.cfg.max_spread_points > 0 and spec.spread_points > self.cfg.max_spread_points:
            return f"SPREAD_BLOCKED ({spec.spread_points} > {self.cfg.max_spread_points})"

        positions = self.broker.get_positions()
        orders = self.broker.get_orders()
        if len(positions) >= self.cfg.max_open_positions or len(orders) >= self.cfg.max_pending_orders:
            return "EXPOSURE_LIMIT"

        h1_bars = self.broker.get_candles(self.symbol, "1h", 120)
        m15_bars = self.broker.get_candles(self.symbol, "15m", 120)

        st = analyze_market_structure(h1_bars, self.cfg)
        if not st.valid or st.bias == TrendBias.SIDEWAYS:
            self.stats["sideways_skips"] += 1
            return f"SIDEWAYS_SKIP ({st.reason})"

        snr_zones = detect_snr_zones_h1(h1_bars, self.cfg)
        fib = calculate_fibo(st)
        snd_zones = detect_candle_kecepit_zones(m15_bars, "M15", st.bias, self.cfg)
        is_buy = st.bias == TrendBias.UPTREND

        acc = self.broker.get_account_info()
        equity = float(acc.get("equity", acc.get("balance", 0.0)))
        bid, ask = self.broker.get_symbol_price(self.symbol)

        for z in snd_zones:
            if z.tag in self.used_zones:
                continue
            if self.cfg.use_fibo_filter and not zone_matches_fibo(z, fib, self.cfg.fibo_include_050):
                continue

            entry_near, entry_far, entry_mid, sl, tp = compute_zone_order_levels(z, snr_zones, is_buy, spec, self.cfg)
            min_gap = (spec.stops_level_points + 10) * spec.point
            if is_buy and entry_near >= ask - min_gap:
                continue
            if (not is_buy) and entry_near <= bid + min_gap:
                continue

            want_split = self.cfg.zone_option == ZoneOption.OPT1_SPLIT_2
            ref = entry_far if self.cfg.zone_option == ZoneOption.OPT3_FAR_EDGE else (
                entry_mid if self.cfg.zone_option == ZoneOption.OPT4_MID_ZONE else entry_near
            )
            alloc = allocate_position_lots(equity, abs(ref - sl), spec, self.cfg, want_split)
            if not alloc.valid:
                return f"LOT_SKIP ({alloc.message})"

            self.used_zones.add(z.tag)
            side = "BUY LIMIT" if is_buy else "SELL LIMIT"
            mode_lbl = "AUTO-EKSEKUSI MT5" if self.execute_orders else "DRY-RUN (SIMULASI)"
            cur = str(acc.get("currency", "USD"))

            if want_split and not alloc.used_single_fallback and alloc.leg2_lot > 0:
                if self.execute_orders:
                    r1 = self.broker.place_limit_order(self.symbol, is_buy, alloc.leg1_lot, entry_near, sl, tp, f"{z.tag}|L1")
                    r2 = self.broker.place_limit_order(self.symbol, is_buy, alloc.leg2_lot, entry_far, sl, tp, f"{z.tag}|L2")
                    self.tracked_orders[str(r1["orderId"])] = {
                        "zone_id": z.tag, "leg": 1, "is_buy": is_buy, "near_edge": entry_near, "approached": False, "closest_pts": 1e9
                    }
                    self.tracked_orders[str(r2["orderId"])] = {
                        "zone_id": z.tag, "leg": 2, "is_buy": is_buy, "near_edge": entry_near, "approached": False, "closest_pts": 1e9
                    }
                self.stats["orders_placed"] += 2
                self.notifier.send(
                    f"{side} SPLIT-2 [{mode_lbl}]",
                    f"Pair: {self.symbol} | Bias H1: {st.bias.name} ({st.reason})\n"
                    f"Zona: {z.tag} ({z.low:.2f} – {z.high:.2f}) | Fibo 0.618–0.786: VALID\n"
                    f"• Leg 1: {entry_near:.2f} ({alloc.leg1_lot:.2f} lot)\n"
                    f"• Leg 2: {entry_far:.2f} ({alloc.leg2_lot:.2f} lot)\n"
                    f"SL Gabungan: {sl:.2f} | TP (RR ≥ 1:{self.cfg.min_rr}): {tp:.2f}\n"
                    f"Equity: {equity:.2f} {cur} | Est. Risk: ~{alloc.estimated_risk_money:.2f} {cur}",
                )
                return f"PLACED_SPLIT2 ({z.tag})"
            else:
                px = entry_mid if alloc.used_single_fallback else (
                    entry_near if self.cfg.zone_option == ZoneOption.OPT2_FIRST_EDGE else (
                        entry_far if self.cfg.zone_option == ZoneOption.OPT3_FAR_EDGE else entry_mid
                    )
                )
                if self.execute_orders:
                    r1 = self.broker.place_limit_order(self.symbol, is_buy, alloc.leg1_lot, px, sl, tp, f"{z.tag}|S")
                    self.tracked_orders[str(r1["orderId"])] = {
                        "zone_id": z.tag, "leg": 0, "is_buy": is_buy, "near_edge": entry_near, "approached": False, "closest_pts": 1e9
                    }
                self.stats["orders_placed"] += 1
                self.notifier.send(
                    f"{side} SINGLE [{mode_lbl}]",
                    f"Pair: {self.symbol} | Bias H1: {st.bias.name}\n"
                    f"Zona: {z.tag} | Entry: {px:.2f} ({alloc.leg1_lot:.2f} lot)\n"
                    f"SL: {sl:.2f} | TP: {tp:.2f} ({alloc.message})\n"
                    f"Equity: {equity:.2f} {cur} | Est. Risk: ~{alloc.estimated_risk_money:.2f} {cur}",
                )
                return f"PLACED_SINGLE ({z.tag})"

        return "NO_SIGNAL"


def run_replay_trial(cfg: BotConfig, notifier: AndroidTelegramNotifier) -> Dict[str, Any]:
    """Run an end-to-end live-like replay trial through TermuxMasWaRunner + PaperMetaApiClient."""
    spec = SymbolSpec(name="XAUUSD", digits=2, point=0.01, tick_size=0.01, tick_value=1.0, spread_points=24)
    paper = PaperMetaApiClient(spec, initial_balance=1000.0)
    runner = TermuxMasWaRunner(paper, notifier, "XAUUSD", cfg, execute_orders=True)

    h1_bars, m15_bars = build_multi_regime_xauusd_scenario()
    h1_ptr = 0
    for idx in range(25, len(m15_bars)):
        while h1_ptr + 1 < len(h1_bars) and h1_bars[h1_ptr + 1].time <= m15_bars[idx].time:
            h1_ptr += 1
        events = paper.feed_bar(h1_bars[: h1_ptr + 1], m15_bars[max(0, idx - 120) : idx + 1])
        for ev in events:
            if ev["event"] == "TRIGGERED":
                notifier.send("Order Terpicu Aktif", f"{ev['symbol']} {ev['type']} {ev['volume']} lot @ {ev['openPrice']:.2f} ({ev['comment']})")
            elif ev["event"] == "CLOSED":
                notifier.send(
                    f"Posisi Ditutup [{ev['outcome']}]",
                    f"{ev['symbol']} {ev['comment']} @ {ev['closePrice']:.2f} | P/L: ${ev['pnl']:+.2f} | Balance: ${paper.balance:.2f}",
                )
        runner.run_cycle()

    return {
        "initial_balance": 1000.0,
        "final_balance": paper.balance,
        "closed_trades": paper.closed_trades,
        "stats": runner.stats,
    }


def run_connection_check(broker: Any, notifier: AndroidTelegramNotifier, symbol: str, cfg: BotConfig) -> Dict[str, Any]:
    """Run live connection + 1-cycle strategy diagnostic + Cent lot verification without placing orders."""
    diag = broker.test_connection(symbol) if hasattr(broker, "test_connection") else {"ok": True}
    if not diag.get("ok", True):
        return diag

    h1_bars = broker.get_candles(symbol, "1h", 120)
    m15_bars = broker.get_candles(symbol, "15m", 120)
    st = analyze_market_structure(h1_bars, cfg)
    snr = detect_snr_zones_h1(h1_bars, cfg)
    snd = detect_candle_kecepit_zones(m15_bars, "M15", st.bias, cfg) if st.bias != TrendBias.SIDEWAYS else []
    acc = broker.get_account_info()
    bid, ask = broker.get_symbol_price(symbol)
    spec = broker.get_symbol_spec(symbol)

    equity = float(acc.get("equity", acc.get("balance", 0.0)))
    cur = str(acc.get("currency", "USD"))
    sim_sl_price = cfg.min_sl_points * spec.point
    sim_alloc = allocate_position_lots(equity, sim_sl_price, spec, cfg, cfg.zone_option == ZoneOption.OPT1_SPLIT_2)

    summary = {
        "ok": True,
        "symbol": symbol,
        "currency": cur,
        "balance": acc.get("balance"),
        "equity": equity,
        "bid": bid,
        "ask": ask,
        "spread_points": spec.spread_points,
        "stops_level_points": spec.stops_level_points,
        "tick_value": spec.tick_value,
        "sim_lot": sim_alloc.total_lot,
        "sim_risk_money": round(sim_alloc.estimated_risk_money, 2),
        "sim_mode": sim_alloc.message,
        "bias": st.bias.name,
        "bias_reason": st.reason,
        "snr_count": len(snr),
        "snd_fresh_count": len(snd),
    }
    notifier.send(
        "Hasil Diagnosa (--check)",
        f"Pair: {symbol} | Bid: {bid} | Ask: {ask} | Spread: {spec.spread_points} pts | StopsLvl: {spec.stops_level_points} pts\n"
        f"Balance: {acc.get('balance')} {cur} | Equity: {equity} {cur} | TickVal: {spec.tick_value}\n"
        f"Simulasi Lot SL {cfg.min_sl_points}pts: {sim_alloc.total_lot:.2f} lot ({sim_alloc.message}) | Est. Rugi SL: {sim_alloc.estimated_risk_money:.2f} {cur}\n"
        f"Bias H1: {st.bias.name} ({st.reason}) | SNR: {len(snr)} | SND Fresh: {len(snd)}",
    )
    return summary


def _build_free_client(env: Dict[str, str]) -> FreeMarketFeedClient:
    return FreeMarketFeedClient(
        provider=env.get("DATA_PROVIDER", "YAHOO"),
        twelvedata_api_key=env.get("TWELVEDATA_API_KEY", ""),
        manual_equity=float(env.get("MANUAL_EQUITY_USC", "660.0")),
        currency=env.get("ACCOUNT_CURRENCY", "USC"),
    )


def main():
    parser = argparse.ArgumentParser(description="MasWa Materi Dasar Android Termux Bot")
    parser.add_argument("--env", default=str(pathlib.Path(__file__).parent / "config.env"), help="Path ke config.env")
    parser.add_argument("--mode", choices=["FREE_SIGNAL", "REPLAY_TEST", "DRY_RUN", "METAAPI_AUTO"], default=None)
    parser.add_argument("--check", action="store_true", help="Tes koneksi feed/MetaApi, Telegram, & status Bias H1 tanpa order")
    parser.add_argument("--once", action="store_true", help="Jalankan 1 siklus saja lalu berhenti")
    args = parser.parse_args()

    env = load_env_file(pathlib.Path(args.env))
    mode = (args.mode or env.get("RUN_MODE") or "FREE_SIGNAL").upper()

    cfg = BotConfig(
        risk_percent=float(env.get("RISK_PERCENT", "1.0")),
        max_lot_hard_cap=float(env.get("MAX_LOT_HARD_CAP", "0.02")),
        min_sl_points=int(env.get("MIN_SL_POINTS", "400")),
        min_rr=float(env.get("MIN_RR", "1.5")),
        zone_option=ZoneOption(int(env.get("ZONE_OPTION", "1"))),
        use_fibo_filter=env.get("USE_FIBO_FILTER", "true").lower() == "true",
        max_spread_points=int(env.get("MAX_SPREAD_POINTS", "80")),
        daily_max_loss_pct=float(env.get("DAILY_MAX_LOSS_PCT", "3.0")),
        daily_max_sl_count=int(env.get("DAILY_MAX_SL_COUNT", "3")),
    )

    notifier = AndroidTelegramNotifier(
        bot_token=env.get("TELEGRAM_BOT_TOKEN", ""),
        chat_id=env.get("TELEGRAM_CHAT_ID", ""),
        enable_android_notif=env.get("ENABLE_ANDROID_NOTIF", "true").lower() == "true",
        dry_log_only=(mode == "REPLAY_TEST" and not args.check),
    )

    symbol = env.get("SYMBOL", "XAUUSD")

    if args.check:
        if mode == "FREE_SIGNAL" or not env.get("METAAPI_TOKEN"):
            broker = _build_free_client(env)
        else:
            broker = MetaApiClient(env["METAAPI_TOKEN"], env["METAAPI_ACCOUNT_ID"], env.get("METAAPI_REGION", "new-york"))
        res = run_connection_check(broker, notifier, symbol, cfg)
        if not res.get("ok"):
            print(f"[ERROR] Diagnosa gagal: {res.get('error')}")
            sys.exit(1)
        print(f"[OK] Diagnosa selesai! Jalankan bot: python3 android_termux/termux_bot.py --mode {mode}")
        return

    if mode == "REPLAY_TEST":
        print("=== MENJALANKAN UJI COBA END-TO-END (REPLAY_TEST MODE) ===")
        res = run_replay_trial(cfg, notifier)
        print("\n=== RINGKASAN UJI COBA REPLAY ===")
        print(f"Saldo Awal -> Akhir : ${res['initial_balance']:.2f} -> ${res['final_balance']:.2f}")
        print(f"Total Closed Trades : {len(res['closed_trades'])}")
        print(f"Statistik Runner    : {res['stats']}")
        return

    if mode == "FREE_SIGNAL":
        broker = _build_free_client(env)
        poll_sec = int(env.get("POLL_SECONDS", "300"))
        runner = TermuxMasWaRunner(
            broker, notifier, symbol, cfg, execute_orders=False, signal_label=f"FREE-SIGNAL ({broker.provider})"
        )
        notifier.send(
            "Bot Sinyal Gratis Aktif",
            f"Feed: {broker.provider} | Pair: {symbol} | Saldo Acuan: {broker.equity:.2f} {broker.currency}\n"
            f"Risk: {cfg.risk_percent}% | Plafon Lot: {cfg.max_lot_hard_cap} | Fibo: {cfg.use_fibo_filter}\n"
            f"Perintah Telegram (respon ≤3 dtk): /status, /scan, /saldo 660, /pause, /resume, /help",
        )
    else:
        token = env.get("METAAPI_TOKEN", "")
        acc_id = env.get("METAAPI_ACCOUNT_ID", "")
        if not token or not acc_id:
            print("[ERROR] METAAPI_TOKEN & METAAPI_ACCOUNT_ID belum diisi. Gunakan --mode FREE_SIGNAL (gratis) atau jalankan setup_wizard.py")
            sys.exit(1)
        poll_sec = int(env.get("POLL_SECONDS", "60"))
        broker = MetaApiClient(token, acc_id, env.get("METAAPI_REGION", "new-york"))
        runner = TermuxMasWaRunner(broker, notifier, symbol, cfg, execute_orders=(mode == "METAAPI_AUTO"))
        notifier.send("Termux Bot Aktif", f"Mode: {mode} | Pair: {symbol} | Risk: {cfg.risk_percent}% | Fibo: {cfg.use_fibo_filter}")

    next_scan_at = 0.0
    print(f"[INFO] Bot berjalan! Perintah Telegram dicek tiap 3 detik | Scan chart tiap {poll_sec} detik (CTRL+C utk berhenti).", flush=True)
    try:
        while True:
            now_mono = time.monotonic()
            if now_mono >= next_scan_at:
                try:
                    status = runner.run_cycle()
                    next_scan_at = time.monotonic() + poll_sec
                    next_clock = time.strftime("%H:%M:%S", time.localtime(time.time() + poll_sec))
                    print(
                        f"[{time.strftime('%H:%M:%S')}] Cycle #{runner.stats['cycles']}: {status} "
                        f"| Scan berikutnya {next_clock} (Telegram realtime aktif)",
                        flush=True,
                    )
                except Exception as exc:
                    next_scan_at = time.monotonic() + min(poll_sec, 30)
                    print(f"[ERROR] Cycle gagal: {exc}", flush=True)
                if args.once:
                    break
            else:
                try:
                    runner.handle_remote_commands()
                except Exception:
                    pass
            time.sleep(3)
    except KeyboardInterrupt:
        print("\n[INFO] Bot dihentikan oleh pengguna (CTRL+C).", flush=True)


if __name__ == "__main__":
    main()
