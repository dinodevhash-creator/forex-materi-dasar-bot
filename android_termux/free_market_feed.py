"""Free public market data feeds for Android Termux (Rp0, zero pip deps, no MetaApi required).
Supports:
  1. TwelveData Free API (exact Spot XAU/USD — 800 free requests/day, no credit card)
  2. Yahoo Finance (GC=F Gold Futures — zero API key fallback)
"""

import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

from python_engine.strategy.models import Bar, SymbolSpec

USER_AGENT = "Mozilla/5.0 (Linux; Android 13) MasWaBot/1.0"


def parse_twelvedata_values(rows: List[Dict[str, Any]]) -> List[Bar]:
    """Parse TwelveData /time_series JSON values into chronological Bars."""
    bars: List[Bar] = []
    for r in rows:
        dt_str = str(r["datetime"]).strip()
        ts = int(datetime.strptime(dt_str[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp())
        bars.append(Bar(ts, float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])))
    bars.sort(key=lambda b: b.time)
    return bars


def parse_yahoo_chart_json(data: Dict[str, Any]) -> List[Bar]:
    """Parse Yahoo Finance v8/finance/chart JSON into chronological Bars."""
    res = data.get("chart", {}).get("result") or []
    if not res:
        return []
    r0 = res[0]
    timestamps = r0.get("timestamp") or []
    quote = (r0.get("indicators", {}).get("quote") or [{}])[0]
    opens = quote.get("open") or []
    highs = quote.get("high") or []
    lows = quote.get("low") or []
    closes = quote.get("close") or []

    bars: List[Bar] = []
    for i, ts in enumerate(timestamps):
        if i >= len(opens) or opens[i] is None or highs[i] is None or lows[i] is None or closes[i] is None:
            continue
        bars.append(Bar(int(ts), round(float(opens[i]), 2), round(float(highs[i]), 2), round(float(lows[i]), 2), round(float(closes[i]), 2)))
    bars.sort(key=lambda b: b.time)
    return bars


class FreeMarketFeedClient:
    """Drop-in read-only broker adapter for FREE_SIGNAL mode on Termux Android (Rp0)."""

    def __init__(
        self,
        provider: str = "YAHOO",
        twelvedata_api_key: str = "",
        manual_equity: float = 660.0,
        currency: str = "USC",
        spread_points: int = 35,
        stops_level_points: int = 30,
    ):
        self.provider = provider.upper().strip()
        self.api_key = twelvedata_api_key.strip()
        if self.provider == "TWELVEDATA" and not self.api_key:
            self.provider = "YAHOO"
        self.equity = float(manual_equity)
        self.currency = currency.strip() or "USC"
        self.spread_points = int(spread_points)
        self.stops_level_points = int(stops_level_points)
        self._last_close = 0.0

    def set_manual_equity(self, amount: float) -> None:
        if amount > 0:
            self.equity = float(amount)

    def _get_json(self, url: str) -> Dict[str, Any]:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="GET")
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def get_account_info(self) -> Dict[str, Any]:
        return {
            "broker": f"FREE_FEED ({self.provider})",
            "server": "JunoMarkets-Cent-ManualExec",
            "balance": self.equity,
            "equity": self.equity,
            "currency": self.currency,
        }

    def get_positions(self) -> List[Dict[str, Any]]:
        return []

    def get_orders(self) -> List[Dict[str, Any]]:
        return []

    def get_candles(self, symbol: str, timeframe: str, limit: int = 120) -> List[Bar]:
        if self.provider == "TWELVEDATA":
            tf_map = {"1h": "1h", "15m": "15min", "5m": "5min"}
            interval = tf_map.get(timeframe, "15min")
            td_sym = "XAU/USD" if "XAU" in symbol.upper() or "GOLD" in symbol.upper() else symbol
            qs = urllib.parse.urlencode({
                "symbol": td_sym,
                "interval": interval,
                "outputsize": str(limit),
                "apikey": self.api_key,
            })
            data = self._get_json(f"https://api.twelvedata.com/time_series?{qs}")
            if data.get("status") == "error":
                raise RuntimeError(f"TwelveData error: {data.get('message', 'unknown')}")
            bars = parse_twelvedata_values(data.get("values") or [])
        else:
            tf_map = {"1h": ("60m", "1mo"), "15m": ("15m", "5d"), "5m": ("5m", "5d")}
            interval, rng = tf_map.get(timeframe, ("15m", "5d"))
            yf_sym = "GC=F" if ("XAU" in symbol.upper() or "GOLD" in symbol.upper()) else symbol
            url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(yf_sym, safe='')}?interval={interval}&range={rng}"
            data = self._get_json(url)
            bars = parse_yahoo_chart_json(data)[-limit:]

        if bars:
            self._last_close = bars[-1].close
        return bars

    def get_symbol_price(self, symbol: str) -> Tuple[float, float]:
        if self._last_close <= 0:
            self.get_candles(symbol, "15m", 5)
        bid = round(self._last_close, 2)
        ask = round(bid + self.spread_points * 0.01, 2)
        return bid, ask

    def get_symbol_spec(self, symbol: str) -> SymbolSpec:
        return SymbolSpec(
            name=symbol,
            digits=2,
            point=0.01,
            tick_size=0.01,
            tick_value=1.0,  # Akun Cent: 1 lot * 1 point = 1 USC (0.01 lot * 400 pts = 4 USC = $0.04)
            min_lot=0.01,
            max_lot=100.0,
            lot_step=0.01,
            spread_points=self.spread_points,
            stops_level_points=self.stops_level_points,
        )

    def test_connection(self, symbol: str) -> Dict[str, Any]:
        try:
            h1 = self.get_candles(symbol, "1h", 60)
            m15 = self.get_candles(symbol, "15m", 60)
            if not h1 or not m15:
                return {"ok": False, "error": f"Feed {self.provider} mengembalikan data kosong (pasar mungkin libur/tutup)."}
            bid, ask = self.get_symbol_price(symbol)
            spec = self.get_symbol_spec(symbol)
            return {
                "ok": True,
                "broker": f"FREE_FEED ({self.provider})",
                "server": "Tanpa MetaApi (Rp0)",
                "balance": self.equity,
                "equity": self.equity,
                "currency": self.currency,
                "symbol": symbol,
                "bid": bid,
                "ask": ask,
                "spread_points": spec.spread_points,
                "tick_size": spec.tick_size,
                "tick_value": spec.tick_value,
                "stops_level_points": spec.stops_level_points,
                "h1_bars": len(h1),
                "m15_bars": len(m15),
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
