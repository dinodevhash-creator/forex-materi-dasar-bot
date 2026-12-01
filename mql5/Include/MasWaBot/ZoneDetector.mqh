//+------------------------------------------------------------------+
//|                                                 ZoneDetector.mqh |
//|   Modul 7 & 10: Deteksi Area SNR H1 (SBR/RBS) & Zona SND         |
//|                 "Candle Kecepit" (Wajib Fresh + Swap Zone)       |
//+------------------------------------------------------------------+
#ifndef __MASWA_ZONE_DETECTOR_MQH__
#define __MASWA_ZONE_DETECTOR_MQH__

#include "Config.mqh"
#include "MarketStructure.mqh"

//+------------------------------------------------------------------+
//| Deteksi Zona Support & Resistance (SNR) pada H1 sebagai AREA     |
//| Kriteria Modul 7:                                                |
//| 1. Banyak pantulan historis (>= snrMinTouches), ATAU             |
//| 2. Memicu pergerakan harga signifikan (> 2.5x ATR)               |
//| + Flip otomatis SBR (Support jebol -> Resistance) & RBS          |
//+------------------------------------------------------------------+
void DetectSNRZonesH1(const string symbol,
                      const BotConfig &cfg,
                      PriceZone &snrZones[])
{
   ArrayResize(snrZones, 0);

   MqlRates rates[];
   ArraySetAsSeries(rates, true);
   int copied = CopyRates(symbol, cfg.structureTF, 0, cfg.snrScanBars, rates);
   if(copied < 30) return;

   double atr = ComputeSimpleATR(rates, 14);
   if(atr <= 0.0) return;

   double halfPad = atr * cfg.snrZonePadATR;
   SwingPoint highs[], lows[];
   ExtractSwings(rates, cfg.swingLookback, highs, lows);

   // Gabungkan kandidat pivot dari highs & lows
   SwingPoint pivots[];
   int nH = ArraySize(highs);
   int nL = ArraySize(lows);
   ArrayResize(pivots, nH + nL);
   for(int i = 0; i < nH; i++) pivots[i] = highs[i];
   for(int j = 0; j < nL; j++) pivots[nH + j] = lows[j];

   bool used[];
   ArrayResize(used, ArraySize(pivots));
   ArrayInitialize(used, false);

   double currentClose = rates[1].close;

   for(int i = 0; i < ArraySize(pivots); i++)
   {
      if(used[i]) continue;
      used[i] = true;

      double zLow  = pivots[i].price - halfPad;
      double zHigh = pivots[i].price + halfPad;
      int touches  = 1;
      datetime earliest = pivots[i].time;

      // Cek apakah pivot ini memicu gerak signifikan (Kriteria 1 Modul 7)
      bool significantMove = false;
      int bIdx = pivots[i].barIndex;
      int checkEnd = MathMax(1, bIdx - 6);
      for(int k = bIdx - 1; k >= checkEnd; k--)
      {
         double move = pivots[i].isHigh
                       ? (pivots[i].price - rates[k].low)
                       : (rates[k].high - pivots[i].price);
         if(move >= atr * 2.5)
         {
            significantMove = true;
            break;
         }
      }

      // Kelompokkan pivot lain yang jatuh ke dalam area yang sama (Kriteria 2: Banyak Pantulan)
      for(int j = i + 1; j < ArraySize(pivots); j++)
      {
         if(used[j]) continue;
         if(pivots[j].price >= zLow && pivots[j].price <= zHigh)
         {
            used[j] = true;
            touches++;
            zLow  = MathMin(zLow,  pivots[j].price - halfPad * 0.5);
            zHigh = MathMax(zHigh, pivots[j].price + halfPad * 0.5);
            if(pivots[j].time < earliest) earliest = pivots[j].time;
         }
      }

      if(touches < cfg.snrMinTouches && !significantMove)
         continue;

      // Tentukan peran terkini terhadap harga close terakhir (termasuk SBR / RBS)
      ENUM_ZONE_KIND kind = (currentClose >= zHigh) ? ZONE_KIND_SUPPORT : ZONE_KIND_RESISTANCE;
      bool isFlip = false;
      if(pivots[i].isHigh && kind == ZONE_KIND_SUPPORT)
         isFlip = true; // Dulunya Resistance -> kini Support (RBS)
      else if(!pivots[i].isHigh && kind == ZONE_KIND_RESISTANCE)
         isFlip = true; // Dulunya Support -> kini Resistance (SBR)

      int idx = ArraySize(snrZones);
      ArrayResize(snrZones, idx + 1);
      snrZones[idx].kind        = kind;
      snrZones[idx].status      = ZONE_STATUS_FRESH;
      snrZones[idx].timeframe   = cfg.structureTF;
      snrZones[idx].createdTime = earliest;
      snrZones[idx].low         = zLow;
      snrZones[idx].high        = zHigh;
      snrZones[idx].touches     = touches;
      snrZones[idx].isSwapZone  = isFlip;
      snrZones[idx].tag         = isFlip
                                  ? (kind == ZONE_KIND_SUPPORT ? "H1_RBS" : "H1_SBR")
                                  : (kind == ZONE_KIND_SUPPORT ? "H1_SUP" : "H1_RES");
   }
}

//+------------------------------------------------------------------+
//| Cek apakah zona SND masih FRESH atau sudah tersentuh / jebol     |
//| Syarat 1 Modul 10: tersentuh ujung wick saja -> TIDAK FRESH!     |
//| Syarat 2 Modul 10: jebol close body -> kandidat Swap Zone        |
//+------------------------------------------------------------------+
ENUM_ZONE_STATUS EvaluateZoneFreshness(const MqlRates &rates[],
                                       int zoneBarIndex,
                                       double zLow,
                                       double zHigh,
                                       bool isDemand,
                                       int endScanBar = 1)
{
   // Scan dari bar sesudah impuls konfirmasi (zoneBarIndex - 2) menuju endScanBar (1 utk Limit, 2 utk Konservatif)
   int startScan = zoneBarIndex - 2;
   if(startScan < endScanBar) return ZONE_STATUS_FRESH;

   bool touched = false;
   for(int i = startScan; i >= endScanBar; i--)
   {
      // Cek jebol tegas (close body menembus keluar batas terjauh zona)
      if(isDemand && rates[i].close < zLow)
         return ZONE_STATUS_BROKEN;
      if(!isDemand && rates[i].close > zHigh)
         return ZONE_STATUS_BROKEN;

      // Cek sentuhan wick/body sekecil apa pun
      bool overlap = (rates[i].low <= zHigh && rates[i].high >= zLow);
      if(overlap)
         touched = true;
   }

   return touched ? ZONE_STATUS_TOUCHED : ZONE_STATUS_FRESH;
}

//+------------------------------------------------------------------+
//| Deteksi Zona SND "Candle Kecepit" pada TF Entry (M15 atau M5)    |
//| - Demand (BUY): candle merah (bearish) terjepit impuls hijau     |
//| - Supply (SELL): candle hijau (bullish) terjepit impuls merah    |
//| - Hanya mengambil zona FRESH (atau Swap Zone fresh jika aktif)   |
//+------------------------------------------------------------------+
void DetectCandleKecepitZones(const string symbol,
                              ENUM_TIMEFRAMES tf,
                              ENUM_TREND_BIAS targetBias,
                              const BotConfig &cfg,
                              PriceZone &outZones[])
{
   ArrayResize(outZones, 0);
   if(targetBias == BIAS_SIDEWAYS) return;

   MqlRates rates[];
   ArraySetAsSeries(rates, true);
   int copied = CopyRates(symbol, tf, 0, cfg.sndScanBars, rates);
   if(copied < 25) return;

   double atr = ComputeSimpleATR(rates, 14);
   if(atr <= 0.0) return;

   double minImpulseBody = atr * cfg.impulseBodyATRMult;
   bool isConservative   = (cfg.entryStyle == STYLE_CONSERVATIVE_CANDLE);
   int  freshEndBar      = isConservative ? 2 : 1;

   // Index 1 adalah bar terakhir yg sudah close; butuh minimal 1 bar kiri (i+1) & 1 bar kanan (i-1)
   for(int i = 3; i < copied - 3; i++)
   {
      bool isBullBase = (rates[i].close > rates[i].open);
      bool isBearBase = (rates[i].close < rates[i].open);
      if(!isBullBase && !isBearBase) continue; // Skip doji murni

      // 1) Pola DEMAND: candle MERAH (i) terjepit di tengah impuls HIJAU (i+1 dan i-1)
      bool prevBull = (rates[i + 1].close > rates[i + 1].open);
      bool nextBull = (rates[i - 1].close > rates[i - 1].open);
      double nextBullBody = rates[i - 1].close - rates[i - 1].open;

      if(isBearBase && prevBull && nextBull && nextBullBody >= minImpulseBody && rates[i - 1].close > rates[i].high)
      {
         double zLow  = rates[i].low;
         double zHigh = rates[i].high;
         ENUM_ZONE_STATUS st = EvaluateZoneFreshness(rates, i, zLow, zHigh, true, freshEndBar);

         if(targetBias == BIAS_UPTREND && st == ZONE_STATUS_FRESH)
         {
            // Limit mode: harga wajib di atas zona; Konservatif: harga boleh baru menyentuh zona di bar 1
            bool priceReady = isConservative ? (rates[1].close >= zLow) : (rates[1].close > zHigh);
            if(priceReady)
            {
               int idx = ArraySize(outZones);
               ArrayResize(outZones, idx + 1);
               outZones[idx].kind        = ZONE_KIND_DEMAND;
               outZones[idx].status      = ZONE_STATUS_FRESH;
               outZones[idx].timeframe   = tf;
               outZones[idx].createdTime = rates[i].time;
               outZones[idx].low         = zLow;
               outZones[idx].high        = zHigh;
               outZones[idx].touches     = 0;
               outZones[idx].isSwapZone  = false;
               outZones[idx].tag         = "SND_DEMAND_" + IntegerToString((int)rates[i].time);
            }
         }
         else if(targetBias == BIAS_DOWNTREND && cfg.useSwapZones && st == ZONE_STATUS_BROKEN)
         {
            bool priceReady = isConservative ? (rates[1].close <= zHigh) : (rates[1].close < zLow);
            if(priceReady)
            {
               int idx = ArraySize(outZones);
               ArrayResize(outZones, idx + 1);
               outZones[idx].kind        = ZONE_KIND_SUPPLY;
               outZones[idx].status      = ZONE_STATUS_FRESH;
               outZones[idx].timeframe   = tf;
               outZones[idx].createdTime = rates[i].time;
               outZones[idx].low         = zLow;
               outZones[idx].high        = zHigh;
               outZones[idx].touches     = 0;
               outZones[idx].isSwapZone  = true;
               outZones[idx].tag         = "SWAP_SBR_" + IntegerToString((int)rates[i].time);
            }
         }
      }

      // 2) Pola SUPPLY: candle HIJAU (i) terjepit di tengah impuls MERAH (i+1 dan i-1)
      bool prevBear = (rates[i + 1].close < rates[i + 1].open);
      bool nextBear = (rates[i - 1].close < rates[i - 1].open);
      double nextBearBody = rates[i - 1].open - rates[i - 1].close;

      if(isBullBase && prevBear && nextBear && nextBearBody >= minImpulseBody && rates[i - 1].close < rates[i].low)
      {
         double zLow  = rates[i].low;
         double zHigh = rates[i].high;
         ENUM_ZONE_STATUS st = EvaluateZoneFreshness(rates, i, zLow, zHigh, false, freshEndBar);

         if(targetBias == BIAS_DOWNTREND && st == ZONE_STATUS_FRESH)
         {
            bool priceReady = isConservative ? (rates[1].close <= zHigh) : (rates[1].close < zLow);
            if(priceReady)
            {
               int idx = ArraySize(outZones);
               ArrayResize(outZones, idx + 1);
               outZones[idx].kind        = ZONE_KIND_SUPPLY;
               outZones[idx].status      = ZONE_STATUS_FRESH;
               outZones[idx].timeframe   = tf;
               outZones[idx].createdTime = rates[i].time;
               outZones[idx].low         = zLow;
               outZones[idx].high        = zHigh;
               outZones[idx].touches     = 0;
               outZones[idx].isSwapZone  = false;
               outZones[idx].tag         = "SND_SUPPLY_" + IntegerToString((int)rates[i].time);
            }
         }
         else if(targetBias == BIAS_UPTREND && cfg.useSwapZones && st == ZONE_STATUS_BROKEN)
         {
            bool priceReady = isConservative ? (rates[1].close >= zLow) : (rates[1].close > zHigh);
            if(priceReady)
            {
               int idx = ArraySize(outZones);
               ArrayResize(outZones, idx + 1);
               outZones[idx].kind        = ZONE_KIND_DEMAND;
               outZones[idx].status      = ZONE_STATUS_FRESH;
               outZones[idx].timeframe   = tf;
               outZones[idx].createdTime = rates[i].time;
               outZones[idx].low         = zLow;
               outZones[idx].high        = zHigh;
               outZones[idx].touches     = 0;
               outZones[idx].isSwapZone  = true;
               outZones[idx].tag         = "SWAP_RBS_" + IntegerToString((int)rates[i].time);
            }
         }
      }
   }
}

#endif // __MASWA_ZONE_DETECTOR_MQH__
