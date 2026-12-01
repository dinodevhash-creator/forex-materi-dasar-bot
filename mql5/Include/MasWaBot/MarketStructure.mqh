//+------------------------------------------------------------------+
//|                                              MarketStructure.mqh |
//|     Modul 5: Deteksi High/Low, Uptrend (HH/HL), Downtrend        |
//|              (LH/LL), dan Filter Anti-Sideways pada H1           |
//+------------------------------------------------------------------+
#ifndef __MASWA_MARKET_STRUCTURE_MQH__
#define __MASWA_MARKET_STRUCTURE_MQH__

#include "Config.mqh"

//+------------------------------------------------------------------+
//| Hitung ATR sederhana tanpa handle eksternal (aman & cepat)       |
//+------------------------------------------------------------------+
double ComputeSimpleATR(const MqlRates &rates[], int period = 14)
{
   int total = ArraySize(rates);
   if(total < 3) return 0.0;
   int count = MathMin(period, total - 2);
   if(count <= 0) return 0.0;

   double sumTR = 0.0;
   // rates diasumsikan urut timeseries (index 0 = bar berjalan, 1 = bar close terakhir)
   for(int i = 1; i <= count; i++)
   {
      double highLow   = rates[i].high - rates[i].low;
      double highClose = MathAbs(rates[i].high - rates[i + 1].close);
      double lowClose  = MathAbs(rates[i].low  - rates[i + 1].close);
      double tr        = MathMax(highLow, MathMax(highClose, lowClose));
      sumTR += tr;
   }
   return sumTR / (double)count;
}

//+------------------------------------------------------------------+
//| Deteksi Swing High & Swing Low dari array rates (timeseries)     |
//+------------------------------------------------------------------+
void ExtractSwings(const MqlRates &rates[],
                   int lookback,
                   SwingPoint &highs[],
                   SwingPoint &lows[])
{
   ArrayResize(highs, 0);
   ArrayResize(lows, 0);

   int total = ArraySize(rates);
   if(total < (lookback * 2 + 3))
      return;

   double atr = ComputeSimpleATR(rates, 14);
   double baseTol = (atr > 0.0) ? (atr * 0.25) : 0.0;

   // Mulai dari bar 1+lookback (bar sudah closed & punya konfirmasi kanan 'lookback' bar)
   for(int i = lookback + 1; i < total - lookback; i++)
   {
      bool isPivotHigh = true;
      bool isPivotLow  = true;

      for(int k = 1; k <= lookback; k++)
      {
         if(rates[i].high < rates[i - k].high || rates[i].high <= rates[i + k].high)
            isPivotHigh = false;
         if(rates[i].low > rates[i - k].low || rates[i].low >= rates[i + k].low)
            isPivotLow = false;
         if(!isPivotHigh && !isPivotLow)
            break;
      }

      if(isPivotHigh)
      {
         int idx = ArraySize(highs);
         ArrayResize(highs, idx + 1);
         highs[idx].barIndex = i;
         highs[idx].time     = rates[i].time;
         highs[idx].price    = rates[i].high;
         highs[idx].isHigh   = true;
         // Catatan Mas Wa (Modul 5): High lebih bagus bila membentuk base ~2 candle di puncak
         bool neighborNear = (MathAbs(rates[i].high - rates[i - 1].high) <= baseTol) ||
                             (MathAbs(rates[i].high - rates[i + 1].high) <= baseTol);
         highs[idx].hasBase  = neighborNear;
      }

      if(isPivotLow)
      {
         int idx = ArraySize(lows);
         ArrayResize(lows, idx + 1);
         lows[idx].barIndex = i;
         lows[idx].time     = rates[i].time;
         lows[idx].price    = rates[i].low;
         lows[idx].isHigh   = false;
         bool neighborNear = (MathAbs(rates[i].low - rates[i - 1].low) <= baseTol) ||
                             (MathAbs(rates[i].low - rates[i + 1].low) <= baseTol);
         lows[idx].hasBase  = neighborNear;
      }
   }
}

//+------------------------------------------------------------------+
//| Analisa Market Structure pada Timeframe Besar (Default H1)       |
//| - Uptrend   : lastHigh > prevHigh (HH) && lastLow > prevLow (HL) |
//| - Downtrend : lastHigh < prevHigh (LH) && lastLow < prevLow (LL) |
//| - Sideways  : Struktur acak / tidak konsisten / range terlalu    |
//|               sempit -> BLOKIR ENTRY                             |
//+------------------------------------------------------------------+
StructureResult AnalyzeMarketStructure(const string symbol, const BotConfig &cfg)
{
   StructureResult res;
   res.bias   = BIAS_SIDEWAYS;
   res.valid  = false;
   res.reason = "Data belum cukup";

   MqlRates rates[];
   ArraySetAsSeries(rates, true);
   int copied = CopyRates(symbol, cfg.structureTF, 0, cfg.structureScanBars, rates);
   if(copied < (cfg.swingLookback * 2 + 10))
   {
      res.reason = "Bar H1 tidak mencukupi";
      return res;
   }

   SwingPoint highs[], lows[];
   ExtractSwings(rates, cfg.swingLookback, highs, lows);

   if(ArraySize(highs) < 2 || ArraySize(lows) < 2)
   {
      res.reason = "Swing High/Low belum cukup (<2)";
      return res;
   }

   // Index 0 adalah swing paling baru (karena rates berurut timeseries)
   res.lastHigh = highs[0];
   res.prevHigh = highs[1];
   res.lastLow  = lows[0];
   res.prevLow  = lows[1];
   res.valid    = true;

   double atr = ComputeSimpleATR(rates, 14);
   double structSpan = MathAbs(res.lastHigh.price - res.lastLow.price);

   // Filter rentang sempit (konsolidasi ketat)
   if(atr > 0.0 && structSpan < atr * cfg.minRangeATRMult)
   {
      res.bias   = BIAS_SIDEWAYS;
      res.reason = "Sideways (range struktur terlalu sempit)";
      return res;
   }

   // Toleransi kecil agar puncak/lembah hampir sejajar dianggap sideways
   double eqTol = (atr > 0.0) ? (atr * 0.10) : 0.0;

   bool isHH = (res.lastHigh.price > res.prevHigh.price + eqTol);
   bool isHL = (res.lastLow.price  > res.prevLow.price  + eqTol);
   bool isLH = (res.lastHigh.price < res.prevHigh.price - eqTol);
   bool isLL = (res.lastLow.price  < res.prevLow.price  - eqTol);

   if(isHH && isHL)
   {
      // Pastikan harga close terakhir tidak sudah menghancurkan HL terakhir (indikasi patah struktur)
      if(rates[1].close < res.lastLow.price)
      {
         res.bias   = BIAS_SIDEWAYS;
         res.reason = "Transisi/Sideways (close menembus HL terakhir)";
      }
      else
      {
         res.bias   = BIAS_UPTREND;
         res.reason = "Uptrend Valid (HH & HL)";
      }
   }
   else if(isLH && isLL)
   {
      if(rates[1].close > res.lastHigh.price)
      {
         res.bias   = BIAS_SIDEWAYS;
         res.reason = "Transisi/Sideways (close menembus LH terakhir)";
      }
      else
      {
         res.bias   = BIAS_DOWNTREND;
         res.reason = "Downtrend Valid (LH & LL)";
      }
   }
   else
   {
      res.bias   = BIAS_SIDEWAYS;
      res.reason = "Sideways / Konsolidasi (struktur H/L acak)";
   }

   return res;
}

#endif // __MASWA_MARKET_STRUCTURE_MQH__
