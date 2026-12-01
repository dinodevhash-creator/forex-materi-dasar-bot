"""MetaApi REST client (pure stdlib) + Paper/Dry-Run simulator for Android Termux auto-execution."""

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from python_engine.strategy.models import Bar, SymbolSpec


PROVISIONING_BASE = "https://mt-provisioning-api-v1.agiliumtrade.agiliumtrade.ai/users/current/accounts"


def find_gold_symbols(symbols: List[str]) -> List[str]:
    """Filter and rank broker gold/XAUUSD symbols (handles suffixes like XAUUSDs, XAUUSDm, XAUUSDc, GOLD)."""
    matches = []
    for sym in symbols:
        up = sym.upper()
        if "XAU" in up or up.startswith("GOLD"):
            matches.append(sym)

    def rank(s: str) -> Tuple[int, int, str]:
        up = s.upper()
        if up == "XAUUSD":
            return (0, len(s), s)
        if up.startswith("XAUUSD"):
            return (1, len(s), s)
        if up == "GOLD":
            return (2, len(s), s)
        return (3, len(s), s)

    matches.sort(key=rank)
    return matches


def detect_account_region(token: str, account_id: str) -> Tuple[Optional[str], str]:
    """Query MetaApi provisioning API to auto-detect the account's exact region (e.g. new-york, london, singapore)."""
    url = f"{PROVISIONING_BASE}/{urllib.parse.quote(account_id.strip(), safe='')}"
    req = urllib.request.Request(
        url,
        headers={"auth-token": token.strip(), "Content-Type": "application/json"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        region = data.get("region")
        state = data.get("state", "UNKNOWN")
        conn = data.get("connectionStatus", "UNKNOWN")
        if region:
            return str(region), f"OK (state={state}, status={conn})"
        return None, "Field region tidak ditemukan di respons MetaApi."
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return None, f"HTTP {e.code}: METAAPI_TOKEN tidak valid atau belum memiliki izin akses."
        if e.code == 404:
            return None, "HTTP 404: METAAPI_ACCOUNT_ID tidak ditemukan di akun MetaApi Anda."
        return None, f"HTTP {e.code}: {e.reason}"
    except Exception as exc:
        return None, f"Gagal menghubungi MetaApi Provisioning API: {exc}"


class MetaApiClient:
    """Connects Termux Android directly to any MT5 Demo/Cent/Live account via MetaApi Cloud REST API."""

    def __init__(self, token: str, account_id: str, region: str = "new-york"):
        self.token = token.strip()
        self.account_id = account_id.strip()
        self.region = region.strip() or "new-york"
        self.client_base = f"https://mt-client-api-v1.{self.region}.agiliumtrade.ai/users/current/accounts/{self.account_id}"
        self.market_base = f"https://mt-market-data-client-api-v1.{self.region}.agiliumtrade.ai/users/current/accounts/{self.account_id}"

    def _request(self, url: str, method: str = "GET", body: Optional[Dict[str, Any]] = None) -> Any:
        headers = {"auth-token": self.token, "Content-Type": "application/json"}
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8")[:240]
            except Exception:
                pass
            raise RuntimeError(f"MetaApi HTTP {e.code} ({e.reason}): {err_body}") from e

    def get_account_info(self) -> Dict[str, Any]:
        return self._request(f"{self.client_base}/account-information")

    def list_symbols(self) -> List[str]:
        rows = self._request(f"{self.client_base}/symbols")
        return [str(x) for x in rows] if isinstance(rows, list) else []

    def get_symbol_price_raw(self, symbol: str) -> Dict[str, Any]:
        q = urllib.parse.quote(symbol, safe="")
        return self._request(f"{self.client_base}/symbols/{q}/current-price")

    def get_symbol_price(self, symbol: str) -> Tuple[float, float]:
        data = self.get_symbol_price_raw(symbol)
        return float(data["bid"]), float(data["ask"])

    def get_symbol_spec(self, symbol: str) -> SymbolSpec:
        q = urllib.parse.quote(symbol, safe="")
        s = self._request(f"{self.client_base}/symbols/{q}/specification")
        p = self.get_symbol_price_raw(symbol)
        bid, ask = float(p["bid"]), float(p["ask"])
        digits = int(s.get("digits", 2))
        point = 10.0 ** (-digits)
        tick_size = float(s.get("tickSize", point))
        contract = float(s.get("contractSize", 100.0))
        # Prioritaskan lossTickValue dari /current-price (dihitung MT5 dlm mata uang akun USC/USD!)
        raw_tv = p.get("lossTickValue") or p.get("profitTickValue") or s.get("tickValue")
        tick_value = float(raw_tv) if (raw_tv is not None and float(raw_tv) > 0) else (contract * tick_size)
        spread_pts = int(round((ask - bid) / point)) if point > 0 else 24
        stops_lvl = int(s.get("stopsLevel", 30) or 30)
        return SymbolSpec(
            name=symbol,
            digits=digits,
            point=point,
            tick_size=tick_size,
            tick_value=tick_value,
            min_lot=float(s.get("minVolume", 0.01)),
            max_lot=float(s.get("maxVolume", 100.0)),
            lot_step=float(s.get("volumeStep", 0.01)),
            spread_points=max(0, spread_pts),
            stops_level_points=max(stops_lvl, 30),
        )

    def get_candles(self, symbol: str, timeframe: str, limit: int = 120) -> List[Bar]:
        """timeframe: '1h', '15m', '5m'."""
        q = urllib.parse.quote(symbol, safe="")
        url = f"{self.market_base}/historical-market-data/symbols/{q}/timeframes/{timeframe}/candles?limit={limit}"
        rows = self._request(url)
        bars: List[Bar] = []
        for r in rows:
            ts_str = r["time"].replace("Z", "+00:00")
            ts = int(datetime.fromisoformat(ts_str).timestamp())
            bars.append(Bar(ts, float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])))
        bars.sort(key=lambda b: b.time)
        return bars

    def get_positions(self) -> List[Dict[str, Any]]:
        return self._request(f"{self.client_base}/positions")

    def get_orders(self) -> List[Dict[str, Any]]:
        return self._request(f"{self.client_base}/orders")

    def place_limit_order(
        self,
        symbol: str,
        is_buy: bool,
        volume: float,
        open_price: float,
        sl: float,
        tp: float,
        comment: str,
        magic: int = 20260531,
    ) -> Dict[str, Any]:
        payload = {
            "actionType": "ORDER_TYPE_BUY_LIMIT" if is_buy else "ORDER_TYPE_SELL_LIMIT",
            "symbol": symbol,
            "volume": round(volume, 2),
            "openPrice": open_price,
            "stopLoss": sl,
            "takeProfit": tp,
            "comment": comment[:31],
            "magic": magic,
        }
        return self._request(f"{self.client_base}/trade", method="POST", body=payload)

    def cancel_order(self, order_id: str) -> Dict[str, Any]:
        payload = {"actionType": "ORDER_CANCEL", "orderId": str(order_id)}
        return self._request(f"{self.client_base}/trade", method="POST", body=payload)

    def test_connection(self, symbol: str) -> Dict[str, Any]:
        """Run end-to-end diagnostic check against MetaApi account & target symbol."""
        try:
            acc = self.get_account_info()
            spec = self.get_symbol_spec(symbol)
            bid, ask = self.get_symbol_price(symbol)
            h1 = self.get_candles(symbol, "1h", 50)
            m15 = self.get_candles(symbol, "15m", 50)
            return {
                "ok": True,
                "broker": acc.get("broker", "-"),
                "server": acc.get("server", "-"),
                "balance": acc.get("balance", 0.0),
                "equity": acc.get("equity", 0.0),
                "currency": acc.get("currency", "USD"),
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


class PaperMetaApiClient:
    """Drop-in dry-run / replay paper-trading broker mirroring MetaApiClient 1-to-1 for safe trial runs."""

    def __init__(self, spec: SymbolSpec, initial_balance: float = 1000.0):
        self.spec = spec
        self.balance = initial_balance
        self.equity = initial_balance
        self.h1_bars: List[Bar] = []
        self.m15_bars: List[Bar] = []
        self.current_bid = 0.0
        self.current_ask = 0.0
        self.orders: List[Dict[str, Any]] = []
        self.positions: List[Dict[str, Any]] = []
        self.closed_trades: List[Dict[str, Any]] = []
        self._next_id = 1001

    def feed_bar(self, h1_slice: List[Bar], m15_slice: List[Bar]) -> List[Dict[str, Any]]:
        """Advance paper broker by 1 M15 bar, filling pending orders & checking SL/TP."""
        self.h1_bars = h1_slice
        self.m15_bars = m15_slice
        bar = m15_slice[-1]
        spread = self.spec.spread_points * self.spec.point
        self.current_bid = bar.close
        self.current_ask = round(bar.close + spread, self.spec.digits)
        events: List[Dict[str, Any]] = []

        # 1. Check SL/TP on open positions
        still_open = []
        for p in self.positions:
            is_buy = p["type"] == "POSITION_TYPE_BUY"
            closed_px = None
            outcome = None
            if is_buy:
                if bar.low <= p["stopLoss"]:
                    closed_px, outcome = p["stopLoss"], "SL"
                elif bar.high >= p["takeProfit"]:
                    closed_px, outcome = p["takeProfit"], "TP"
            else:
                if bar.high + spread >= p["stopLoss"]:
                    closed_px, outcome = p["stopLoss"], "SL"
                elif bar.low + spread <= p["takeProfit"]:
                    closed_px, outcome = p["takeProfit"], "TP"

            if closed_px is not None:
                diff = (closed_px - p["openPrice"]) if is_buy else (p["openPrice"] - closed_px)
                pnl = (diff / self.spec.tick_size) * self.spec.tick_value * p["volume"]
                self.balance = round(self.balance + pnl, 2)
                rec = {**p, "closePrice": closed_px, "pnl": round(pnl, 2), "outcome": outcome}
                self.closed_trades.append(rec)
                events.append({"event": "CLOSED", **rec})
            else:
                still_open.append(p)
        self.positions = still_open

        # 2. Check pending order triggers
        still_ord = []
        for o in self.orders:
            is_buy = o["type"] == "ORDER_TYPE_BUY_LIMIT"
            triggered = (bar.low + spread <= o["openPrice"]) if is_buy else (bar.high >= o["openPrice"])
            if triggered:
                pos = {
                    "id": o["id"],
                    "symbol": o["symbol"],
                    "type": "POSITION_TYPE_BUY" if is_buy else "POSITION_TYPE_SELL",
                    "volume": o["volume"],
                    "openPrice": o["openPrice"],
                    "stopLoss": o["stopLoss"],
                    "takeProfit": o["takeProfit"],
                    "comment": o["comment"],
                }
                self.positions.append(pos)
                events.append({"event": "TRIGGERED", **pos})
            else:
                still_ord.append(o)
        self.orders = still_ord

        # 3. Update live equity
        flt = 0.0
        for p in self.positions:
            is_buy = p["type"] == "POSITION_TYPE_BUY"
            mark = self.current_bid if is_buy else self.current_ask
            diff = (mark - p["openPrice"]) if is_buy else (p["openPrice"] - mark)
            flt += (diff / self.spec.tick_size) * self.spec.tick_value * p["volume"]
        self.equity = round(self.balance + flt, 2)
        return events

    def get_account_info(self) -> Dict[str, Any]:
        return {"balance": self.balance, "equity": self.equity, "currency": "USD"}

    def get_symbol_price(self, symbol: str) -> Tuple[float, float]:
        return self.current_bid, self.current_ask

    def get_symbol_spec(self, symbol: str) -> SymbolSpec:
        return self.spec

    def get_candles(self, symbol: str, timeframe: str, limit: int = 120) -> List[Bar]:
        if timeframe == "1h":
            return self.h1_bars[-limit:]
        return self.m15_bars[-limit:]

    def get_positions(self) -> List[Dict[str, Any]]:
        return list(self.positions)

    def get_orders(self) -> List[Dict[str, Any]]:
        return list(self.orders)

    def place_limit_order(
        self,
        symbol: str,
        is_buy: bool,
        volume: float,
        open_price: float,
        sl: float,
        tp: float,
        comment: str,
        magic: int = 20260531,
    ) -> Dict[str, Any]:
        oid = str(self._next_id)
        self._next_id += 1
        order = {
            "id": oid,
            "symbol": symbol,
            "type": "ORDER_TYPE_BUY_LIMIT" if is_buy else "ORDER_TYPE_SELL_LIMIT",
            "volume": round(volume, 2),
            "openPrice": open_price,
            "stopLoss": sl,
            "takeProfit": tp,
            "comment": comment[:31],
            "magic": magic,
        }
        self.orders.append(order)
        return {"orderId": oid, "stringCode": "TRADE_RETCODE_DONE", "payload": order}

    def cancel_order(self, order_id: str) -> Dict[str, Any]:
        before = len(self.orders)
        self.orders = [o for o in self.orders if str(o["id"]) != str(order_id)]
        return {"orderId": str(order_id), "canceled": len(self.orders) < before}
