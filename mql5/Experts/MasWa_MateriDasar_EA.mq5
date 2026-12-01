//+------------------------------------------------------------------+
//|                                         MasWa_MateriDasar_EA.mq5 |
//|     Expert Advisor MT5 — Implementasi 10 Video MATERI DASAR      |
//|     Top-Down H1 (SNR + Structure) -> M15/M5 (Candle Kecepit)     |
//|     + Fibo 5 Level (0.618-0.786) + 4 Opsi Zona + Auto Lot 1%     |
//+------------------------------------------------------------------+
#property copyright "MasWa Materi Dasar Strategy Bot"
#property version   "1.00"
#property strict

#include <Trade\Trade.mqh>
#include <MasWaBot\Config.mqh>
#include <MasWaBot\MarketStructure.mqh>
#include <MasWaBot\ZoneDetector.mqh>
#include <MasWaBot\Confluence.mqh>
#include <MasWaBot\RiskManager.mqh>
#include <MasWaBot\Notifier.mqh>
#include <MasWaBot\TradeExecutor.mqh>

//+------------------------------------------------------------------+
//| INPUT PARAMETERS                                                 |
//+------------------------------------------------------------------+
input group "=== 1. Timeframe Top-Down (Modul 10) ==="
input ENUM_TIMEFRAMES  InpStructureTF      = PERIOD_H1;  // Timeframe SNR & Market Structure
input ENUM_TIMEFRAMES  InpEntryPrimaryTF   = PERIOD_M15; // Timeframe Utama SND (Candle Kecepit)
input ENUM_TIMEFRAMES  InpEntryFallbackTF  = PERIOD_M5;  // Timeframe Cadangan jika M15 kosong
input bool             InpUseFallbackM5    = true;       // Aktifkan fallback ke M5

input group "=== 2. Mode Entry & Opsi Zona (Modul 3, 6 & 8) ==="
input ENUM_ENTRY_STYLE InpEntryStyle       = STYLE_LIMIT_REVERSAL; // Gaya Eksekusi (Default: Limit Mas Wa)
input ENUM_ZONE_OPTION InpZoneOption       = ZONE_OPT1_SPLIT_2;    // Opsi Zona (Default: Opsi 1 Split 2 Entry)
input bool             InpFallbackSingle   = true;                 // Fallback Mid-Zone jika lot terlalu kecil utk Split 2
input int              InpNearZonePoints   = 100;                  // Radius nyaris sentuh zona (100 pts = 10 pips)
input int              InpDikentutinPoints = 350;                  // Jarak menjauh 'dikentutin' -> hapus order (350 pts = 35 pips)
input int              InpFirstTouchAway   = 200;                  // Jarak pantul pasca Leg 1 aktif -> hapus Leg 2 (20 pips)
input int              InpPendingExpHours  = 24;                   // Kadaluarsa Pending Order (jam, 0 = GTC)

input group "=== 3. Konfluensi Fibo & Candlestick (Modul 6 & 9) ==="
input bool             InpUseFiboFilter    = true;       // Filter Fibonacci 0.618-0.786 (Disetujui Default ON)
input bool             InpFiboInclude050   = false;      // Perluas area Fibo menjadi 0.500-0.786
input double           InpMinWickBodyRatio = 2.0;        // Rasio ekor/body Hammer & Shooting Star (Mode Konservatif)

input group "=== 4. Struktur Pasar, SNR & SND (Modul 5, 7 & 10) ==="
input int              InpSwingLookback    = 3;          // Bar kiri-kanan Swing High/Low H1
input int              InpStructureBars    = 120;        // Jumlah bar H1 dianalisa
input double           InpMinRangeATRMult  = 1.5;        // Filter anti-sideways sempit (x ATR)
input int              InpSNRScanBars      = 200;        // Jumlah bar histori SNR H1
input int              InpSNRMinTouches    = 2;          // Minimal pantulan historis SNR
input double           InpSNRZonePadATR    = 0.35;       // Ketebalan area SNR (x ATR)
input int              InpSNDScanBars      = 120;        // Jumlah bar pemindaian Candle Kecepit
input double           InpImpulseATRMult   = 0.80;       // Minimal body impuls pengapit SND (x ATR)
input bool             InpUseSwapZones     = true;       // Aktifkan Swap Zone (RBS / SBR)

input group "=== 5. Manajemen Risiko & Lot Size (Modul 4) ==="
input double           InpRiskPercent      = 1.0;        // Risiko per Setup (% Equity, rekomendasi 1%, hard-cap 5%)
input int              InpMinSLPoints      = 400;        // Jarak SL minimal (400 pts = 40 pips XAUUSD)
input int              InpSLBufferPoints   = 50;         // Buffer SL di luar batas terjauh zona (points)
input double           InpMinRR            = 1.5;        // Rasio Risk:Reward minimal (1 : 1,5)
input bool             InpTargetOppSNR     = true;       // Bidik SNR H1 berlawanan jika RR >= MinRR

input group "=== 6. Pengaman Ekstra (Safety Guardrails) ==="
input int              InpMaxSpreadPoints  = 60;         // Maks spread yang diizinkan (points, XAUUSD ~20-40)
input double           InpDailyMaxLossPct  = 3.0;        // Hentikan trading hari ini jika rugi >= X% balance
input int              InpDailyMaxSLCount  = 3;          // Hentikan trading hari ini jika kena SL >= X kali
input int              InpMaxOpenPositions = 2;          // Maks posisi aktif bersamaan (2 utk Split Entry)
input int              InpMaxPendingGroups = 2;          // Maks pending order aktif bersamaan
input bool             InpUseSessionFilter = false;      // Aktifkan filter jam trading server
input int              InpSessionStartHour = 7;          // Jam mulai server (0-23)
input int              InpSessionEndHour   = 22;         // Jam selesai server (0-23)
input ulong            InpMagicNumber      = 20260531;   // Magic Number unik bot
input bool             InpDrawVisuals      = true;       // Gambar SNR, SND, Fibo 5 Level & HUD di chart

input group "=== 7. Notifikasi Android (MT5 Push & Telegram) ==="
input bool             InpEnableMT5Push    = true;       // Kirim Push Notification ke MT5 Android (MetaQuotes ID)
input bool             InpEnableTelegram   = false;      // Kirim notifikasi ke Bot Telegram
input string           InpTelegramToken    = "";         // Token Bot Telegram dari @BotFather
input string           InpTelegramChatID   = "";         // Chat ID Telegram pribadi Anda

//+------------------------------------------------------------------+
//| Variabel Global EA                                               |
//+------------------------------------------------------------------+
CTrade        g_trade;
BotConfig     g_cfg;
PendingTrack  g_tracks[];
datetime      g_lastEntryBarTime = 0;

//+------------------------------------------------------------------+
//| Inisialisasi Konfigurasi                                         |
//+------------------------------------------------------------------+
void LoadConfig()
{
   g_cfg.structureTF        = InpStructureTF;
   g_cfg.entryPrimaryTF     = InpEntryPrimaryTF;
   g_cfg.entryFallbackTF    = InpEntryFallbackTF;
   g_cfg.useFallbackM5      = InpUseFallbackM5;

   g_cfg.swingLookback      = MathMax(2, InpSwingLookback);
   g_cfg.structureScanBars  = MathMax(40, InpStructureBars);
   g_cfg.minRangeATRMult    = MathMax(0.5, InpMinRangeATRMult);

   g_cfg.snrScanBars        = MathMax(50, InpSNRScanBars);
   g_cfg.snrMinTouches      = MathMax(2, InpSNRMinTouches);
   g_cfg.snrZonePadATR      = MathMax(0.1, InpSNRZonePadATR);
   g_cfg.sndScanBars        = MathMax(30, InpSNDScanBars);
   g_cfg.impulseBodyATRMult = MathMax(0.2, InpImpulseATRMult);
   g_cfg.useSwapZones       = InpUseSwapZones;

   g_cfg.useFiboFilter      = InpUseFiboFilter;
   g_cfg.fiboInclude050     = InpFiboInclude050;
   g_cfg.minWickToBodyRatio = MathMax(1.2, InpMinWickBodyRatio);

   g_cfg.entryStyle         = InpEntryStyle;
   g_cfg.zoneOption         = InpZoneOption;
   g_cfg.fallbackSingleLot  = InpFallbackSingle;
   g_cfg.nearZonePoints     = MathMax(10, InpNearZonePoints);
   g_cfg.dikentutinPoints   = MathMax(100, InpDikentutinPoints);
   g_cfg.firstTouchAwayPts  = MathMax(50, InpFirstTouchAway);
   g_cfg.pendingExpiryHours = MathMax(0, InpPendingExpHours);

   g_cfg.maxRiskHardCap     = 5.0; // Batas keras dari Modul 4 (maks 5%)
   g_cfg.riskPercent        = MathMin(MathMax(0.1, InpRiskPercent), g_cfg.maxRiskHardCap);
   g_cfg.minSLPoints        = MathMax(50, InpMinSLPoints);
   g_cfg.slBufferPoints     = MathMax(0, InpSLBufferPoints);
   g_cfg.minRR              = MathMax(1.0, InpMinRR);
   g_cfg.targetOppositeSNR  = InpTargetOppSNR;

   g_cfg.maxSpreadPoints    = MathMax(0, InpMaxSpreadPoints);
   g_cfg.dailyMaxLossPct    = MathMax(0.0, InpDailyMaxLossPct);
   g_cfg.dailyMaxSLCount    = MathMax(0, InpDailyMaxSLCount);
   g_cfg.maxOpenPositions   = MathMax(1, InpMaxOpenPositions);
   g_cfg.maxPendingGroups   = MathMax(1, InpMaxPendingGroups);
   g_cfg.useSessionFilter   = InpUseSessionFilter;
   g_cfg.sessionStartHour   = InpSessionStartHour;
   g_cfg.sessionEndHour     = InpSessionEndHour;
   g_cfg.magicNumber        = InpMagicNumber;
   g_cfg.drawVisuals        = InpDrawVisuals;

   g_cfg.enableMT5Push      = InpEnableMT5Push;
   g_cfg.enableTelegram     = InpEnableTelegram;
   g_cfg.telegramToken      = InpTelegramToken;
   g_cfg.telegramChatId     = InpTelegramChatID;
}

//+------------------------------------------------------------------+
//| Expert initialization function                                   |
//+------------------------------------------------------------------+
int OnInit()
{
   LoadConfig();
   g_trade.SetExpertMagicNumber(g_cfg.magicNumber);
   g_trade.SetDeviationInPoints(20);
   g_trade.SetTypeFilling(ResolveFillingMode(_Symbol));
   RebuildPendingTracks(_Symbol, g_cfg, g_tracks);

   if(InpRiskPercent > 5.0)
      PrintFormat("[MasWaBot] WARNING: RiskPercent %.2f%% dipotong ke batas keras 5.0%% sesuai Modul 4!", InpRiskPercent);

   string initInfo = StringFormat("%s | Risk=%.1f%% | RR>=1:%.1f | ZoneOpt=%d | Fibo=%s",
                                  _Symbol, g_cfg.riskPercent, g_cfg.minRR, (int)g_cfg.zoneOption,
                                  g_cfg.useFiboFilter ? "ON" : "OFF");
   Print("[MasWaBot] Initialized: " + initInfo);
   NotifyEvent(g_cfg, "EA Aktif", initInfo);
   return INIT_SUCCEEDED;
}

//+------------------------------------------------------------------+
//| Expert deinitialization function                                 |
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   ClearBotObjects();
   Comment("");
}

//+------------------------------------------------------------------+
//| Expert tick function                                             |
//+------------------------------------------------------------------+
void OnTick()
{
   // 1. Kelola pending order aktif setiap tick (First Touch & Dikentutin 30-40 pips)
   ManagePendingOrders(g_trade, _Symbol, g_cfg, g_tracks);

   // 2. Pemindaian sinyal hanya saat bar baru terbuka di timeframe entry terkecil yang dipakai
   ENUM_TIMEFRAMES scanGateTF = g_cfg.useFallbackM5 ? g_cfg.entryFallbackTF : g_cfg.entryPrimaryTF;
   datetime curBarTime = iTime(_Symbol, scanGateTF, 0);
   if(curBarTime == g_lastEntryBarTime)
      return;
   g_lastEntryBarTime = curBarTime;

   // 3. Cek Pengaman Harian, Sesi & Spread
   string guardReason = "";
   StructureResult st = AnalyzeMarketStructure(_Symbol, g_cfg);
   PriceZone snrZones[], sndZones[];
   DetectSNRZonesH1(_Symbol, g_cfg, snrZones);
   FiboLevels fib = CalculateMasWaFibo(st);

   if(IsDailyRiskGuardBlocked(_Symbol, g_cfg, guardReason))
   {
      DrawChartVisuals(_Symbol, g_cfg, st, snrZones, sndZones, fib, "PAUSED: " + guardReason);
      return;
   }

   if(!IsWithinTradingSession(g_cfg))
   {
      DrawChartVisuals(_Symbol, g_cfg, st, snrZones, sndZones, fib, "Di luar jam sesi trading");
      return;
   }

   int curSpread = 0;
   if(!IsSpreadAcceptable(_Symbol, g_cfg, curSpread))
   {
      DrawChartVisuals(_Symbol, g_cfg, st, snrZones, sndZones, fib,
                       StringFormat("Spread lebar (%d > %d pts) — Menunggu", curSpread, g_cfg.maxSpreadPoints));
      return;
   }

   // 4. Filter Anti-Sideways (Modul 5 & 9)
   if(!st.valid || st.bias == BIAS_SIDEWAYS)
   {
      DrawChartVisuals(_Symbol, g_cfg, st, snrZones, sndZones, fib, "Menunggu tren jelas (hindari Sideways)");
      return;
   }

   // 5. Cek batas exposure
   int openPos = 0, pendingOrd = 0;
   CountBotExposure(_Symbol, g_cfg.magicNumber, openPos, pendingOrd);
   if(openPos >= g_cfg.maxOpenPositions || pendingOrd >= g_cfg.maxPendingGroups)
   {
      DrawChartVisuals(_Symbol, g_cfg, st, snrZones, sndZones, fib, "Batas posisi/pending aktif tercapai");
      return;
   }

   // 6. Cari Zona SND Candle Kecepit (Fresh) di M15, fallback ke M5 jika kosong (Modul 10)
   DetectCandleKecepitZones(_Symbol, g_cfg.entryPrimaryTF, st.bias, g_cfg, sndZones);
   if(ArraySize(sndZones) == 0 && g_cfg.useFallbackM5)
      DetectCandleKecepitZones(_Symbol, g_cfg.entryFallbackTF, st.bias, g_cfg, sndZones);

   if(ArraySize(sndZones) == 0)
   {
      DrawChartVisuals(_Symbol, g_cfg, st, snrZones, sndZones, fib, "Belum ada zona SND Candle Kecepit fresh");
      return;
   }

   // 7. Evaluasi zona terbaru yang memenuhi Filter Fibo (jika aktif) & Eksekusi
   bool isBuy = (st.bias == BIAS_UPTREND);
   string statusMsg = "Memantau zona kandidat...";

   for(int i = 0; i < ArraySize(sndZones); i++)
   {
      if(g_cfg.useFiboFilter && !ZoneMatchesFibo(sndZones[i], fib, g_cfg.fiboInclude050))
         continue;

      if(g_cfg.entryStyle == STYLE_LIMIT_REVERSAL)
      {
         if(PlaceZoneLimitOrders(g_trade, _Symbol, g_cfg, sndZones[i], snrZones, isBuy, g_tracks))
         {
            statusMsg = "Order dipasang pada " + sndZones[i].tag;
            break;
         }
      }
      else
      {
         // Mode Konservatif: tunggu close candle Hammer / Shooting Star di dalam zona
         if(CheckConservativeCandleInZone(_Symbol, sndZones[i].timeframe, sndZones[i], isBuy, g_cfg.minWickToBodyRatio))
         {
            if(ExecuteConservativeMarketOrder(g_trade, _Symbol, g_cfg, sndZones[i], snrZones, isBuy))
            {
               statusMsg = "Market entry konservatif pada " + sndZones[i].tag;
               break;
            }
         }
         else
         {
            statusMsg = "Menunggu konfirmasi close candle di " + sndZones[i].tag;
         }
      }
   }

   DrawChartVisuals(_Symbol, g_cfg, st, snrZones, sndZones, fib, statusMsg);
}
//+------------------------------------------------------------------+
