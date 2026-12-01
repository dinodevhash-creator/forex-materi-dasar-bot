//+------------------------------------------------------------------+
//|                                                     Notifier.mqh |
//|   Notifikasi Push ke Aplikasi MT5 Android & Bot Telegram         |
//+------------------------------------------------------------------+
#ifndef __MASWA_NOTIFIER_MQH__
#define __MASWA_NOTIFIER_MQH__

#include "Config.mqh"

//+------------------------------------------------------------------+
//| URL-encode sederhana untuk payload form Telegram                 |
//+------------------------------------------------------------------+
string UrlEncodeSimple(const string text)
{
   string out = "";
   int len = StringLen(text);
   for(int i = 0; i < len; i++)
   {
      ushort ch = StringGetCharacter(text, i);
      if((ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z') || (ch >= '0' && ch <= '9') ||
         ch == '-' || ch == '_' || ch == '.' || ch == '~')
      {
         out += ShortToString(ch);
      }
      else if(ch == ' ')
      {
         out += "%20";
      }
      else if(ch == '\n')
      {
         out += "%0A";
      }
      else
      {
         out += StringFormat("%%%02X", ch & 0xFF);
      }
   }
   return out;
}

//+------------------------------------------------------------------+
//| Kirim pesan ke Telegram Bot API lewat WebRequest MT5             |
//| Syarat di MT5 Desktop: Tools -> Options -> Expert Advisors ->    |
//| centang Allow WebRequest dan tambahkan https://api.telegram.org  |
//+------------------------------------------------------------------+
bool SendTelegramMessage(const string token, const string chatId, const string message)
{
   if(StringLen(token) < 10 || StringLen(chatId) == 0)
      return false;

   string url = "https://api.telegram.org/bot" + token + "/sendMessage";
   string body = "chat_id=" + UrlEncodeSimple(chatId) + "&text=" + UrlEncodeSimple(message);

   char postData[];
   char result[];
   string resultHeaders = "";
   int bodyLen = StringToCharArray(body, postData, 0, WHOLE_ARRAY, CP_UTF8);
   if(bodyLen > 0) ArrayResize(postData, bodyLen - 1); // Hilangkan null terminator

   string headers = "Content-Type: application/x-www-form-urlencoded\r\n";
   ResetLastError();
   int code = WebRequest("POST", url, headers, 5000, postData, result, resultHeaders);
   if(code == -1)
   {
      int err = GetLastError();
      PrintFormat("[MasWaBot][Telegram] WebRequest gagal (err=%d). Pastikan https://api.telegram.org diizinkan di MT5 Options.", err);
      return false;
   }
   return (code == 200);
}

//+------------------------------------------------------------------+
//| Kirim Notifikasi Terpadu (MT5 Android Push + Telegram)           |
//+------------------------------------------------------------------+
void NotifyEvent(const BotConfig &cfg, const string title, const string details)
{
   string fullMsg = "[MasWaBot] " + title + "\n" + details;

   if(cfg.enableMT5Push)
   {
      // MT5 SendNotification mendukung maks 255 karakter -> kirim ringkas langsung ke MT5 Android!
      string pushMsg = StringSubstr(fullMsg, 0, 250);
      if(!SendNotification(pushMsg))
         PrintFormat("[MasWaBot][Push] Gagal kirim Push MT5 (cek MetaQuotes ID di MT5 -> Options -> Notifications)");
   }

   if(cfg.enableTelegram)
      SendTelegramMessage(cfg.telegramToken, cfg.telegramChatId, fullMsg);
}

#endif // __MASWA_NOTIFIER_MQH__
