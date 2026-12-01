//+------------------------------------------------------------------+
//|                                                  RiskManager.mqh |
//|   Modul 1, 2 & 4: Auto Lot Size (Equity & Tick Value Broker),    |
//|                   Pembagian Lot Split 2 Entry, RR >= 1:1.5,      |
//|                   Max Spread & Daily Loss Guardrails             |
//+------------------------------------------------------------------+
#ifndef __MASWA_RISK_MANAGER_MQH__
#define __MASWA_RISK_MANAGER_MQH__

#include "Config.mqh"

struct LotAllocation
{
   bool   valid;
   double totalLot;
   double leg1Lot;
   double leg2Lot;
   bool   usedSingleFallback;
   double estimatedRiskMoney;
   string message;
};

//+------------------------------------------------------------------+
//| Pembulatan lot ke bawah sesuai VOLUME_STEP broker (Modul 4)      |
//+------------------------------------------------------------------+
double FloorLotToStep(const string symbol, double rawLot)
{
   double step   = SymbolInfoDouble(symbol, SYMBOL_VOLUME_STEP);
   double minLot = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MIN);
   double maxLot = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MAX);

   if(step <= 0.0) step = 0.01;
   if(rawLot < minLot) return 0.0;

   double floored = MathFloor((rawLot + 1e-12) / step) * step;
   if(floored < minLot) return 0.0;
   if(maxLot > 0.0 && floored > maxLot) floored = maxLot;

   int volDigits = 2;
   if(step >= 1.0)       volDigits = 0;
   else if(step >= 0.1)  volDigits = 1;
   else if(step >= 0.01) volDigits = 2;
   else                  volDigits = 3;

   return NormalizeDouble(floored, volDigits);
}

//+------------------------------------------------------------------+
//| Hitung Lot Presisi dari Equity, Risk%, dan Jarak SL (Harga)      |
//| Menggunakan SYMBOL_TRADE_TICK_VALUE & TICK_SIZE sehingga akurat  |
//| untuk XAUUSD 2/3 desimal, pair non-USD, maupun Akun Cent (USC)   |
//+------------------------------------------------------------------+
double CalculateRawLot(const string symbol,
                       double equity,
                       double riskPct,
                       double slDistancePrice)
{
   if(equity <= 0.0 || riskPct <= 0.0 || slDistancePrice <= 0.0)
      return 0.0;

   double tickSize  = SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_SIZE);
   double tickValue = SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_VALUE);
   if(tickSize <= 0.0 || tickValue <= 0.0)
      return 0.0;

   double riskMoney     = equity * (riskPct / 100.0);
   double ticksToSL     = slDistancePrice / tickSize;
   double lossPerOneLot = ticksToSL * tickValue;
   if(lossPerOneLot <= 0.0)
      return 0.0;

   return riskMoney / lossPerOneLot;
}

//+------------------------------------------------------------------+
//| Alokasi Lot untuk 1 Entry atau Split 2 Entry (Cara Mas Wa)       |
//+------------------------------------------------------------------+
LotAllocation AllocatePositionLots(const string symbol,
                                   const BotConfig &cfg,
                                   double slDistancePrice,
                                   bool wantSplitTwo)
{
   LotAllocation alloc;
   alloc.valid              = false;
   alloc.totalLot           = 0.0;
   alloc.leg1Lot            = 0.0;
   alloc.leg2Lot            = 0.0;
   alloc.usedSingleFallback = false;
   alloc.estimatedRiskMoney = 0.0;
   alloc.message            = "";

   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   double cappedRisk = MathMin(cfg.riskPercent, cfg.maxRiskHardCap);
   if(cappedRisk <= 0.0 || equity <= 0.0)
   {
      alloc.message = "Equity atau RiskPercent tidak valid";
      return alloc;
   }

   double rawLot   = CalculateRawLot(symbol, equity, cappedRisk, slDistancePrice);
   double totalLot = FloorLotToStep(symbol, rawLot);
   double minLot   = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MIN);
   if(minLot <= 0.0) minLot = 0.01;

   if(totalLot < minLot)
   {
      alloc.message = StringFormat("Lot hasil %.4f < minLot %.2f (Solusi Modul 4: tambah equity, naikkan risk <=5%%, atau pakai Akun Cent)",
                                   rawLot, minLot);
      return alloc;
   }

   double tickSize  = SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_SIZE);
   double tickValue = SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_VALUE);
   double lossPerLot = (tickSize > 0.0) ? ((slDistancePrice / tickSize) * tickValue) : 0.0;

   if(!wantSplitTwo)
   {
      alloc.valid              = true;
      alloc.totalLot           = totalLot;
      alloc.leg1Lot            = totalLot;
      alloc.leg2Lot            = 0.0;
      alloc.estimatedRiskMoney = totalLot * lossPerLot;
      alloc.message            = "OK (Single Entry)";
      return alloc;
   }

   // Split 2 Entry (Cara Mas Wa Opsi 1): bagi 2 agar risiko gabungan tidak jadi 2x lipat!
   double halfLot = FloorLotToStep(symbol, totalLot / 2.0);
   if(halfLot >= minLot)
   {
      alloc.valid              = true;
      alloc.leg1Lot            = halfLot;
      alloc.leg2Lot            = halfLot;
      alloc.totalLot           = NormalizeDouble(halfLot * 2.0, 3);
      alloc.estimatedRiskMoney = alloc.totalLot * lossPerLot;
      alloc.message            = "OK (Split 2 Entry: lot dibagi 2)";
      return alloc;
   }

   // Jika totalLot == 0.01 sehingga tidak bisa dipecah dua
   if(cfg.fallbackSingleLot)
   {
      alloc.valid              = true;
      alloc.leg1Lot            = totalLot;
      alloc.leg2Lot            = 0.0;
      alloc.totalLot           = totalLot;
      alloc.usedSingleFallback = true;
      alloc.estimatedRiskMoney = totalLot * lossPerLot;
      alloc.message            = "Fallback ke Single Mid-Zone (lot terlalu kecil utk Split 2)";
      return alloc;
   }

   alloc.message = StringFormat("Lot total %.2f terlalu kecil untuk dibagi 2 entry (min %.2f)", totalLot, minLot * 2.0);
   return alloc;
}

//+------------------------------------------------------------------+
//| Cek Spread Saat Ini vs Batas MaxSpreadPoints                     |
//+------------------------------------------------------------------+
bool IsSpreadAcceptable(const string symbol, const BotConfig &cfg, int &currentSpreadPts)
{
   currentSpreadPts = (int)SymbolInfoInteger(symbol, SYMBOL_SPREAD);
   if(cfg.maxSpreadPoints <= 0) return true;
   return (currentSpreadPts <= cfg.maxSpreadPoints);
}

//+------------------------------------------------------------------+
//| Cek Jam Sesi Trading (Opsional)                                  |
//+------------------------------------------------------------------+
bool IsWithinTradingSession(const BotConfig &cfg)
{
   if(!cfg.useSessionFilter) return true;
   MqlDateTime dt;
   TimeToStruct(TimeCurrent(), dt);
   if(cfg.sessionStartHour <= cfg.sessionEndHour)
      return (dt.hour >= cfg.sessionStartHour && dt.hour < cfg.sessionEndHour);
   // Sesi lintas tengah malam
   return (dt.hour >= cfg.sessionStartHour || dt.hour < cfg.sessionEndHour);
}

//+------------------------------------------------------------------+
//| Hitung Realized P/L & Jumlah SL Hari Ini (Guardrail Harian)      |
//+------------------------------------------------------------------+
void GetDailyStats(const string symbol,
                   ulong magic,
                   double &dailyProfit,
                   int &dailySLCount)
{
   dailyProfit  = 0.0;
   dailySLCount = 0;

   MqlDateTime dt;
   TimeToStruct(TimeCurrent(), dt);
   dt.hour = 0;
   dt.min  = 0;
   dt.sec  = 0;
   datetime dayStart = StructToTime(dt);

   if(!HistorySelect(dayStart, TimeCurrent()))
      return;

   int total = HistoryDealsTotal();
   for(int i = 0; i < total; i++)
   {
      ulong dealTicket = HistoryDealGetTicket(i);
      if(dealTicket == 0) continue;
      if((ulong)HistoryDealGetInteger(dealTicket, DEAL_MAGIC) != magic) continue;
      if(HistoryDealGetString(dealTicket, DEAL_SYMBOL) != symbol) continue;
      if((ENUM_DEAL_ENTRY)HistoryDealGetInteger(dealTicket, DEAL_ENTRY) != DEAL_ENTRY_OUT) continue;

      double net = HistoryDealGetDouble(dealTicket, DEAL_PROFIT) +
                   HistoryDealGetDouble(dealTicket, DEAL_SWAP) +
                   HistoryDealGetDouble(dealTicket, DEAL_COMMISSION);
      dailyProfit += net;
      if(net < 0.0)
         dailySLCount++;
   }
}

//+------------------------------------------------------------------+
//| Cek apakah Daily Loss Guardrail terpicu                          |
//+------------------------------------------------------------------+
bool IsDailyRiskGuardBlocked(const string symbol, const BotConfig &cfg, string &reason)
{
   double dailyProfit = 0.0;
   int    dailySLs    = 0;
   GetDailyStats(symbol, cfg.magicNumber, dailyProfit, dailySLs);

   double balance = AccountInfoDouble(ACCOUNT_BALANCE);
   double maxLossMoney = balance * (cfg.dailyMaxLossPct / 100.0);

   if(cfg.dailyMaxLossPct > 0.0 && dailyProfit <= -maxLossMoney)
   {
      reason = StringFormat("Daily Loss Limit tercapai (%.2f <= -%.2f)", dailyProfit, maxLossMoney);
      return true;
   }
   if(cfg.dailyMaxSLCount > 0 && dailySLs >= cfg.dailyMaxSLCount)
   {
      reason = StringFormat("Daily Max SL tercapai (%d / %d)", dailySLs, cfg.dailyMaxSLCount);
      return true;
   }

   reason = "OK";
   return false;
}

//+------------------------------------------------------------------+
//| Hitung Level Entry, SL & TP sesuai Opsi Zona + Minimal RR 1:1.5  |
//+------------------------------------------------------------------+
void ComputeZoneOrderLevels(const string symbol,
                            const BotConfig &cfg,
                            const PriceZone &zone,
                            const PriceZone &snrZones[],
                            bool isBuy,
                            double &entryNear,
                            double &entryFar,
                            double &entryMid,
                            double &slPrice,
                            double &tpPrice)
{
   int    digits  = (int)SymbolInfoInteger(symbol, SYMBOL_DIGITS);
   double point   = SymbolInfoDouble(symbol, SYMBOL_POINT);
   int    spread  = (int)SymbolInfoInteger(symbol, SYMBOL_SPREAD);
   int    stopLvl = (int)SymbolInfoInteger(symbol, SYMBOL_TRADE_STOPS_LEVEL);

   double minSLDist = MathMax((double)cfg.minSLPoints, (double)(stopLvl + 20)) * point;
   double bufferDist = ((double)cfg.slBufferPoints + (double)spread) * point;

   entryMid = NormalizeDouble((zone.low + zone.high) / 2.0, digits);

   if(isBuy)
   {
      entryNear = NormalizeDouble(zone.high, digits); // Batas awal disentuh saat turun
      entryFar  = NormalizeDouble(zone.low,  digits); // Batas akhir

      // SL di bawah batas terjauh zona (zone.low) + buffer spread
      double slFromZone = zone.low - bufferDist;
      double refEntry   = (cfg.zoneOption == ZONE_OPT3_FAR_EDGE) ? entryFar :
                          ((cfg.zoneOption == ZONE_OPT4_MID_ZONE) ? entryMid : entryNear);
      double slFromMin  = refEntry - minSLDist;
      slPrice = NormalizeDouble(MathMin(slFromZone, slFromMin), digits);

      // TP acuan dari batas dalam/entry dengan minimal RR 1 : 1.5
      double slDist = MathAbs(refEntry - slPrice);
      double minTP  = refEntry + slDist * cfg.minRR;
      tpPrice = NormalizeDouble(minTP, digits);

      // Opsional: cek Resistance H1 terdekat jika masih memenuhi RR >= minRR
      if(cfg.targetOppositeSNR)
      {
         double bestRes = 0.0;
         for(int i = 0; i < ArraySize(snrZones); i++)
         {
            if(snrZones[i].kind == ZONE_KIND_RESISTANCE && snrZones[i].low > minTP)
            {
               if(bestRes == 0.0 || snrZones[i].low < bestRes)
                  bestRes = snrZones[i].low;
            }
         }
         if(bestRes > minTP)
            tpPrice = NormalizeDouble(bestRes, digits);
      }
   }
   else
   {
      entryNear = NormalizeDouble(zone.low,  digits); // Batas awal disentuh saat naik
      entryFar  = NormalizeDouble(zone.high, digits); // Batas akhir

      // SL di atas batas terjauh zona (zone.high) + buffer spread
      double slFromZone = zone.high + bufferDist;
      double refEntry   = (cfg.zoneOption == ZONE_OPT3_FAR_EDGE) ? entryFar :
                          ((cfg.zoneOption == ZONE_OPT4_MID_ZONE) ? entryMid : entryNear);
      double slFromMin  = refEntry + minSLDist;
      slPrice = NormalizeDouble(MathMax(slFromZone, slFromMin), digits);

      double slDist = MathAbs(slPrice - refEntry);
      double minTP  = refEntry - slDist * cfg.minRR;
      tpPrice = NormalizeDouble(minTP, digits);

      if(cfg.targetOppositeSNR)
      {
         double bestSup = 0.0;
         for(int i = 0; i < ArraySize(snrZones); i++)
         {
            if(snrZones[i].kind == ZONE_KIND_SUPPORT && snrZones[i].high < minTP)
            {
               if(bestSup == 0.0 || snrZones[i].high > bestSup)
                  bestSup = snrZones[i].high;
            }
         }
         if(bestSup > 0.0 && bestSup < minTP)
            tpPrice = NormalizeDouble(bestSup, digits);
      }
   }
}

#endif // __MASWA_RISK_MANAGER_MQH__
