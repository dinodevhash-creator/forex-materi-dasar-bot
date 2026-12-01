//+------------------------------------------------------------------+
//|                                                       Config.mqh |
//|           Konfigurasi & Struktur Data Bot Materi Dasar (Mas Wa)  |
//+------------------------------------------------------------------+
#ifndef __MASWA_CONFIG_MQH__
#define __MASWA_CONFIG_MQH__

//+------------------------------------------------------------------+
//| Enumerasi Strategi (Pemetaan 10 Video MATERI DASAR)              |
//+------------------------------------------------------------------+
enum ENUM_TREND_BIAS
{
   BIAS_SIDEWAYS = 0,   // Konsolidasi / Sideways -> JANGAN ENTRY
   BIAS_UPTREND  = 1,   // Uptrend (HH & HL)      -> Fokus BUY
   BIAS_DOWNTREND = -1  // Downtrend (LH & LL)    -> Fokus SELL
};

enum ENUM_ENTRY_STYLE
{
   STYLE_LIMIT_REVERSAL      = 0, // Pending Order Limit di Zona (Gaya Mas Wa)
   STYLE_CONSERVATIVE_CANDLE = 1  // Tunggu Close Candle Hammer/Shooting Star di Zona
};

enum ENUM_ZONE_OPTION
{
   ZONE_OPT1_SPLIT_2    = 1, // Opsi 1: Split 2 Entry Batas Awal + Batas Akhir (Cara Mas Wa, lot / 2)
   ZONE_OPT2_FIRST_EDGE = 2, // Opsi 2: Batas Awal Saja (1 Entry)
   ZONE_OPT3_FAR_EDGE   = 3, // Opsi 3: Batas Akhir Saja (1 Entry, SL paling tipis)
   ZONE_OPT4_MID_ZONE   = 4  // Opsi 4: Tengah Zona / Mid-Zone (1 Entry seimbang)
};

enum ENUM_ZONE_KIND
{
   ZONE_KIND_SUPPORT = 0,
   ZONE_KIND_RESISTANCE = 1,
   ZONE_KIND_DEMAND = 2,
   ZONE_KIND_SUPPLY = 3
};

enum ENUM_ZONE_STATUS
{
   ZONE_STATUS_FRESH   = 0, // Belum pernah disentuh wick -> VALID
   ZONE_STATUS_TOUCHED = 1, // Pernah disentuh -> winrate turun
   ZONE_STATUS_BROKEN  = 2  // Jebol close body -> kandidat Swap Zone (RBS/SBR)
};

//+------------------------------------------------------------------+
//| Struktur Data Inti                                               |
//+------------------------------------------------------------------+
struct SwingPoint
{
   int      barIndex;
   datetime time;
   double   price;
   bool     isHigh;
   bool     hasBase;   // True jika terbentuk base ~2 candle (Modul 5)
};

struct StructureResult
{
   ENUM_TREND_BIAS bias;
   SwingPoint      lastHigh;
   SwingPoint      prevHigh;
   SwingPoint      lastLow;
   SwingPoint      prevLow;
   bool            valid;
   string          reason;
};

struct PriceZone
{
   ENUM_ZONE_KIND   kind;
   ENUM_ZONE_STATUS status;
   ENUM_TIMEFRAMES  timeframe;
   datetime         createdTime;
   double           low;
   double           high;
   int              touches;     // Jumlah pantulan historis (khusus SNR H1)
   bool             isSwapZone;  // True jika berasal dari RBS / SBR
   string           tag;
};

struct FiboLevels
{
   bool            valid;
   ENUM_TREND_BIAS direction; // UPTREND: 1=HL(bawah), 0=HH(atas); DOWNTREND: 1=LH(atas), 0=LL(bawah)
   double          lvl000;    // 0.0
   double          lvl500;    // 0.5
   double          lvl618;    // 0.618 (batas awal area favorit)
   double          lvl786;    // 0.786 (batas akhir area favorit)
   double          lvl100;    // 1.0 (invalidasi struktur)
   datetime        startTime;
   datetime        endTime;
};

struct BotConfig
{
   // Timeframe Top-Down (Modul 10)
   ENUM_TIMEFRAMES structureTF;     // Default: PERIOD_H1
   ENUM_TIMEFRAMES entryPrimaryTF;  // Default: PERIOD_M15
   ENUM_TIMEFRAMES entryFallbackTF; // Default: PERIOD_M5
   bool            useFallbackM5;

   // Market Structure (Modul 5)
   int             swingLookback;       // Jumlah bar kiri-kanan pivot (default 3)
   int             structureScanBars;   // Jumlah bar H1 yang dianalisa
   double          minRangeATRMult;     // Filter anti-sideways sempit

   // SNR & SND Candle Kecepit (Modul 7 & 10)
   int             snrScanBars;
   int             snrMinTouches;       // Minimal pantulan historis (default 2)
   double          snrZonePadATR;       // Lebar zona SNR berbasis ATR
   int             sndScanBars;
   double          impulseBodyATRMult;  // Kekuatan impuls pengapit candle kecepit
   bool            useSwapZones;        // Aktifkan RBS / SBR saat zona jebol

   // Konfluensi Fibo & Candlestick (Modul 6 & 9)
   bool            useFiboFilter;       // Default: true (0.618 - 0.786)
   bool            fiboInclude050;      // Jika true, area valid 0.500 - 0.786
   double          minWickToBodyRatio;  // Syarat Hammer/Shooting Star (default 2.0)

   // Eksekusi Zona & Pending Order (Modul 3 & 8)
   ENUM_ENTRY_STYLE entryStyle;         // Default: STYLE_LIMIT_REVERSAL
   ENUM_ZONE_OPTION zoneOption;         // Default: ZONE_OPT1_SPLIT_2 (Cara Mas Wa)
   bool             fallbackSingleLot;  // Jika lot total < 0.02 pada Opsi 1, otomatis jatuh ke Opsi 4 Mid-Zone
   int              nearZonePoints;     // Jarak "nyaris kena" sebelum dikentutin (default 100 pts = 10 pips)
   int              dikentutinPoints;   // Jarak berbalik menjauh utk hapus zona (default 350 pts = 35 pips)
   int              firstTouchAwayPts;  // Jarak pantulan pasca Leg 1 aktif utk hapus Leg 2 (default 200 pts)
   int              pendingExpiryHours; // Kadaluarsa pending order (0 = nonaktif)

   // Manajemen Risiko & Lot (Modul 4)
   double          riskPercent;         // Default: 1.0% (Hard-cap <= 5.0%)
   double          maxRiskHardCap;      // 5.0%
   int             minSLPoints;         // Default: 400 points (rekomendasi XAUUSD Mas Wa)
   int             slBufferPoints;      // Buffer SL di luar batas terjauh zona (default 50 points)
   double          minRR;               // Default: 1.5 (minimal 1 : 1,5)
   bool            targetOppositeSNR;   // Gunakan SNR berlawanan jika RR >= minRR

   // Pengaman Ekstra (Safety Guardrails)
   int             maxSpreadPoints;     // Blokir entry jika spread > batas ini
   double          dailyMaxLossPct;     // Hentikan trading hari ini jika rugi >= X% equity
   int             dailyMaxSLCount;     // Hentikan trading hari ini jika kena SL >= X kali
   int             maxOpenPositions;    // Batas posisi aktif bersamaan
   int             maxPendingGroups;    // Batas zona pending aktif bersamaan
   bool            useSessionFilter;    // Opsional filter jam server
   int             sessionStartHour;
   int             sessionEndHour;
   ulong           magicNumber;
   bool            drawVisuals;         // Gambar SNR, SND, Fibo & HUD di chart

   // Notifikasi Android & Telegram
   bool            enableMT5Push;       // Push Notification langsung ke aplikasi MT5 Android
   bool            enableTelegram;      // Kirim pesan ke Telegram Bot
   string          telegramToken;
   string          telegramChatId;
};

struct PendingTrack
{
   ulong           ticket;
   string          zoneId;
   int             leg;            // 1 = batas awal, 2 = batas akhir, 0 = single
   bool            isBuy;
   double          orderPrice;
   double          zoneNearEdge;
   double          zoneFarEdge;
   bool            approachedNear; // True jika harga pernah masuk radius nearZonePoints
   double          closestDistPts;
};

#endif // __MASWA_CONFIG_MQH__
