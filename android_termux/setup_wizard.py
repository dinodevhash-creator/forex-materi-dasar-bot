#!/usr/bin/env python3
"""Interactive Android Termux Setup Wizard — No manual nano editing needed!
Auto-detects MetaApi region & broker XAUUSD suffix, tests Telegram & Demo MT5, and writes config.env safely.
"""

import pathlib
import sys
from typing import Dict

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from android_termux.metaapi_client import MetaApiClient, detect_account_region, find_gold_symbols
from android_termux.notifier import AndroidTelegramNotifier
from android_termux.termux_bot import load_env_file

DEFAULT_ENV_PATH = pathlib.Path(__file__).parent / "config.env"


def format_config_env(values: Dict[str, str]) -> str:
    """Serialize configuration dictionary into clean config.env content."""
    return (
        "# Dibuat otomatis oleh android_termux/setup_wizard.py\n"
        f"RUN_MODE={values.get('RUN_MODE', 'DRY_RUN')}\n"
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
        f"POLL_SECONDS={values.get('POLL_SECONDS', '60')}\n"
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
    print("Cukup paste token/ID Anda. Tekan Enter untuk memakai nilai default.\n")

    existing = load_env_file(env_path)
    vals: Dict[str, str] = dict(existing)

    # 1. Telegram
    print("--- [1/3] Konfigurasi Bot Telegram ---")
    vals["TELEGRAM_BOT_TOKEN"] = _ask("Telegram Bot Token (dari @BotFather)", existing.get("TELEGRAM_BOT_TOKEN", ""), secret=True)
    vals["TELEGRAM_CHAT_ID"] = _ask("Telegram Chat ID Anda (dari @userinfobot)", existing.get("TELEGRAM_CHAT_ID", ""))

    if vals["TELEGRAM_BOT_TOKEN"] and vals["TELEGRAM_CHAT_ID"]:
        print("Mengirim pesan tes ke Telegram Anda...")
        tg = AndroidTelegramNotifier(vals["TELEGRAM_BOT_TOKEN"], vals["TELEGRAM_CHAT_ID"], enable_android_notif=False)
        ok_tg = tg.send("Tes Koneksi Setup Wizard", "Halo! Bot MasWa Materi Dasar di Termux Android berhasil tersambung ke Telegram Anda.")
        print("  -> " + ("[OK] Pesan Telegram terkirim!" if ok_tg else "[WARN] Gagal kirim Telegram — cek Token/Chat ID atau sudah /start bot."))

    # 2. MetaApi (Juno Markets Cent / Demo MT5)
    print("\n--- [2/3] Konfigurasi MetaApi (Juno Markets MT5 Cent) ---")
    vals["METAAPI_TOKEN"] = _ask("MetaApi API Token", existing.get("METAAPI_TOKEN", ""), secret=True)
    vals["METAAPI_ACCOUNT_ID"] = _ask("MetaApi Account ID", existing.get("METAAPI_ACCOUNT_ID", ""))

    detected_region = None
    if vals["METAAPI_TOKEN"] and vals["METAAPI_ACCOUNT_ID"]:
        print("Mendeteksi region akun MetaApi secara otomatis...")
        detected_region, note = detect_account_region(vals["METAAPI_TOKEN"], vals["METAAPI_ACCOUNT_ID"])
        print(f"  -> {note}")
        if detected_region:
            print(f"  -> Region terdeteksi: {detected_region}")
    vals["METAAPI_REGION"] = _ask("MetaApi Region", detected_region or existing.get("METAAPI_REGION", "new-york"))

    # Auto-detect broker XAUUSD symbol
    suggested_sym = existing.get("SYMBOL", "XAUUSD")
    if vals["METAAPI_TOKEN"] and vals["METAAPI_ACCOUNT_ID"]:
        try:
            client = MetaApiClient(vals["METAAPI_TOKEN"], vals["METAAPI_ACCOUNT_ID"], vals["METAAPI_REGION"])
            print("Mencari nama simbol Emas/XAUUSD pada broker MT5 Anda...")
            syms = client.list_symbols()
            golds = find_gold_symbols(syms)
            if golds:
                print("Simbol emas yang ditemukan di broker Anda:")
                for idx, g in enumerate(golds[:8], start=1):
                    print(f"  {idx}. {g}")
                suggested_sym = golds[0]
            else:
                print("  -> Tidak menemukan simbol XAU/GOLD otomatis; silakan ketik manual sesuai tab Quote MT5.")
        except Exception as exc:
            print(f"  -> [WARN] Belum bisa membaca daftar simbol ({exc}). Pastikan status akun MetaApi sudah Connected/Deployed.")

    vals["SYMBOL"] = _ask("Simbol Trading Utama", suggested_sym)

    # 3. Parameter Strategi (Preset Aman Juno Markets Cent ~$6.6 = 660 USC)
    print("\n--- [3/3] Parameter Strategi (Preset Aman Juno Markets Cent) ---")
    vals["RISK_PERCENT"] = _ask("Risk per setup (% Equity, rekomendasi 1.0, maks 5.0)", existing.get("RISK_PERCENT", "1.0"))
    vals["MAX_LOT_HARD_CAP"] = _ask("Plafon Lot Maksimal Pengaman (rekomendasi 0.02 utk modal ~$6.6 Cent)", existing.get("MAX_LOT_HARD_CAP", "0.02"))
    vals["MAX_SPREAD_POINTS"] = _ask("Maks Spread Juno Cent (points, rekomendasi 80)", existing.get("MAX_SPREAD_POINTS", "80"))
    vals["ZONE_OPTION"] = _ask("Opsi Zona (1=Split 2 Entry Mas Wa + Auto Fallback 0.01 Mid-Zone, 4=Mid-Zone)", existing.get("ZONE_OPTION", "1"))
    vals["USE_FIBO_FILTER"] = _ask("Aktifkan Filter Fibonacci 0.618-0.786? (true/false)", existing.get("USE_FIBO_FILTER", "true"))
    vals["RUN_MODE"] = "DRY_RUN"  # Pengaman: selalu mulai dari DRY_RUN dulu!

    save_config_env(env_path, vals)
    print(f"\n[OK] Konfigurasi tersimpan ke: {env_path} (Mode aman: DRY_RUN)")

    # Final live diagnostic check if MetaApi creds supplied
    if vals["METAAPI_TOKEN"] and vals["METAAPI_ACCOUNT_ID"]:
        print("\nMenjalankan tes koneksi & verifikasi lot Akun Cent Juno Markets...")
        client = MetaApiClient(vals["METAAPI_TOKEN"], vals["METAAPI_ACCOUNT_ID"], vals["METAAPI_REGION"])
        diag = client.test_connection(vals["SYMBOL"])
        if diag["ok"]:
            print(f"  [OK] Broker/Server : {diag['broker']} / {diag['server']}")
            print(f"  [OK] Balance/Equity: {diag['balance']} / {diag['equity']} {diag['currency']}")
            print(f"  [OK] {diag['symbol']} Live : Bid={diag['bid']} | Ask={diag['ask']} | Spread={diag['spread_points']} pts | StopsLvl={diag['stops_level_points']} pts")
            print(f"  [OK] TickSize/Val  : {diag['tick_size']} / {diag['tick_value']} {diag['currency']} | H1={diag['h1_bars']} M15={diag['m15_bars']}")
        else:
            print(f"  [ERROR] Koneksi MetaApi gagal: {diag['error']}")
            print("  Tips: pastikan status akun di app.metaapi.cloud sudah 'Connected' dan nama SYMBOL persis seperti di MT5.")

    print("\n=== LANGKAH SELANJUTNYA DI TERMUX ===")
    print("  1. Cek diagnosa & simulasi lot : python3 android_termux/termux_bot.py --check")
    print("  2. Jalan DRY_RUN 1-2 hari      : python3 android_termux/termux_bot.py --mode DRY_RUN")
    print("  3. Aktifkan Auto-Trade Cent    : python3 android_termux/termux_bot.py --mode METAAPI_AUTO")


if __name__ == "__main__":
    run_wizard()
