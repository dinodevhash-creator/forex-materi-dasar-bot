#!/usr/bin/env python3
"""Interactive Android Termux Setup Wizard — Supports Mode 1: FREE_SIGNAL (Rp0, No MetaApi) & Mode 2: MetaApi Auto-Trade."""

import pathlib
import sys
from typing import Dict

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from android_termux.free_market_feed import FreeMarketFeedClient
from android_termux.metaapi_client import MetaApiClient, detect_account_region, find_gold_symbols
from android_termux.notifier import AndroidTelegramNotifier
from android_termux.termux_bot import load_env_file

DEFAULT_ENV_PATH = pathlib.Path(__file__).parent / "config.env"


def format_config_env(values: Dict[str, str]) -> str:
    return (
        "# Dibuat otomatis oleh android_termux/setup_wizard.py\n"
        f"RUN_MODE={values.get('RUN_MODE', 'FREE_SIGNAL')}\n"
        f"DATA_PROVIDER={values.get('DATA_PROVIDER', 'YAHOO')}\n"
        f"TWELVEDATA_API_KEY={values.get('TWELVEDATA_API_KEY', '')}\n"
        f"MANUAL_EQUITY_USC={values.get('MANUAL_EQUITY_USC', '660.0')}\n"
        f"ACCOUNT_CURRENCY={values.get('ACCOUNT_CURRENCY', 'USC')}\n"
        f"METAAPI_TOKEN={values.get('METAAPI_TOKEN', '')}\n"
        f"METAAPI_ACCOUNT_ID={values.get('METAAPI_ACCOUNT_ID', '')}\n"
        f"METAAPI_REGION={values.get('METAAPI_REGION', 'new-york')}\n"
        f"SYMBOL={values.get('SYMBOL', 'XAUUSD')}\n"
        f"RISK_PERCENT={values.get('RISK_PERCENT', '1.0')}\n"
        f"MAX_LOT_HARD_CAP={values.get('MAX_LOT_HARD_CAP', '0.02')}\n"
        f"MIN_SL_POINTS={values.get('MIN_SL_POINTS', '400')}\n"
        f"MIN_RR={values.get('MIN_RR', '1.5')}\n"
        f"ZONE_OPTION={values.get('ZONE_OPTION', '1')}\n"
        f"USE_FIBO_FILTER={values.get('USE_FIBO_FILTER', 'true')}\n"
        f"MAX_SPREAD_POINTS={values.get('MAX_SPREAD_POINTS', '80')}\n"
        f"DAILY_MAX_LOSS_PCT={values.get('DAILY_MAX_LOSS_PCT', '3.0')}\n"
        f"DAILY_MAX_SL_COUNT={values.get('DAILY_MAX_SL_COUNT', '3')}\n"
        f"POLL_SECONDS={values.get('POLL_SECONDS', '300')}\n"
        f"TELEGRAM_BOT_TOKEN={values.get('TELEGRAM_BOT_TOKEN', '')}\n"
        f"TELEGRAM_CHAT_ID={values.get('TELEGRAM_CHAT_ID', '')}\n"
        f"ENABLE_ANDROID_NOTIF={values.get('ENABLE_ANDROID_NOTIF', 'true')}\n"
    )


def save_config_env(path: pathlib.Path, values: Dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(format_config_env(values), encoding="utf-8")


def _ask(prompt: str, default: str = "", secret: bool = False) -> str:
    if default:
        hint = (default[:6] + "..." + default[-4:]) if (secret and len(default) > 12) else default
        val = input(f"{prompt} [{hint}]: ").strip()
        return val if val else default
    return input(f"{prompt}: ").strip()


def run_wizard(env_path: pathlib.Path = DEFAULT_ENV_PATH) -> None:
    print("=" * 56)
    print("  SETUP WIZARD — MASWA BOT (JUNO MARKETS CENT / TERMUX)")
    print("=" * 56)
    print("Pilih mode operasi:")
    print("  1. GRATIS Tanpa MetaApi (FREE_SIGNAL — Rekomendasi, Rp0!)")
    print("  2. MetaApi Cloud (DRY_RUN / METAAPI_AUTO)")
    choice = _ask("Pilihan (1 atau 2)", "1")

    existing = load_env_file(env_path)
    vals: Dict[str, str] = dict(existing)

    # 1. Telegram
    print("\n--- [1/3] Konfigurasi Bot Telegram ---")
    vals["TELEGRAM_BOT_TOKEN"] = _ask("Telegram Bot Token (dari @BotFather)", existing.get("TELEGRAM_BOT_TOKEN", ""), secret=True)
    vals["TELEGRAM_CHAT_ID"] = _ask("Telegram Chat ID Anda (dari @userinfobot)", existing.get("TELEGRAM_CHAT_ID", ""))

    if vals["TELEGRAM_BOT_TOKEN"] and vals["TELEGRAM_CHAT_ID"]:
        print("Mengirim pesan tes ke Telegram Anda...")
        tg = AndroidTelegramNotifier(vals["TELEGRAM_BOT_TOKEN"], vals["TELEGRAM_CHAT_ID"], enable_android_notif=False)
        ok_tg = tg.send("Tes Koneksi Setup Wizard", "Halo! Bot MasWa di Termux Android berhasil tersambung ke Telegram Anda.")
        print("  -> " + ("[OK] Pesan Telegram terkirim!" if ok_tg else "[WARN] Gagal kirim Telegram — pastikan sudah /start bot Anda."))

    if choice == "1":
        print("\n--- [2/3] Feed Harga XAU/USD GRATIS (Tanpa MetaApi) ---")
        print("  • TwelveData (twelvedata.com): GRATIS 800 req/hari, harga Spot XAU/USD akurat.")
        print("  • Yahoo Finance (GC=F): Kosongkan API key di bawah untuk langsung jalan tanpa daftar.")
        td_key = _ask("TwelveData Free API Key (kosongkan = pakai Yahoo GC=F)", existing.get("TWELVEDATA_API_KEY", ""), secret=True)
        vals["TWELVEDATA_API_KEY"] = td_key
        vals["DATA_PROVIDER"] = "TWELVEDATA" if td_key else "YAHOO"
        vals["MANUAL_EQUITY_USC"] = _ask("Saldo Akun Cent Juno saat ini dalam USC ($6.6 = 660)", existing.get("MANUAL_EQUITY_USC", "660.0"))
        vals["ACCOUNT_CURRENCY"] = "USC"
        vals["SYMBOL"] = "XAUUSD"
        vals["POLL_SECONDS"] = _ask("Interval scan (detik, 300 = 5 menit, hemat kuota gratis)", existing.get("POLL_SECONDS", "300"))
        vals["RUN_MODE"] = "FREE_SIGNAL"
    else:
        print("\n--- [2/3] Konfigurasi MetaApi (Juno Markets MT5 Cent) ---")
        vals["METAAPI_TOKEN"] = _ask("MetaApi API Token", existing.get("METAAPI_TOKEN", ""), secret=True)
        vals["METAAPI_ACCOUNT_ID"] = _ask("MetaApi Account ID", existing.get("METAAPI_ACCOUNT_ID", ""))
        detected_region = None
        if vals["METAAPI_TOKEN"] and vals["METAAPI_ACCOUNT_ID"]:
            detected_region, note = detect_account_region(vals["METAAPI_TOKEN"], vals["METAAPI_ACCOUNT_ID"])
            print(f"  -> {note}")
        vals["METAAPI_REGION"] = _ask("MetaApi Region", detected_region or existing.get("METAAPI_REGION", "new-york"))
        suggested_sym = existing.get("SYMBOL", "XAUUSD")
        if vals["METAAPI_TOKEN"] and vals["METAAPI_ACCOUNT_ID"]:
            try:
                client = MetaApiClient(vals["METAAPI_TOKEN"], vals["METAAPI_ACCOUNT_ID"], vals["METAAPI_REGION"])
                golds = find_gold_symbols(client.list_symbols())
                if golds:
                    print("Simbol emas broker:", ", ".join(golds[:6]))
                    suggested_sym = golds[0]
            except Exception as exc:
                print(f"  -> [WARN] Belum bisa baca simbol ({exc})")
        vals["SYMBOL"] = _ask("Simbol Trading Utama", suggested_sym)
        vals["POLL_SECONDS"] = existing.get("POLL_SECONDS", "60")
        vals["RUN_MODE"] = "DRY_RUN"

    print("\n--- [3/3] Parameter Strategi (Preset Aman Juno Cent $6.6 = 660 USC) ---")
    vals["RISK_PERCENT"] = _ask("Risk per setup (% Equity, rekomendasi 1.0)", existing.get("RISK_PERCENT", "1.0"))
    vals["MAX_LOT_HARD_CAP"] = _ask("Plafon Lot Pengaman (rekomendasi 0.02)", existing.get("MAX_LOT_HARD_CAP", "0.02"))
    vals["MAX_SPREAD_POINTS"] = _ask("Maks Spread (points, rekomendasi 80)", existing.get("MAX_SPREAD_POINTS", "80"))
    vals["ZONE_OPTION"] = _ask("Opsi Zona (1=Split 2 + Auto Fallback 0.01 Mid-Zone, 4=Mid-Zone)", existing.get("ZONE_OPTION", "1"))
    vals["USE_FIBO_FILTER"] = _ask("Filter Fibonacci 0.618-0.786? (true/false)", existing.get("USE_FIBO_FILTER", "true"))

    save_config_env(env_path, vals)
    print(f"\n[OK] Konfigurasi tersimpan ke: {env_path} (Mode: {vals['RUN_MODE']})")

    if vals["RUN_MODE"] == "FREE_SIGNAL":
        print(f"\nMenjalankan tes feed harga gratis ({vals['DATA_PROVIDER']})...")
        feed = FreeMarketFeedClient(vals["DATA_PROVIDER"], vals.get("TWELVEDATA_API_KEY", ""), float(vals["MANUAL_EQUITY_USC"]))
        diag = feed.test_connection(vals["SYMBOL"])
        if diag["ok"]:
            print(f"  [OK] Feed Aktif : {diag['broker']} | Bid={diag['bid']} | H1={diag['h1_bars']} bar | M15={diag['m15_bars']} bar")
            if vals["DATA_PROVIDER"] == "YAHOO":
                print("  [CATATAN] Yahoo GC=F adalah Gold Futures (bisa beda beberapa dolar vs Spot MT5 Juno). Untuk harga persis Spot, daftar API key gratis di twelvedata.com.")
        else:
            print(f"  [WARN] Tes feed gagal: {diag['error']}")
        print("\n=== JALANKAN DI TERMUX SEKARANG ===")
        print("  1. Cek Bias H1 & Lot : python3 android_termux/termux_bot.py --check")
        print("  2. Jalan Bot Sinyal  : python3 android_termux/termux_bot.py --mode FREE_SIGNAL")
        print("  (Update saldo kapan saja lewat chat Telegram: /saldo 700)")
    else:
        print("\n=== JALANKAN DI TERMUX SEKARANG ===")
        print("  1. Cek diagnosa : python3 android_termux/termux_bot.py --check")
        print("  2. Jalan DRY_RUN: python3 android_termux/termux_bot.py --mode DRY_RUN")


if __name__ == "__main__":
    run_wizard()
