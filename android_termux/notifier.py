"""Telegram & Android Termux native notifier (100% Python stdlib, zero pip deps)."""

import json
import shutil
import subprocess
import urllib.parse
import urllib.request
from typing import List, Optional, Tuple


class AndroidTelegramNotifier:
    def __init__(
        self,
        bot_token: str = "",
        chat_id: str = "",
        enable_android_notif: bool = True,
        dry_log_only: bool = False,
    ):
        self.bot_token = bot_token.strip()
        self.chat_id = chat_id.strip()
        self.enable_android_notif = enable_android_notif
        self.dry_log_only = dry_log_only
        self._last_update_id = 0
        self.sent_history: List[str] = []

    def send(self, title: str, body: str) -> bool:
        full_text = f"🤖 [MasWaBot] {title}\n{body}"
        self.sent_history.append(full_text)
        print(f"\n{'-' * 56}\n{full_text}\n{'-' * 56}", flush=True)

        if self.dry_log_only:
            return True

        ok_tg = True
        if self.bot_token and self.chat_id:
            ok_tg = self._send_telegram(full_text)

        if self.enable_android_notif and shutil.which("termux-notification"):
            try:
                subprocess.run(
                    ["termux-notification", "--title", f"MasWaBot: {title}", "--content", body[:240]],
                    timeout=5,
                    check=False,
                )
            except Exception:
                pass
        return ok_tg

    def _send_telegram(self, text: str) -> bool:
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        payload = urllib.parse.urlencode({"chat_id": self.chat_id, "text": text}).encode("utf-8")
        req = urllib.request.Request(url, data=payload, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status == 200
        except Exception as exc:
            print(f"[Telegram WARN] Gagal kirim pesan: {exc}", flush=True)
            return False

    def poll_commands(self) -> List[str]:
        """Poll Telegram remote commands (/status, /pause, /resume, /cancelall) from authorized chat_id."""
        if self.dry_log_only or not self.bot_token or not self.chat_id:
            return []
        url = f"https://api.telegram.org/bot{self.bot_token}/getUpdates?timeout=1&offset={self._last_update_id + 1}"
        cmds: List[str] = []
        try:
            with urllib.request.urlopen(url, timeout=6) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            for upd in data.get("result", []):
                self._last_update_id = max(self._last_update_id, int(upd.get("update_id", 0)))
                msg = upd.get("message", {})
                if str(msg.get("chat", {}).get("id", "")) != self.chat_id:
                    continue
                txt = (msg.get("text") or "").strip().lower()
                if txt.startswith("/"):
                    cmds.append(txt.split()[0])
        except Exception:
            pass
        return cmds
