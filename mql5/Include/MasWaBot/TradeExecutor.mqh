//+------------------------------------------------------------------+
//|                                                TradeExecutor.mqh |
//|   Modul 3 & 8: Eksekusi 4 Opsi Zona, Auto-Cancel First Touch &   |
//|                Dikentutin (30-40 Pips), serta Visualisasi Chart  |
//+------------------------------------------------------------------+
#ifndef __MASWA_TRADE_EXECUTOR_MQH__
#define __MASWA_TRADE_EXECUTOR_MQH__

#include <Trade\Trade.mqh>
#include "Config.mqh"
#include "RiskManager.mqh"
#include "Notifier.mqh"

//+------------------------------------------------------------------+
//| Deteksi Filling Mode Broker Secara Otomatis (FOK / IOC / RETURN) |
//+------------------------------------------------------------------+
ENUM_ORDER_TYPE_FILLING ResolveFillingMode(const string symbol)
{
   long filling = SymbolInfoInteger(symbol, SYMBOL_FILLING_MODE);
   if((filling & SYMBOL_FILLING_FOK) == SYMBOL_FILLING_FOK)
      return ORDER_FILLING_FOK;
   if((filling & SYMBOL_FILLING_IOC) == SYMBOL_FILLING_IOC)
      return ORDER_FILLING_IOC;
   return ORDER_FILLING_RETURN;
}

//+------------------------------------------------------------------+
//| Hitung Jumlah Posisi & Pending Order Aktif Milik Bot Ini         |
//+------------------------------------------------------------------+
void CountBotExposure(const string symbol, ulong magic, int &openPosCount, int &pendingCount)
{
   openPosCount = 0;
   pendingCount = 0;

   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if((ulong)PositionGetInteger(POSITION_MAGIC) != magic) continue;
      if(PositionGetString(POSITION_SYMBOL) != symbol) continue;
      openPosCount++;
   }

   for(int j = OrdersTotal() - 1; j >= 0; j--)
   {
      ulong ticket = OrderGetTicket(j);
      if(ticket == 0) continue;
      if((ulong)OrderGetInteger(ORDER_MAGIC) != magic) continue;
      if(OrderGetString(ORDER_SYMBOL) != symbol) continue;
      pendingCount++;
   }
}

//+------------------------------------------------------------------+
//| Cek apakah Zona tertentu sudah pernah dipasang / sedang aktif    |
//+------------------------------------------------------------------+
bool IsZoneAlreadyScheduled(const string symbol, ulong magic, const string zoneTag)
{
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      ulong ticket = OrderGetTicket(i);
      if(ticket == 0) continue;
      if((ulong)OrderGetInteger(ORDER_MAGIC) != magic) continue;
      if(OrderGetString(ORDER_SYMBOL) != symbol) continue;
      if(StringFind(OrderGetString(ORDER_COMMENT), zoneTag) >= 0)
         return true;
   }
   for(int j = PositionsTotal() - 1; j >= 0; j--)
   {
      ulong ticket = PositionGetTicket(j);
      if(ticket == 0) continue;
      if((ulong)PositionGetInteger(POSITION_MAGIC) != magic) continue;
      if(PositionGetString(POSITION_SYMBOL) != symbol) continue;
      if(StringFind(PositionGetString(POSITION_COMMENT), zoneTag) >= 0)
         return true;
   }
   return false;
}

//+------------------------------------------------------------------+
//| Eksekusi Pending Order (Limit Reversal — 4 Opsi Zona Mas Wa)     |
//+------------------------------------------------------------------+
bool PlaceZoneLimitOrders(CTrade &trade,
                          const string symbol,
                          const BotConfig &cfg,
                          const PriceZone &zone,
                          const PriceZone &snrZones[],
                          bool isBuy,
                          PendingTrack &tracks[])
{
   if(IsZoneAlreadyScheduled(symbol, cfg.magicNumber, zone.tag))
      return false;

   double entryNear = 0.0, entryFar = 0.0, entryMid = 0.0, sl = 0.0, tp = 0.0;
   ComputeZoneOrderLevels(symbol, cfg, zone, snrZones, isBuy, entryNear, entryFar, entryMid, sl, tp);

   double ask = SymbolInfoDouble(symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(symbol, SYMBOL_BID);
   double point = SymbolInfoDouble(symbol, SYMBOL_POINT);
   int    stopLvl = (int)SymbolInfoInteger(symbol, SYMBOL_TRADE_STOPS_LEVEL);
   double minGap  = (double)(stopLvl + 10) * point;

   // Validasi posisi harga terhadap Limit Order (Buy Limit < Ask; Sell Limit > Bid)
   if(isBuy && entryNear >= ask - minGap)  return false;
   if(!isBuy && entryNear <= bid + minGap) return false;

   bool wantSplit = (cfg.zoneOption == ZONE_OPT1_SPLIT_2);
   double refEntry = (cfg.zoneOption == ZONE_OPT3_FAR_EDGE) ? entryFar :
                     ((cfg.zoneOption == ZONE_OPT4_MID_ZONE) ? entryMid : entryNear);
   double slDistPrice = MathAbs(refEntry - sl);

   LotAllocation alloc = AllocatePositionLots(symbol, cfg, slDistPrice, wantSplit);
   if(!alloc.valid)
   {
      PrintFormat("[MasWaBot] SKIP %s: %s", zone.tag, alloc.message);
      return false;
   }

   datetime expiry = (cfg.pendingExpiryHours > 0) ? (TimeCurrent() + cfg.pendingExpiryHours * 3600) : 0;
   ENUM_ORDER_TYPE_TIME expType = (expiry > 0) ? ORDER_TIME_SPECIFIED : ORDER_TIME_GTC;

   trade.SetExpertMagicNumber(cfg.magicNumber);
   trade.SetTypeFilling(ResolveFillingMode(symbol));

   bool placedAny = false;

   // Kasus Split 2 Entry (Opsi 1 Mas Wa) tanpa fallback
   if(wantSplit && !alloc.usedSingleFallback && alloc.leg2Lot > 0.0)
   {
      string c1 = zone.tag + "|L1";
      string c2 = zone.tag + "|L2";

      bool ok1 = isBuy
                 ? trade.BuyLimit(alloc.leg1Lot, entryNear, symbol, sl, tp, expType, expiry, c1)
                 : trade.SellLimit(alloc.leg1Lot, entryNear, symbol, sl, tp, expType, expiry, c1);
      if(ok1)
      {
         ulong t1 = trade.ResultOrder();
         int idx = ArraySize(tracks);
         ArrayResize(tracks, idx + 1);
         tracks[idx].ticket         = t1;
         tracks[idx].zoneId         = zone.tag;
         tracks[idx].leg            = 1;
         tracks[idx].isBuy          = isBuy;
         tracks[idx].orderPrice     = entryNear;
         tracks[idx].zoneNearEdge   = entryNear;
         tracks[idx].zoneFarEdge    = entryFar;
         tracks[idx].approachedNear = false;
         tracks[idx].closestDistPts = 1e9;
         placedAny = true;
      }

      bool ok2 = isBuy
                 ? trade.BuyLimit(alloc.leg2Lot, entryFar, symbol, sl, tp, expType, expiry, c2)
                 : trade.SellLimit(alloc.leg2Lot, entryFar, symbol, sl, tp, expType, expiry, c2);
      if(ok2)
      {
         ulong t2 = trade.ResultOrder();
         int idx = ArraySize(tracks);
         ArrayResize(tracks, idx + 1);
         tracks[idx].ticket         = t2;
         tracks[idx].zoneId         = zone.tag;
         tracks[idx].leg            = 2;
         tracks[idx].isBuy          = isBuy;
         tracks[idx].orderPrice     = entryFar;
         tracks[idx].zoneNearEdge   = entryNear;
         tracks[idx].zoneFarEdge    = entryFar;
         tracks[idx].approachedNear = false;
         tracks[idx].closestDistPts = 1e9;
         placedAny = true;
      }

      if(placedAny)
      {
         string msg = StringFormat("%s SPLIT-2 (%s)\nL1=%.2f (%.2f lot)\nL2=%.2f (%.2f lot)\nSL=%.2f | TP=%.2f",
                                   isBuy ? "BUY LIMIT" : "SELL LIMIT", zone.tag, entryNear, alloc.leg1Lot, entryFar, alloc.leg2Lot, sl, tp);
         Print("[MasWaBot] PLACED " + msg);
         NotifyEvent(cfg, "Order Dipasang (Split 2)", msg);
      }
      return placedAny;
   }

   // Kasus Single Entry (Opsi 2, Opsi 3, Opsi 4, atau Fallback Mid-Zone)
   double singlePrice = entryMid;
   if(!alloc.usedSingleFallback)
   {
      if(cfg.zoneOption == ZONE_OPT2_FIRST_EDGE) singlePrice = entryNear;
      else if(cfg.zoneOption == ZONE_OPT3_FAR_EDGE) singlePrice = entryFar;
      else singlePrice = entryMid;
   }

   string comment = zone.tag + "|S";
   bool ok = isBuy
             ? trade.BuyLimit(alloc.leg1Lot, singlePrice, symbol, sl, tp, expType, expiry, comment)
             : trade.SellLimit(alloc.leg1Lot, singlePrice, symbol, sl, tp, expType, expiry, comment);
   if(ok)
   {
      ulong tk = trade.ResultOrder();
      int idx = ArraySize(tracks);
      ArrayResize(tracks, idx + 1);
      tracks[idx].ticket         = tk;
      tracks[idx].zoneId         = zone.tag;
      tracks[idx].leg            = 0;
      tracks[idx].isBuy          = isBuy;
      tracks[idx].orderPrice     = singlePrice;
      tracks[idx].zoneNearEdge   = entryNear;
      tracks[idx].zoneFarEdge    = entryFar;
      tracks[idx].approachedNear = false;
      tracks[idx].closestDistPts = 1e9;
      placedAny = true;
      string msg = StringFormat("%s SINGLE (%s)\nEntry=%.2f (%.2f lot)\nSL=%.2f | TP=%.2f\n(%s)",
                                isBuy ? "BUY LIMIT" : "SELL LIMIT", zone.tag, singlePrice, alloc.leg1Lot, sl, tp, alloc.message);
      Print("[MasWaBot] PLACED " + msg);
      NotifyEvent(cfg, "Order Dipasang (Single)", msg);
   }
   return placedAny;
}

//+------------------------------------------------------------------+
//| Eksekusi Market Order (Mode Konservatif Pasca Close Candle)      |
//+------------------------------------------------------------------+
bool ExecuteConservativeMarketOrder(CTrade &trade,
                                    const string symbol,
                                    const BotConfig &cfg,
                                    const PriceZone &zone,
                                    const PriceZone &snrZones[],
                                    bool isBuy)
{
   if(IsZoneAlreadyScheduled(symbol, cfg.magicNumber, zone.tag))
      return false;

   double entryNear = 0.0, entryFar = 0.0, entryMid = 0.0, sl = 0.0, tp = 0.0;
   ComputeZoneOrderLevels(symbol, cfg, zone, snrZones, isBuy, entryNear, entryFar, entryMid, sl, tp);

   double execPrice = isBuy ? SymbolInfoDouble(symbol, SYMBOL_ASK) : SymbolInfoDouble(symbol, SYMBOL_BID);
   double slDist    = MathAbs(execPrice - sl);
   double point     = SymbolInfoDouble(symbol, SYMBOL_POINT);
   int    digits    = (int)SymbolInfoInteger(symbol, SYMBOL_DIGITS);

   // Pastikan TP tetap memenuhi RR minimal dari harga eksekusi aktual
   double minTP = isBuy ? (execPrice + slDist * cfg.minRR) : (execPrice - slDist * cfg.minRR);
   if((isBuy && tp < minTP) || (!isBuy && tp > minTP))
      tp = NormalizeDouble(minTP, digits);

   if(slDist < (double)cfg.minSLPoints * point * 0.5)
      return false;

   LotAllocation alloc = AllocatePositionLots(symbol, cfg, slDist, false);
   if(!alloc.valid)
   {
      PrintFormat("[MasWaBot] SKIP Market %s: %s", zone.tag, alloc.message);
      return false;
   }

   trade.SetExpertMagicNumber(cfg.magicNumber);
   trade.SetTypeFilling(ResolveFillingMode(symbol));
   string comment = zone.tag + "|MKT";

   bool ok = isBuy
             ? trade.Buy(alloc.leg1Lot, symbol, 0.0, sl, tp, comment)
             : trade.Sell(alloc.leg1Lot, symbol, 0.0, sl, tp, comment);
   if(ok)
   {
      string msg = StringFormat("%s MARKET (%s)\nEntry=%.2f (%.2f lot)\nSL=%.2f | TP=%.2f",
                                isBuy ? "BUY" : "SELL", zone.tag, execPrice, alloc.leg1Lot, sl, tp);
      Print("[MasWaBot] EXECUTED " + msg);
      NotifyEvent(cfg, "Entry Konservatif", msg);
   }
   return ok;
}

//+------------------------------------------------------------------+
//| Pulihkan Pelacakan Pending Order Jika Terminal MT5 Di-Restart    |
//+------------------------------------------------------------------+
void RebuildPendingTracks(const string symbol, const BotConfig &cfg, PendingTrack &tracks[])
{
   ArrayResize(tracks, 0);
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      ulong tk = OrderGetTicket(i);
      if(tk == 0) continue;
      if((ulong)OrderGetInteger(ORDER_MAGIC) != cfg.magicNumber) continue;
      if(OrderGetString(ORDER_SYMBOL) != symbol) continue;

      ENUM_ORDER_TYPE ot = (ENUM_ORDER_TYPE)OrderGetInteger(ORDER_TYPE);
      if(ot != ORDER_TYPE_BUY_LIMIT && ot != ORDER_TYPE_SELL_LIMIT) continue;

      string cmt = OrderGetString(ORDER_COMMENT);
      int sep = StringFind(cmt, "|");
      string zId = (sep > 0) ? StringSubstr(cmt, 0, sep) : cmt;
      int leg = 0;
      if(StringFind(cmt, "|L1") >= 0) leg = 1;
      else if(StringFind(cmt, "|L2") >= 0) leg = 2;

      double op = OrderGetDouble(ORDER_PRICE_OPEN);
      int idx = ArraySize(tracks);
      ArrayResize(tracks, idx + 1);
      tracks[idx].ticket         = tk;
      tracks[idx].zoneId         = zId;
      tracks[idx].leg            = leg;
      tracks[idx].isBuy          = (ot == ORDER_TYPE_BUY_LIMIT);
      tracks[idx].orderPrice     = op;
      tracks[idx].zoneNearEdge   = op;
      tracks[idx].zoneFarEdge    = op;
      tracks[idx].approachedNear = false;
      tracks[idx].closestDistPts = 1e9;
   }
}

//+------------------------------------------------------------------+
//| Monitor Aktif Pending Order (2 Aturan Hapus Zona Modul 8)        |
//| 1) First Touch: Leg 1 sudah terpicu & harga memantul menjauh ->  |
//|                 hapus pending Leg 2 (batas akhir)                |
//| 2) "Dikentutin": harga nyaris sentuh zona (<= nearZonePoints)    |
//|                  tanpa memicu order, lalu menjauh >= 35 pips ->  |
//|                  hapus pending order karena winrate turun        |
//+------------------------------------------------------------------+
void ManagePendingOrders(CTrade &trade,
                         const string symbol,
                         const BotConfig &cfg,
                         PendingTrack &tracks[])
{
   double ask   = SymbolInfoDouble(symbol, SYMBOL_ASK);
   double bid   = SymbolInfoDouble(symbol, SYMBOL_BID);
   double point = SymbolInfoDouble(symbol, SYMBOL_POINT);
   if(point <= 0.0) return;

   for(int i = ArraySize(tracks) - 1; i >= 0; i--)
   {
      ulong tk = tracks[i].ticket;
      if(!OrderSelect(tk))
      {
         // Order sudah tereksekusi atau terhapus -> bersihkan dari array track
         for(int k = i; k < ArraySize(tracks) - 1; k++)
            tracks[k] = tracks[k + 1];
         ArrayResize(tracks, ArraySize(tracks) - 1);
         continue;
      }

      // Gunakan harga pemicu yang benar (Ask untuk Buy Limit, Bid untuk Sell Limit)
      double refPrice = tracks[i].isBuy ? ask : bid;
      double distPts  = tracks[i].isBuy
                        ? (refPrice - tracks[i].zoneNearEdge) / point
                        : (tracks[i].zoneNearEdge - refPrice) / point;

      if(distPts < tracks[i].closestDistPts)
         tracks[i].closestDistPts = distPts;

      // Aturan 1: Cek apakah ini LEG 2 sementara LEG 1 sudah terpicu (ada posisi aktif dg zoneId sama)
      if(tracks[i].leg == 2)
      {
         bool leg1Active = false;
         for(int p = PositionsTotal() - 1; p >= 0; p--)
         {
            ulong ptk = PositionGetTicket(p);
            if(ptk == 0) continue;
            if((ulong)PositionGetInteger(POSITION_MAGIC) != cfg.magicNumber) continue;
            if(StringFind(PositionGetString(POSITION_COMMENT), tracks[i].zoneId + "|L1") >= 0)
            {
               leg1Active = true;
               break;
            }
         }
         if(leg1Active && distPts >= (double)cfg.firstTouchAwayPts)
         {
            if(trade.OrderDelete(tk))
            {
               string msg = StringFormat("Leg 2 %s dihapus (harga memantul %.0f pts pasca First Touch)", tracks[i].zoneId, distPts);
               Print("[MasWaBot] AUTO-CANCEL: " + msg);
               NotifyEvent(cfg, "Auto-Cancel First Touch", msg);
            }
            continue;
         }
      }

      // Aturan 2: "Dikentutin" (Modul 8) — nyaris sentuh zona lalu berbalik menjauh 30-40 pips
      if(distPts > 0.0 && distPts <= (double)cfg.nearZonePoints)
         tracks[i].approachedNear = true;

      if(tracks[i].approachedNear && distPts >= (double)cfg.dikentutinPoints)
      {
         if(trade.OrderDelete(tk))
         {
            string msg = StringFormat("Pending %s dihapus (dikentutin: nyaris %.0f pts lalu menjauh %.0f pts)",
                                      tracks[i].zoneId, tracks[i].closestDistPts, distPts);
            Print("[MasWaBot] AUTO-CANCEL: " + msg);
            NotifyEvent(cfg, "Auto-Cancel Dikentutin", msg);
         }
      }
   }
}

//+------------------------------------------------------------------+
//| Gambar Visualisasi SNR, Zona SND, Fibo 5 Level & HUD di Chart    |
//+------------------------------------------------------------------+
void ClearBotObjects()
{
   int total = ObjectsTotal(0, 0, -1);
   for(int i = total - 1; i >= 0; i--)
   {
      string name = ObjectName(0, i, 0, -1);
      if(StringFind(name, "MWB_") == 0)
         ObjectDelete(0, name);
   }
}

void DrawChartVisuals(const string symbol,
                      const BotConfig &cfg,
                      const StructureResult &st,
                      const PriceZone &snrZones[],
                      const PriceZone &sndZones[],
                      const FiboLevels &fib,
                      const string statusLine)
{
   if(!cfg.drawVisuals) return;

   ClearBotObjects();
   datetime nowTime = TimeCurrent();
   datetime futureTime = nowTime + PeriodSeconds(PERIOD_H1) * 12;

   // 1. Gambar SNR H1 (kotak oranye/biru tipis)
   int maxSNR = MathMin(ArraySize(snrZones), 4);
   for(int i = 0; i < maxSNR; i++)
   {
      string nm = "MWB_SNR_" + IntegerToString(i);
      ObjectCreate(0, nm, OBJ_RECTANGLE, 0, snrZones[i].createdTime, snrZones[i].high, futureTime, snrZones[i].low);
      ObjectSetInteger(0, nm, OBJPROP_COLOR, snrZones[i].kind == ZONE_KIND_SUPPORT ? clrDodgerBlue : clrDarkOrange);
      ObjectSetInteger(0, nm, OBJPROP_FILL, true);
      ObjectSetInteger(0, nm, OBJPROP_BACK, true);
   }

   // 2. Gambar Zona SND Candle Kecepit (kotak hijau/merah)
   int maxSND = MathMin(ArraySize(sndZones), 3);
   for(int j = 0; j < maxSND; j++)
   {
      string nm = "MWB_SND_" + IntegerToString(j);
      ObjectCreate(0, nm, OBJ_RECTANGLE, 0, sndZones[j].createdTime, sndZones[j].high, futureTime, sndZones[j].low);
      ObjectSetInteger(0, nm, OBJPROP_COLOR, sndZones[j].kind == ZONE_KIND_DEMAND ? clrMediumSeaGreen : clrCrimson);
      ObjectSetInteger(0, nm, OBJPROP_FILL, true);
      ObjectSetInteger(0, nm, OBJPROP_BACK, true);
   }

   // 3. Gambar 5 Level Fibonacci Putih Ala Mas Wa (0, 0.5, 0.618, 0.786, 1)
   if(cfg.useFiboFilter && fib.valid)
   {
      double vals[5];
      string lbls[5];
      vals[0] = fib.lvl000; lbls[0] = "0";
      vals[1] = fib.lvl500; lbls[1] = "0.5";
      vals[2] = fib.lvl618; lbls[2] = "0.618";
      vals[3] = fib.lvl786; lbls[3] = "0.786";
      vals[4] = fib.lvl100; lbls[4] = "1";

      for(int f = 0; f < 5; f++)
      {
         string nm = "MWB_FIB_" + IntegerToString(f);
         ObjectCreate(0, nm, OBJ_TREND, 0, fib.startTime, vals[f], futureTime, vals[f]);
         ObjectSetInteger(0, nm, OBJPROP_COLOR, (f == 2 || f == 3) ? clrWhite : clrSilver);
         ObjectSetInteger(0, nm, OBJPROP_STYLE, (f == 2 || f == 3) ? STYLE_SOLID : STYLE_DOT);
         ObjectSetInteger(0, nm, OBJPROP_RAY_RIGHT, false);
         ObjectSetString(0, nm, OBJPROP_TEXT, "Fibo " + lbls[f]);
      }
   }

   // 4. HUD Status Ringkas (Komentar kiri atas chart)
   int spreadPts = (int)SymbolInfoInteger(symbol, SYMBOL_SPREAD);
   double dailyPnl = 0.0;
   int dailySLs = 0;
   GetDailyStats(symbol, cfg.magicNumber, dailyPnl, dailySLs);
   int openPos = 0, pendOrd = 0;
   CountBotExposure(symbol, cfg.magicNumber, openPos, pendOrd);

   string biasStr = (st.bias == BIAS_UPTREND) ? "UPTREND (Fokus BUY)" :
                    ((st.bias == BIAS_DOWNTREND) ? "DOWNTREND (Fokus SELL)" : "SIDEWAYS (NO TRADE)");

   string hud = StringFormat(
      "=== MasWa Materi Dasar EA ===\n"
      "Bias H1    : %s (%s)\n"
      "Spread     : %d / %d pts\n"
      "Risk / RR  : %.1f%% | Min 1:%.1f | Fibo: %s\n"
      "Exposure   : Pos=%d | Pending=%d | Daily P/L=%.2f (SL=%d)\n"
      "Status     : %s",
      biasStr, st.reason,
      spreadPts, cfg.maxSpreadPoints,
      MathMin(cfg.riskPercent, cfg.maxRiskHardCap), cfg.minRR,
      cfg.useFiboFilter ? "ON (0.618-0.786)" : "OFF (Pure Mapping)",
      openPos, pendOrd, dailyPnl, dailySLs,
      statusLine
   );
   Comment(hud);
}

#endif // __MASWA_TRADE_EXECUTOR_MQH__
