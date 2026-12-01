# Bot Trading Forex — Strategi `MATERI DASAR` (Mas Wa)

Bot trading siap pakai untuk **MetaTrader 5 (MQL5 Expert Advisor)**, **Android Termux (Auto-Eksekusi MetaApi + Telegram)**, dan **Python Backtester / Stress-Test Suite** yang mengimplementasikan seluruh aturan dari 10 video folder `MATERI DASAR`.

> **Peringatan Risiko Wajib:** Trading forex dan emas (`XAUUSD`) memiliki risiko kerugian tinggi. Tidak ada bot yang menjamin profit 100%. **Wajib** lakukan uji coba di **MT5 Strategy Tester**, mode **`DRY_RUN`**, dan **Akun Demo / Akun Cent** terlebih dahulu sebelum mempertimbangkan akun riil.

---

## Ringkasan Aturan Strategi (10 Video `MATERI DASAR`)

| Modul Video | Aturan yang Berjalan di Bot |
| :--- | :--- |
| **Modul 1–2 (`APA ITU FOREX`, `FITUR MT5`)** | Membaca `Equity` real-time, *spread* `Bid/Ask` aktual broker, satuan *points*, dan kompatibel dengan *suffix* broker (`XAUUSD`, `XAUUSDs`, `XAUUSDc`, dll.). |
| **Modul 3 & 8 (`BUY/SELL LIMIT`, `CARA BACA ZONA`)** | Eksekusi *Pending Order* (*Buy Limit* / *Sell Limit*) dengan **4 Opsi Zona Mas Wa** — default **Opsi 1 (Split 2 Entry batas awal & batas akhir, lot otomatis dibagi 2, 1 SL gabungan)** + fallback ke **Mid-Zone** jika lot `< 0.02`. Dilengkapi **Auto-Cancel First Touch** (hapus Leg 2 bila Leg 1 aktif & memantul) & **Auto-Cancel "Dikentutin"** (hapus pending order jika nyaris kena lalu menjauh `35 pips`). |
| **Modul 4 (`CARA HITUNG LOT`)** | Auto Lot berbasis `Equity` & `SYMBOL_TRADE_TICK_VALUE` broker (akurat untuk `XAUUSD` 2/3 desimal, pair non-USD, & **Akun Cent/USC**), default **Risk `1%`** (hard-cap `5%`), pembulatan lot ke bawah, SL minimal `400 points`, dan target TP minimal **RR `1 : 1,5`**. |
| **Modul 5 (`Market Structure`)** | Deteksi Swing High (`H` + cek *base* 2 candle) & Swing Low (`L`) di **`H1`**: Uptrend (`HH/HL`) → fokus BUY, Downtrend (`LH/LL`) → fokus SELL, **Sideways/Konsolidasi → BLOKIR ENTRY**. |
| **Modul 6 (`Candle Stick`)** | Filter konfirmasi **Hammer** (Buy) & **Shooting Star** (Sell) pasca *candle close* pada **Mode Konservatif**. |
| **Modul 7 (`SUPPORT&RESISTANCE`)** | Pemetaan area **SNR H1** sebagai kotak (*multiple touches* / gerak signifikan) + flip otomatis **SBR** & **RBS**. |
| **Modul 9 (`FIBONANCCI`)** | **Aktif default:** 5 level Fibo (`0`, `0.5`, `0.618`, `0.786`, `1`) *wick-to-wick*, memvalidasi zona SND pada area **`0.618 – 0.786`** (toggle `InpUseFiboFilter` / `USE_FIBO_FILTER`). |
| **Modul 10 (`CARA MAPPING SEDERHANA`)** | Alur *Top-Down* **`H1 → M15` (fallback `M5`)** mendeteksi zona SND **"Candle Kecepit"** wajib ***Fresh*** + **Swap Zone (RBS/SBR)**. |
| **Notifikasi & Guardrails** | **MT5 Android Push (`SendNotification`)**, **Telegram Bot Alert & Remote Control** (`/status`, `/pause`, `/resume`, `/cancelall`), filter Max Spread, Daily Max Loss (`3%`), Daily Max SL (`3`/hari), dan pemulihan pelacakan saat restart. |

---

## Cara 1 — Menjalankan Langsung di HP Android (Termux + Auto-Eksekusi MetaApi + Telegram)

1. Install aplikasi **Termux** (disarankan dari F-Droid) dan **Termux:API** di HP Android Anda.
2. Buka Termux, pasang `git`, lalu clone repositori ini:
   ```bash
   pkg update -y && pkg install -y git
   git clone https://github.com/dinodevhash-creator/forex-materi-dasar-bot.git
   cd forex-materi-dasar-bot
   ```
3. Jalankan installer 1-perintah (otomatis memasang Python, mengaktifkan wake-lock, membuat `config.env`, dan menjalankan uji coba offline `REPLAY_TEST`):
   ```bash
   bash android_termux/install_termux.sh
   ```
4. Edit konfigurasi kredensial MetaApi (**Akun DEMO MT5** dulu!) dan Telegram Bot Anda:
   ```bash
   nano android_termux/config.env
   ```
5. Uji coba data live **tanpa membuka order** (`DRY_RUN`):
   ```bash
   python3 android_termux/termux_bot.py --mode DRY_RUN
   ```
6. Setelah 3–5 hari sinyal & notifikasi Telegram akurat, jalankan **Auto-Eksekusi di Akun DEMO MT5**:
   ```bash
   python3 android_termux/termux_bot.py --mode METAAPI_AUTO
   ```
   - Perintah kontrol jarak jauh dari chat Telegram pribadi Anda: `/status`, `/pause`, `/resume`, `/cancelall`.

---

## Cara 2 — Pemasangan EA MQL5 di MetaTrader 5 Desktop / VPS Windows (24/5)

1. Buka **MetaTrader 5** → menu **File → Open Data Folder** → buka folder **`MQL5`**.
2. Salin isi folder `mql5/` proyek ini ke folder `MQL5` tersebut (`Experts/`, `Include/MasWaBot/`, `Presets/`).
3. Tekan **`F4`** (MetaEditor) → buka `Experts/MasWa_MateriDasar_EA.mq5` → tekan **`F7` (Compile)**.
4. Untuk notifikasi langsung ke HP Android:
   - **Push MT5 Android (Gratis):** MT5 Desktop → `Tools → Options → Notifications` → masukkan **MetaQuotes ID** dari aplikasi MT5 Android Anda.
   - **Telegram:** MT5 Desktop → `Tools → Options → Expert Advisors` → centang `Allow WebRequest` → tambahkan `https://api.telegram.org`.
5. Buka chart **`XAUUSD` / `XAUUSDs`** (`M15`/`H1`), tarik `MasWa_MateriDasar_EA` ke chart, lalu di tab **Inputs** klik **Load** untuk memilih preset:
   - `XAUUSD_MasWa_Default_Split2.set` — Default Metode Mas Wa (Split 2 + Fibo ON + Risk 1%)
   - `XAUUSD_Standard_MidZone.set` — Single Entry Mid-Zone (modal kecil akun standar)
   - `XAUUSD_Cent_Split2.set` — Akun Cent (`USC`) + Split 2 Entry
   - `XAUUSD_PureMapping_NoFibo.set` — Pure `CARA MAPPING SEDERHANA` (`Fibo OFF`)

---

## Menjalankan Uji Coba, Stress-Test & Backtest CSV (Python)

```bash
# 1. Jalankan 13 Unit Test + Multi-Regime Replay + Cek Sintaks 8 File MQL5
python3 python_engine/run_verification.py

# 2. Jalankan Stress-Test 1.152 Bar (Perbandingan 4 Preset + Audit Guardrail)
python3 python_engine/stress_test.py

# 3. Backtest menggunakan data CSV ekspor MT5 / TradingView milik Anda sendiri
python3 python_engine/csv_backtest.py --h1 XAUUSD_H1.csv --m15 XAUUSD_M15.csv --balance 1000 --risk 1.0
```
