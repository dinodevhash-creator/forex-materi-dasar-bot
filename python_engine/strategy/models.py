"""Core data structures mirroring mql5/Include/MasWaBot/Config.mqh."""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class TrendBias(Enum):
    SIDEWAYS = 0
    UPTREND = 1
    DOWNTREND = -1


class EntryStyle(Enum):
    LIMIT_REVERSAL = 0
    CONSERVATIVE_CANDLE = 1


class ZoneOption(Enum):
    OPT1_SPLIT_2 = 1
    OPT2_FIRST_EDGE = 2
    OPT3_FAR_EDGE = 3
    OPT4_MID_ZONE = 4


class ZoneKind(Enum):
    SUPPORT = "SUPPORT"
    RESISTANCE = "RESISTANCE"
    DEMAND = "DEMAND"
    SUPPLY = "SUPPLY"


class ZoneStatus(Enum):
    FRESH = "FRESH"
    TOUCHED = "TOUCHED"
    BROKEN = "BROKEN"


@dataclass(frozen=True)
class Bar:
    time: int  # Unix timestamp (seconds)
    open: float
    high: float
    low: float
    close: float


@dataclass(frozen=True)
class SymbolSpec:
    name: str = "XAUUSD"
    digits: int = 2
    point: float = 0.01
    tick_size: float = 0.01
    tick_value: float = 1.0  # 1 lot * 1 point = $1.00 (XAUUSD 2-dec 100 oz)
    min_lot: float = 0.01
    max_lot: float = 100.0
    lot_step: float = 0.01
    spread_points: int = 24  # Typical XAUUSD spread observed in Video 2 & 3
    stops_level_points: int = 30  # Juno Markets MT5 Cent Minimum Stop Distance (26+ pts)


@dataclass
class SwingPoint:
    bar_index: int  # Chronological index (0 = oldest, len-1 = newest)
    time: int
    price: float
    is_high: bool
    has_base: bool = False


@dataclass
class StructureResult:
    bias: TrendBias = TrendBias.SIDEWAYS
    last_high: Optional[SwingPoint] = None
    prev_high: Optional[SwingPoint] = None
    last_low: Optional[SwingPoint] = None
    prev_low: Optional[SwingPoint] = None
    valid: bool = False
    reason: str = ""


@dataclass
class PriceZone:
    kind: ZoneKind
    status: ZoneStatus
    timeframe: str
    created_time: int
    low: float
    high: float
    touches: int = 0
    is_swap_zone: bool = False
    tag: str = ""


@dataclass
class FiboLevels:
    valid: bool = False
    direction: TrendBias = TrendBias.SIDEWAYS
    lvl000: float = 0.0
    lvl500: float = 0.0
    lvl618: float = 0.0
    lvl786: float = 0.0
    lvl100: float = 0.0


@dataclass
class LotAllocation:
    valid: bool
    total_lot: float = 0.0
    leg1_lot: float = 0.0
    leg2_lot: float = 0.0
    used_single_fallback: bool = False
    estimated_risk_money: float = 0.0
    message: str = ""


@dataclass
class BotConfig:
    swing_lookback: int = 3
    min_range_atr_mult: float = 1.5
    snr_min_touches: int = 2
    snr_zone_pad_atr: float = 0.35
    impulse_body_atr_mult: float = 0.80
    use_swap_zones: bool = True

    use_fibo_filter: bool = True
    fibo_include_050: bool = False
    min_wick_to_body_ratio: float = 2.0

    entry_style: EntryStyle = EntryStyle.LIMIT_REVERSAL
    zone_option: ZoneOption = ZoneOption.OPT1_SPLIT_2
    fallback_single_lot: bool = True
    near_zone_points: int = 100
    dikentutin_points: int = 350
    first_touch_away_points: int = 200

    risk_percent: float = 1.0
    max_risk_hard_cap: float = 5.0
    max_lot_hard_cap: float = 0.0  # 0 = no extra cap; e.g. 0.02 for ~$6.6 Cent account safety
    min_sl_points: int = 400
    sl_buffer_points: int = 50
    min_rr: float = 1.5
    target_opposite_snr: bool = True

    max_spread_points: int = 60
    daily_max_loss_pct: float = 3.0
    daily_max_sl_count: int = 3
    max_open_positions: int = 2
    max_pending_orders: int = 2


@dataclass
class PendingOrder:
    order_id: int
    zone_id: str
    leg: int  # 1, 2, or 0 (single)
    is_buy: bool
    price: float
    sl: float
    tp: float
    lot: float
    zone_near_edge: float
    zone_far_edge: float
    created_time: int
    approached_near: bool = False
    closest_dist_pts: float = 1e9


@dataclass
class OpenPosition:
    pos_id: int
    zone_id: str
    leg: int
    is_buy: bool
    entry_price: float
    sl: float
    tp: float
    lot: float
    open_time: int


@dataclass
class TradeRecord:
    pos_id: int
    zone_id: str
    leg: int
    is_buy: bool
    entry_price: float
    exit_price: float
    sl: float
    tp: float
    lot: float
    pnl_money: float
    outcome: str  # "TP" or "SL" or "EOD"
    open_time: int
    close_time: int
