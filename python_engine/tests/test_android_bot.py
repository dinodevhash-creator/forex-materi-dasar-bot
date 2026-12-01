"""Tests for Android Termux bot runner, PaperMetaApiClient, Telegram alerts, and remote commands."""

import unittest

from android_termux.metaapi_client import PaperMetaApiClient
from android_termux.notifier import AndroidTelegramNotifier
from android_termux.termux_bot import TermuxMasWaRunner, run_replay_trial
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


if __name__ == "__main__":
    unittest.main()
