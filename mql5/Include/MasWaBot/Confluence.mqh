//+------------------------------------------------------------------+
//|                                                   Confluence.mqh |
//|   Modul 6 & 9: Validasi Fibonacci 5 Level (0, 0.5, 0.618, 0.786, |
//|                1) Wick-to-Wick & Konfirmasi Hammer/Shooting Star |
//+------------------------------------------------------------------+
#ifndef __MASWA_CONFLUENCE_MQH__
#define __MASWA_CONFLUENCE_MQH__

#include "Config.mqh"

//+------------------------------------------------------------------+
//| Hitung Fibonacci Retracement 5 Level Persis Seperti Modul 9      |
//| - Uptrend (BUY)  : tarik Bawah -> Atas (HL wick = 1, HH wick = 0)|
//| - Downtrend(SELL): tarik Atas -> Bawah (LH wick = 1, LL wick = 0)|
//+------------------------------------------------------------------+
FiboLevels CalculateMasWaFibo(const StructureResult &st)
{
   FiboLevels fib;
   fib.valid     = false;
   fib.direction = st.bias;
   fib.lvl000    = 0.0;
   fib.lvl500    = 0.0;
   fib.lvl618    = 0.0;
   fib.lvl786    = 0.0;
   fib.lvl100    = 0.0;
   fib.startTime = 0;
   fib.endTime   = 0;

   if(!st.valid || st.bias == BIAS_SIDEWAYS)
      return fib;

   if(st.bias == BIAS_UPTREND)
   {
      // Titik 1 di bawah (HL), Titik 0 di atas (HH)
      double lowWick  = st.lastLow.price;
      double highWick = st.lastHigh.price;
      if(highWick <= lowWick) return fib;

      double diff = highWick - lowWick;
      fib.lvl000    = highWick;
      fib.lvl500    = highWick - diff * 0.500;
      fib.lvl618    = highWick - diff * 0.618;
      fib.lvl786    = highWick - diff * 0.786;
      fib.lvl100    = lowWick;
      fib.startTime = st.lastLow.time;
      fib.endTime   = st.lastHigh.time;
      fib.valid     = true;
   }
   else if(st.bias == BIAS_DOWNTREND)
   {
      // Titik 1 di atas (LH), Titik 0 di bawah (LL)
      double highWick = st.lastHigh.price;
      double lowWick  = st.lastLow.price;
      if(highWick <= lowWick) return fib;

      double diff = highWick - lowWick;
      fib.lvl000    = lowWick;
      fib.lvl500    = lowWick + diff * 0.500;
      fib.lvl618    = lowWick + diff * 0.618;
      fib.lvl786    = lowWick + diff * 0.786;
      fib.lvl100    = highWick;
      fib.startTime = st.lastHigh.time;
      fib.endTime   = st.lastLow.time;
      fib.valid     = true;
   }

   return fib;
}

//+------------------------------------------------------------------+
//| Cek apakah sebuah PriceZone bertemu (overlap) area favorit Fibo  |
//| Default: 0.618 - 0.786 (atau 0.500 - 0.786 bila fiboInclude050)  |
//+------------------------------------------------------------------+
bool ZoneMatchesFibo(const PriceZone &zone, const FiboLevels &fib, bool include050)
{
   if(!fib.valid) return false;

   double bandA = include050 ? fib.lvl500 : fib.lvl618;
   double bandB = fib.lvl786;

   double fibLow  = MathMin(bandA, bandB);
   double fibHigh = MathMax(bandA, bandB);

   // Zona dianggap berkonfluensi jika rentang zona tumpang tindih dengan rentang Fibo
   return (zone.high >= fibLow && zone.low <= fibHigh);
}

//+------------------------------------------------------------------+
//| Cek Konfirmasi Candlestick pada Bar Close Terakhir (Index 1)     |
//| Modul 6:                                                         |
//| - BUY  -> Hammer (ekor bawah panjang >= ratio*body, close atas)  |
//| - SELL -> Shooting Star (ekor atas panjang >= ratio*body, merah) |
//+------------------------------------------------------------------+
bool IsDojiCandle(const MqlRates &bar)
{
   double range = bar.high - bar.low;
   if(range <= 0.0) return true;
   double body = MathAbs(bar.close - bar.open);
   return (body <= range * 0.10);
}

bool IsHammerCandle(const MqlRates &bar, double minWickRatio)
{
   double range = bar.high - bar.low;
   if(range <= 0.0) return false;

   double body      = MathAbs(bar.close - bar.open);
   double bodyTop   = MathMax(bar.open, bar.close);
   double bodyBot   = MathMin(bar.open, bar.close);
   double lowerWick = bodyBot - bar.low;
   double upperWick = bar.high - bodyTop;

   // Hindari Doji murni; syarat Hammer: ekor bawah panjang, ekor atas pendek, bullish/tutup di bagian atas
   double effBody = MathMax(body, range * 0.08);
   bool bullishClose = (bar.close >= bar.open);
   bool longLower    = (lowerWick >= effBody * minWickRatio) && (lowerWick >= range * 0.55);
   bool smallUpper   = (upperWick <= range * 0.25);

   return (bullishClose && longLower && smallUpper);
}

bool IsShootingStarCandle(const MqlRates &bar, double minWickRatio)
{
   double range = bar.high - bar.low;
   if(range <= 0.0) return false;

   double body      = MathAbs(bar.close - bar.open);
   double bodyTop   = MathMax(bar.open, bar.close);
   double bodyBot   = MathMin(bar.open, bar.close);
   double lowerWick = bodyBot - bar.low;
   double upperWick = bar.high - bodyTop;

   double effBody = MathMax(body, range * 0.08);
   bool bearishClose = (bar.close <= bar.open);
   bool longUpper    = (upperWick >= effBody * minWickRatio) && (upperWick >= range * 0.55);
   bool smallLower   = (lowerWick <= range * 0.25);

   return (bearishClose && longUpper && smallLower);
}

//+------------------------------------------------------------------+
//| Cek apakah bar close terakhir menyentuh zona & membentuk sinyal  |
//+------------------------------------------------------------------+
bool CheckConservativeCandleInZone(const string symbol,
                                   ENUM_TIMEFRAMES tf,
                                   const PriceZone &zone,
                                   bool isBuy,
                                   double minWickRatio)
{
   MqlRates rates[];
   ArraySetAsSeries(rates, true);
   if(CopyRates(symbol, tf, 0, 3, rates) < 2)
      return false;

   MqlRates bar = rates[1]; // Wajib bar sudah CLOSE!
   bool touchedZone = (bar.low <= zone.high && bar.high >= zone.low);
   if(!touchedZone) return false;

   if(isBuy)
      return IsHammerCandle(bar, minWickRatio);
   else
      return IsShootingStarCandle(bar, minWickRatio);
}

#endif // __MASWA_CONFLUENCE_MQH__
