"""Tests for Android Termux bot runner, PaperMetaApiClient, Telegram alerts, and remote commands."""

import pathlib
import tempfile
import unittest

from android_termux.metaapi_client import PaperMetaApiClient, find_gold_symbols
from android_termux.notifier import AndroidTelegramNotifier
from android_termux.setup_wizard import save_config_env
from android_termux.termux_bot import TermuxMasWaRunner, load_env_file, run_connection_check, run_replay_trial
from python_engine.run_verification import build_multi_regime_xauusd_scenario
from python_engine.strategy.models import BotConfig, SymbolSpec, ZoneOption


class FakeCommandNotifier(AndroidTelegramNotifier):
    def __init__(self, queued_commands):
        super().__init__(dry_log_only=True)
        self._queue = list(queued_commands)

    def poll_commands(self):
        cmds = list(self._queue)
        self._queue.clear()
        return cmds


class TestAndroidTermuxBot(unittest.TestCase):
    def test_replay_trial_end_to_end(self):
        cfg = BotConfig(zone_option=ZoneOption.OPT1_SPLIT_2, use_fibo_filter=True)
        notifier = AndroidTelegramNotifier(dry_log_only=True)
        res = run_replay_trial(cfg, notifier)

        self.assertGreater(res["final_balance"], res["initial_balance"])
        self.assertEqual(len(res["closed_trades"]), 2)
        self.assertGreaterEqual(res["stats"]["orders_placed"], 4)  # 2 Split-2 setups = 4 legs placed
        self.assertEqual(res["stats"]["canceled_first_touch"], 2)  # Leg 2 auto-canceled on both setups
        self.assertGreater(res["stats"]["sideways_skips"], 100)
        self.assertTrue(any("BUY LIMIT SPLIT-2" in m for m in notifier.sent_history))
        self.assertTrue(any("SELL LIMIT SPLIT-2" in m for m in notifier.sent_history))
        self.assertTrue(any("Auto-Cancel First Touch" in m for m in notifier.sent_history))

    def test_dry_run_never_sends_orders_to_broker(self):
        spec = SymbolSpec()
        paper = PaperMetaApiClient(spec, initial_balance=1000.0)
        notifier = AndroidTelegramNotifier(dry_log_only=True)
        runner = TermuxMasWaRunner(paper, notifier, "XAUUSD", BotConfig(), execute_orders=False)
        h1_bars, m15_bars = build_multi_regime_xauusd_scenario()
        h1_ptr = 0
        for idx in range(25, len(m15_bars)):
            while h1_ptr + 1 < len(h1_bars) and h1_bars[h1_ptr + 1].time <= m15_bars[idx].time:
                h1_ptr += 1
            paper.feed_bar(h1_bars[: h1_ptr + 1], m15_bars[max(0, idx - 120) : idx + 1])
            runner.run_cycle()

        self.assertEqual(len(paper.orders), 0)
        self.assertEqual(len(paper.positions), 0)
        self.assertGreaterEqual(runner.stats["orders_placed"], 2)  # Signals generated & notified!

    def test_telegram_pause_resume_and_cancelall_commands(self):
        spec = SymbolSpec()
        paper = PaperMetaApiClient(spec, initial_balance=1000.0)
        h1_bars, m15_bars = build_multi_regime_xauusd_scenario()
        paper.feed_bar(h1_bars[:20], m15_bars[:80])
        paper.place_limit_order("XAUUSD", True, 0.01, 4630.0, 4625.0, 4640.0, "TEST|L1")
        self.assertEqual(len(paper.get_orders()), 1)

        notifier = FakeCommandNotifier(["/pause", "/cancelall"])
        runner = TermuxMasWaRunner(paper, notifier, "XAUUSD", BotConfig(), execute_orders=True)
        status = runner.run_cycle()
        self.assertEqual(status, "PAUSED")
        self.assertTrue(runner.paused)
        self.assertEqual(len(paper.get_orders()), 0)

        notifier._queue.append("/resume")
        runner.handle_remote_commands()
        self.assertFalse(runner.paused)

    def test_find_gold_symbols_ranking(self):
        broker_syms = ["EURUSD", "GBPUSD", "GOLDm", "XAUUSDs", "XAUUSDc", "XAUUSD", "BTCUSD"]
        found = find_gold_symbols(broker_syms)
        self.assertEqual(found[0], "XAUUSD")
        self.assertIn("XAUUSDs", found)
        self.assertIn("XAUUSDc", found)
        self.assertIn("GOLDm", found)
        self.assertNotIn("EURUSD", found)

    def test_setup_wizard_config_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "config.env"
            save_config_env(p, {
                "RUN_MODE": "DRY_RUN",
                "METAAPI_TOKEN": "tok_123",
                "METAAPI_ACCOUNT_ID": "acc_456",
                "METAAPI_REGION": "london",
                "SYMBOL": "XAUUSDs",
                "RISK_PERCENT": "1.0",
                "ZONE_OPTION": "1",
                "USE_FIBO_FILTER": "true",
                "TELEGRAM_BOT_TOKEN": "111:AAA",
                "TELEGRAM_CHAT_ID": "99999",
            })
            loaded = load_env_file(p)
            self.assertEqual(loaded["METAAPI_REGION"], "london")
            self.assertEqual(loaded["SYMBOL"], "XAUUSDs")
            self.assertEqual(loaded["RUN_MODE"], "DRY_RUN")
            self.assertEqual(loaded["TELEGRAM_CHAT_ID"], "99999")

    def test_connection_check_diagnostics(self):
        spec = SymbolSpec()
        paper = PaperMetaApiClient(spec, initial_balance=1000.0)
        h1_bars, m15_bars = build_multi_regime_xauusd_scenario()
        paper.feed_bar(h1_bars[:24], m15_bars[:96])
        notifier = AndroidTelegramNotifier(dry_log_only=True)
        res = run_connection_check(paper, notifier, "XAUUSD", BotConfig())
        self.assertTrue(res["ok"])
        self.assertEqual(res["bias"], "UPTREND")
        self.assertTrue(any("Hasil Diagnosa (--check)" in m for m in notifier.sent_history))

    def test_free_feed_parsers_and_saldo_command(self):
        from android_termux.free_market_feed import FreeMarketFeedClient, parse_twelvedata_values, parse_yahoo_chart_json

        td = parse_twelvedata_values([
            {"datetime": "2026-11-30 10:00:00", "open": "4640.0", "high": "4645.0", "low": "4638.0", "close": "4644.0"},
            {"datetime": "2026-11-30 09:00:00", "open": "4635.0", "high": "4641.0", "low": "4634.0", "close": "4640.0"},
        ])
        self.assertEqual(len(td), 2)
        self.assertLess(td[0].time, td[1].time)

        yf = parse_yahoo_chart_json({
            "chart": {"result": [{
                "timestamp": [1700000000, 1700003600],
                "indicators": {"quote": [{"open": [4630.0, 4635.0], "high": [4636.0, 4642.0], "low": [4629.0, 4634.0], "close": [4635.0, 4641.0]}]},
            }]}
        })
        self.assertEqual(len(yf), 2)
        self.assertEqual(yf[1].close, 4641.0)

        feed = FreeMarketFeedClient(provider="YAHOO", manual_equity=660.0, currency="USC")
        notifier = FakeCommandNotifier(["/saldo", "/saldo 1200", "/help"])
        runner = TermuxMasWaRunner(feed, notifier, "XAUUSD", BotConfig(max_lot_hard_cap=0.02), execute_orders=False, signal_label="FREE-SIGNAL")
        runner.handle_remote_commands()
        self.assertEqual(feed.equity, 1200.0)
        self.assertTrue(any("Info Saldo (/saldo)" in m for m in notifier.sent_history))
        self.assertTrue(any("Saldo Diperbarui (/saldo)" in m for m in notifier.sent_history))
        self.assertTrue(any("Daftar Perintah Telegram" in m for m in notifier.sent_history))

        # Test /scan instant check against paper broker
        paper = PaperMetaApiClient(SymbolSpec(), initial_balance=660.0)
        h1_bars, m15_bars = build_multi_regime_xauusd_scenario()
        paper.feed_bar(h1_bars[:24], m15_bars[:96])
        scan_notifier = FakeCommandNotifier(["/scan"])
        scan_runner = TermuxMasWaRunner(paper, scan_notifier, "XAUUSD", BotConfig(), execute_orders=False)
        scan_runner.handle_remote_commands()
        self.assertTrue(any("Hasil Diagnosa (--check)" in m for m in scan_notifier.sent_history))


if __name__ == "__main__":
    unittest.main()
